"""Local Pyannote Community-1 CPU diarization wrapper with offline cache & telemetry guard."""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np

from app.core.config import BACKEND_ROOT, Settings
from app.modules.transcription.alignment import RawDiarizationInterval

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DiarizationInferenceOutput:
    model_name: str
    device: str
    audio_duration_seconds: float
    processing_duration_seconds: float
    intervals: list[RawDiarizationInterval] = field(default_factory=list)
    attribution_note: str = (
        "Pyannote speaker-diarization-community-1 (CC-BY-4.0), executed locally on CPU."
    )


class DiarizationEngineProtocol(Protocol):
    """Protocol implemented by PyannoteDiarizationEngine and deterministic test doubles."""

    def diarize_waveform(
        self,
        *,
        waveform: np.ndarray,
        sample_rate: int,
        audio_duration_seconds: float,
        auto_speaker_count: bool,
        expected_speakers: int | None,
        min_speakers: int | None,
        max_speakers: int | None,
        settings: Settings,
    ) -> DiarizationInferenceOutput:
        ...


def resolve_diarization_cache_dir(settings: Settings) -> Path:
    raw = Path(settings.diarization_model_cache_dir)
    if not raw.is_absolute():
        raw = BACKEND_ROOT / raw
    resolved = raw.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


class PyannoteDiarizationEngine:
    """Thread-safe lazy loader & CPU runner for pyannote/speaker-diarization-community-1."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pipeline = None
        self._loaded_key: tuple[str, str, str, bool] | None = None

    def get_or_load_pipeline(self, settings: Settings):
        cache_dir = resolve_diarization_cache_dir(settings)
        desired_key = (
            settings.diarization_model,
            settings.diarization_device,
            str(cache_dir),
            bool(settings.diarization_offline_mode),
        )
        with self._lock:
            if self._pipeline is not None and self._loaded_key == desired_key:
                return self._pipeline

            # Disable optional external telemetry & route Hugging Face cache strictly locally
            os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
            os.environ["DO_NOT_TRACK"] = "1"
            os.environ["HF_HUB_CACHE"] = str(cache_dir)
            if settings.diarization_offline_mode:
                os.environ["HF_HUB_OFFLINE"] = "1"
            else:
                os.environ.pop("HF_HUB_OFFLINE", None)

            import torch
            from pyannote.audio import Pipeline

            torch.set_num_threads(max(1, settings.diarization_torch_threads))
            token_arg = (settings.hf_token or "").strip() or None
            if not settings.diarization_offline_mode and not token_arg:
                # Check if already cached locally on disk before rejecting
                has_cached_snapshot = any(cache_dir.glob("models--*"))
                if not has_cached_snapshot:
                    raise RuntimeError(
                        "HF_TOKEN is not configured and no local offline Pyannote cache was found."
                    )

            logger.info(
                "Initializing Pyannote diarization pipeline model=%s device=%s offline=%s",
                settings.diarization_model,
                settings.diarization_device,
                settings.diarization_offline_mode,
            )

            load_kwargs: dict[str, object] = {
                "cache_dir": str(cache_dir),
            }
            if settings.diarization_offline_mode:
                load_kwargs["local_files_only"] = True
            elif token_arg:
                load_kwargs["token"] = token_arg

            try:
                pipeline = Pipeline.from_pretrained(
                    settings.diarization_model,
                    **load_kwargs,
                )
            except TypeError:
                # Fallback if specific pyannote.audio patch omits local_files_only kwarg
                load_kwargs.pop("local_files_only", None)
                pipeline = Pipeline.from_pretrained(
                    settings.diarization_model,
                    **load_kwargs,
                )

            target_device = torch.device(settings.diarization_device or "cpu")
            pipeline.to(target_device)

            self._pipeline = pipeline
            self._loaded_key = desired_key
            return self._pipeline

    def diarize_waveform(
        self,
        *,
        waveform: np.ndarray,
        sample_rate: int,
        audio_duration_seconds: float,
        auto_speaker_count: bool,
        expected_speakers: int | None,
        min_speakers: int | None,
        max_speakers: int | None,
        settings: Settings,
    ) -> DiarizationInferenceOutput:
        import torch

        started = time.perf_counter()
        pipeline = self.get_or_load_pipeline(settings)

        # In-memory float32 tensor shape: (1 channel, num_samples)
        tensor = torch.from_numpy(np.ascontiguousarray(waveform, dtype=np.float32))
        if tensor.ndim == 1:
            tensor = tensor.unsqueeze(0)

        call_kwargs: dict[str, int] = {}
        if not auto_speaker_count and expected_speakers and expected_speakers >= 1:
            call_kwargs["num_speakers"] = int(expected_speakers)
        else:
            if min_speakers and min_speakers >= 1:
                call_kwargs["min_speakers"] = int(min_speakers)
            if max_speakers and max_speakers >= 1:
                call_kwargs["max_speakers"] = int(max_speakers)

        with torch.inference_mode():
            output = pipeline(
                {"waveform": tensor, "sample_rate": int(sample_rate)},
                **call_kwargs,
            )

        raw_intervals: list[RawDiarizationInterval] = []
        reg_ann = getattr(output, "speaker_diarization", output)
        if reg_ann is not None:
            for turn, speaker in reg_ann:
                s = max(0.0, round(float(turn.start), 3))
                e = max(s, round(float(turn.end), 3))
                if e > s:
                    raw_intervals.append(
                        RawDiarizationInterval(
                            speaker_label=str(speaker),
                            timeline_kind="REGULAR",
                            start_seconds=s,
                            end_seconds=e,
                        )
                    )

        exc_ann = getattr(output, "exclusive_speaker_diarization", None)
        if exc_ann is not None:
            for turn, speaker in exc_ann:
                s = max(0.0, round(float(turn.start), 3))
                e = max(s, round(float(turn.end), 3))
                if e > s:
                    raw_intervals.append(
                        RawDiarizationInterval(
                            speaker_label=str(speaker),
                            timeline_kind="EXCLUSIVE",
                            start_seconds=s,
                            end_seconds=e,
                        )
                    )

        elapsed = round(time.perf_counter() - started, 3)
        return DiarizationInferenceOutput(
            model_name=settings.diarization_model,
            device=settings.diarization_device,
            audio_duration_seconds=round(float(audio_duration_seconds), 3),
            processing_duration_seconds=elapsed,
            intervals=raw_intervals,
        )


_default_diarization_engine = PyannoteDiarizationEngine()


def get_default_diarization_engine() -> PyannoteDiarizationEngine:
    return _default_diarization_engine
