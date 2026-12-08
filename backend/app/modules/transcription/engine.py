"""Reusable Faster-Whisper CPU transcription engine with thread-safe lazy model caching."""

from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from faster_whisper import WhisperModel

from app.core.config import BACKEND_ROOT, Settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscribedSegmentData:
    sequence_index: int
    start_seconds: float
    end_seconds: float
    text: str
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    compression_ratio: float | None = None
    words_json: list[dict[str, Any]] | None = None


@dataclass(frozen=True)
class TranscriptionInferenceOutput:
    full_text: str
    detected_language: str | None
    language_probability: float | None
    audio_duration_seconds: float
    model_name: str
    compute_type: str
    processing_duration_seconds: float
    vad_filter_used: bool
    segments: list[TranscribedSegmentData] = field(default_factory=list)


class TranscriptionEngineProtocol(Protocol):
    """Protocol implemented by local Faster-Whisper engine and deterministic test doubles."""

    def transcribe_file(
        self,
        *,
        wav_path: Path,
        requested_language: str,
        settings: Settings,
    ) -> TranscriptionInferenceOutput:
        ...


def resolve_model_cache_dir(settings: Settings) -> Path:
    raw = Path(settings.whisper_model_cache_dir)
    if not raw.is_absolute():
        raw = BACKEND_ROOT / raw
    resolved = raw.resolve()
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


class FasterWhisperEngine:
    """Thread-safe Faster-Whisper wrapper loading weights lazily on first worker inference."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model: WhisperModel | None = None
        self._loaded_key: tuple[str, str, str, int, str] | None = None

    def get_or_load_model(self, settings: Settings) -> WhisperModel:
        cache_dir = resolve_model_cache_dir(settings)
        desired_key = (
            settings.whisper_model,
            settings.whisper_device,
            settings.whisper_compute_type,
            max(1, settings.whisper_cpu_threads),
            str(cache_dir),
        )
        with self._lock:
            if self._model is not None and self._loaded_key == desired_key:
                return self._model

            logger.info(
                "Initializing Faster-Whisper model=%s device=%s compute=%s threads=%s",
                desired_key[0],
                desired_key[1],
                desired_key[2],
                desired_key[3],
            )
            self._model = WhisperModel(
                settings.whisper_model,
                device=settings.whisper_device,
                compute_type=settings.whisper_compute_type,
                cpu_threads=max(1, settings.whisper_cpu_threads),
                download_root=str(cache_dir),
            )
            self._loaded_key = desired_key
            return self._model

    def transcribe_file(
        self,
        *,
        wav_path: Path,
        requested_language: str,
        settings: Settings,
    ) -> TranscriptionInferenceOutput:
        started_perf = time.perf_counter()
        model = self.get_or_load_model(settings)

        lang_arg = (
            None
            if not requested_language or requested_language.strip().lower() == "auto"
            else requested_language.strip().lower()
        )
        prompt_arg = (settings.whisper_initial_prompt or "").strip() or None
        raw_segments, info = model.transcribe(
            str(wav_path),
            task="transcribe",
            language=lang_arg,
            beam_size=max(1, settings.whisper_beam_size),
            condition_on_previous_text=settings.whisper_condition_on_previous_text,
            initial_prompt=prompt_arg,
            vad_filter=settings.whisper_vad_filter,
            word_timestamps=settings.whisper_word_timestamps,
        )

        segments: list[TranscribedSegmentData] = []
        text_parts: list[str] = []

        for idx, seg in enumerate(raw_segments):
            cleaned = (seg.text or "").strip()
            if not cleaned:
                continue
            start_s = max(0.0, round(float(seg.start), 3))
            end_s = max(start_s, round(float(seg.end), 3))

            words_payload: list[dict[str, Any]] | None = None
            if settings.whisper_word_timestamps and getattr(seg, "words", None):
                words_payload = [
                    {
                        "start": round(float(w.start), 3),
                        "end": round(float(w.end), 3),
                        "word": w.word,
                        "probability": round(float(w.probability), 4),
                    }
                    for w in seg.words
                ]

            segments.append(
                TranscribedSegmentData(
                    sequence_index=len(segments),
                    start_seconds=start_s,
                    end_seconds=end_s,
                    text=cleaned,
                    avg_logprob=round(float(seg.avg_logprob), 4)
                    if getattr(seg, "avg_logprob", None) is not None
                    else None,
                    no_speech_prob=round(float(seg.no_speech_prob), 4)
                    if getattr(seg, "no_speech_prob", None) is not None
                    else None,
                    compression_ratio=round(float(seg.compression_ratio), 4)
                    if getattr(seg, "compression_ratio", None) is not None
                    else None,
                    words_json=words_payload,
                )
            )
            text_parts.append(cleaned)

        elapsed = round(time.perf_counter() - started_perf, 3)
        full_text = " ".join(text_parts).strip()
        duration = round(float(getattr(info, "duration", 0.0) or 0.0), 3)
        detected_lang = getattr(info, "language", None)
        lang_prob = (
            round(float(info.language_probability), 4)
            if getattr(info, "language_probability", None) is not None
            else None
        )

        return TranscriptionInferenceOutput(
            full_text=full_text,
            detected_language=detected_lang,
            language_probability=lang_prob,
            audio_duration_seconds=duration,
            model_name=settings.whisper_model,
            compute_type=settings.whisper_compute_type,
            processing_duration_seconds=elapsed,
            vad_filter_used=settings.whisper_vad_filter,
            segments=segments,
        )


_default_engine = FasterWhisperEngine()


def get_default_transcription_engine() -> FasterWhisperEngine:
    return _default_engine
