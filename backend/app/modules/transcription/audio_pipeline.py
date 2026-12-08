"""Audio validation, container metadata extraction, and non-destructive PCM preparation using PyAV."""

from __future__ import annotations

import hashlib
import io
import os
import tempfile
import wave
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import av
import numpy as np
from fastapi import HTTPException, status

SUPPORTED_AUDIO_FORMATS: dict[str, tuple[str, set[str]]] = {
    "audio/wav": ("wav", {"wav"}),
    "audio/mpeg": ("mp3", {"mp3"}),
    "audio/mp4": ("m4a", {"mov,mp4,m4a,3gp,3g2,mj2", "mp4", "m4a"}),
    "audio/aac": ("aac", {"aac", "mov,mp4,m4a,3gp,3g2,mj2"}),
    "audio/ogg": ("ogg", {"ogg"}),
    "audio/flac": ("flac", {"flac"}),
    "audio/webm": ("webm", {"matroska,webm", "webm"}),
}

EXTENSION_TO_DEFAULT_MIME: dict[str, str] = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".opus": "audio/ogg",
    ".flac": "audio/flac",
    ".webm": "audio/webm",
}

CONTAINER_MIME_BY_NAME: dict[str, str] = {
    "wav": "audio/wav",
    "mp3": "audio/mpeg",
    "ogg": "audio/ogg",
    "flac": "audio/flac",
    "aac": "audio/aac",
    "matroska,webm": "audio/webm",
    "webm": "audio/webm",
    "mov,mp4,m4a,3gp,3g2,mj2": "audio/mp4",
}


@dataclass(frozen=True)
class ProbedAudioMetadata:
    mime_type: str
    extension: str
    size_bytes: int
    sha256_checksum: str
    duration_seconds: float
    sample_rate: int | None
    channels: int | None


def sanitize_display_filename(raw_name: str | None) -> str:
    base = Path(raw_name or "recording.bin").name.strip()
    cleaned = "".join(ch if (ch.isalnum() or ch in ("-", "_", ".", " ")) else "_" for ch in base)
    return (cleaned[:240] or "recording.bin")


def _detect_container_from_magic(content: bytes, original_filename: str | None) -> str | None:
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WAVE":
        return "audio/wav"
    if content.startswith(b"fLaC"):
        return "audio/flac"
    if content.startswith(b"OggS"):
        return "audio/ogg"
    if content.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm"
    if len(content) >= 12 and content[4:8] == b"ftyp":
        return "audio/mp4"
    if content.startswith(b"ID3") or (
        len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0
    ):
        ext = Path(original_filename or "").suffix.lower()
        if ext == ".aac":
            return "audio/aac"
        return "audio/mpeg"
    return None


def probe_and_validate_audio(
    *,
    content: bytes,
    original_filename: str | None,
    declared_mime: str | None,
    max_size_bytes: int,
    max_duration_seconds: float,
) -> ProbedAudioMetadata:
    """Validate file size, actual container/codec decodability, and duration limits."""
    size_bytes = len(content)
    if size_bytes == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded audio file is empty.",
        )
    if size_bytes > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Audio upload exceeds maximum allowed limit of {max_size_bytes // (1024 * 1024)} MB.",
        )

    # Sniff signature before opening PyAV to reject non-audio binaries quickly.
    magic_mime = _detect_container_from_magic(content, original_filename)
    if magic_mime is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail=(
                "Unsupported or unrecognized audio signature. Supported formats: "
                "MP3, WAV, M4A, AAC, OGG, FLAC, and WebM."
            ),
        )

    suffix = f".{SUPPORTED_AUDIO_FORMATS[magic_mime][0]}"
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        with av.open(tmp_path) as container:
            audio_streams = [s for s in container.streams if s.type == "audio"]
            if not audio_streams:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="Uploaded file does not contain a valid audio stream.",
                )
            stream = audio_streams[0]
            fmt_name = (container.format.name or "").lower()
            detected_mime = CONTAINER_MIME_BY_NAME.get(fmt_name) or magic_mime
            if detected_mime == "audio/mpeg" and magic_mime == "audio/aac":
                detected_mime = "audio/aac"

            if detected_mime not in SUPPORTED_AUDIO_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=(
                        "Unsupported audio container format. Supported formats: "
                        "MP3, WAV, M4A, AAC, OGG, FLAC, and WebM."
                    ),
                )

            sample_rate = getattr(stream, "rate", None) or getattr(
                stream.codec_context, "sample_rate", None
            )
            channels = getattr(stream, "channels", None) or getattr(
                stream.codec_context, "channels", None
            )

            # Actually decode frames to verify the file is not corrupted/truncated and compute exact duration
            decoded_samples = 0
            decoded_duration_acc = 0.0
            last_pts_end = 0.0
            try:
                for frame in container.decode(stream):
                    n_samples = int(frame.samples or 0)
                    decoded_samples += n_samples
                    sr = frame.sample_rate or sample_rate or 16000
                    decoded_duration_acc += n_samples / float(sr)
                    if sample_rate is None and frame.sample_rate:
                        sample_rate = frame.sample_rate
                    if channels is None and frame.layout and frame.layout.nb_channels:
                        channels = frame.layout.nb_channels
                    if frame.pts is not None and stream.time_base is not None:
                        last_pts_end = max(
                            last_pts_end,
                            float(frame.pts * stream.time_base)
                            + (n_samples / float(sr)),
                        )
            except av.FFmpegError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Uploaded audio file appears corrupted or cannot be decoded cleanly.",
                ) from exc

            # Prefer exact decoded PCM duration over VBR/container metadata guesses
            duration_seconds = 0.0
            if decoded_duration_acc > 0:
                duration_seconds = decoded_duration_acc
            elif container.duration is not None and container.duration > 0:
                duration_seconds = float(container.duration) / float(av.time_base)
            elif stream.duration is not None and stream.time_base is not None and stream.duration > 0:
                duration_seconds = float(stream.duration * stream.time_base)
            elif last_pts_end > 0:
                duration_seconds = last_pts_end

            if decoded_samples == 0 or duration_seconds <= 0.05:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="Uploaded audio contains no decodable audio samples.",
                )

            if duration_seconds > max_duration_seconds:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=(
                        f"Audio duration ({duration_seconds / 60:.1f} min) exceeds "
                        f"limit of {max_duration_seconds / 60:.0f} minutes."
                    ),
                )

    except HTTPException:
        raise
    except av.FFmpegError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Invalid or corrupted audio file.",
        ) from exc
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

    if declared_mime:
        normalized = declared_mime.split(";")[0].strip().lower()
        if normalized in ("video/webm",):
            normalized = "audio/webm"
        if normalized in ("audio/x-wav", "audio/wave"):
            normalized = "audio/wav"
        if normalized in ("audio/x-m4a",):
            normalized = "audio/mp4"
        if normalized in ("audio/mp3",):
            normalized = "audio/mpeg"
        if normalized in ("audio/x-flac",):
            normalized = "audio/flac"
        # Reject glaringly non-audio declared MIME types while permitting browser generic octet-stream
        if normalized and normalized != "application/octet-stream":
            if not normalized.startswith("audio/"):
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail="Declared Content-Type is not an audio media type.",
                )

    extension = SUPPORTED_AUDIO_FORMATS[detected_mime][0]
    checksum = hashlib.sha256(content).hexdigest()
    return ProbedAudioMetadata(
        mime_type=detected_mime,
        extension=extension,
        size_bytes=size_bytes,
        sha256_checksum=checksum,
        duration_seconds=round(duration_seconds, 3),
        sample_rate=sample_rate,
        channels=channels,
    )


def _extract_s16_mono_samples(resampled: av.AudioFrame) -> np.ndarray:
    """Extract exact valid PCM16 samples stripping any FFmpeg SIMD plane alignment padding."""
    arr = resampled.to_ndarray()
    mono = arr.reshape(-1)[: int(resampled.samples)]
    return np.ascontiguousarray(mono, dtype=np.int16)


def _decode_s16_mono_16k_chunks(
    *, source_bytes: bytes, source_extension: str
) -> Iterator[np.ndarray]:
    ext = (source_extension or "bin").lstrip(".")
    src_tmp: str | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{ext}") as sfile:
            sfile.write(source_bytes)
            src_tmp = sfile.name

        resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
        with av.open(src_tmp) as in_container:
            audio_streams = [s for s in in_container.streams if s.type == "audio"]
            if not audio_streams:
                raise ValueError("Source audio lacks any decodable audio stream.")

            for frame in in_container.decode(audio_streams[0]):
                for resampled in resampler.resample(frame):
                    chunk = _extract_s16_mono_samples(resampled)
                    if chunk.size:
                        yield chunk

            for resampled in resampler.resample(None):
                chunk = _extract_s16_mono_samples(resampled)
                if chunk.size:
                    yield chunk
    finally:
        if src_tmp and os.path.exists(src_tmp):
            try:
                os.unlink(src_tmp)
            except OSError:
                pass


def decode_audio_to_mono_16k_float32(
    *, source_bytes: bytes, source_extension: str
) -> tuple[np.ndarray, float]:
    """Decode audio in-memory into normalized 16 kHz mono float32 samples and exact duration."""
    chunks = list(
        _decode_s16_mono_16k_chunks(
            source_bytes=source_bytes, source_extension=source_extension
        )
    )
    if not chunks:
        raise ValueError("Source audio produced zero decodable samples.")
    pcm_s16 = np.concatenate(chunks)
    waveform = (pcm_s16.astype(np.float32) / 32768.0).clip(-1.0, 1.0)
    duration_seconds = round(float(waveform.shape[0]) / 16000.0, 3)
    return waveform, duration_seconds


def build_normalized_wav_playback_bytes(
    *, source_bytes: bytes, source_extension: str
) -> bytes:
    """Render an exact-timeline PCM16 16kHz mono WAV derivative for seek-safe browser playback."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav_out:
        wav_out.setnchannels(1)
        wav_out.setsampwidth(2)
        wav_out.setframerate(16000)
        for chunk in _decode_s16_mono_16k_chunks(
            source_bytes=source_bytes, source_extension=source_extension
        ):
            wav_out.writeframes(chunk.tobytes())
    return buf.getvalue()


@contextmanager
def prepare_whisper_input_wav(
    *,
    source_bytes: bytes,
    source_extension: str,
) -> Iterator[Path]:
    """Decode and resample private source audio to an exact mono 16kHz PCM16 WAV temp file.

    Preserves the original multi-channel file untouched for Phase 6.2 speaker diarization.
    """
    wav_tmp: str | None = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as wfile:
            wav_tmp = wfile.name

        with wave.open(wav_tmp, "wb") as wav_out:
            wav_out.setnchannels(1)
            wav_out.setsampwidth(2)
            wav_out.setframerate(16000)
            for chunk in _decode_s16_mono_16k_chunks(
                source_bytes=source_bytes, source_extension=source_extension
            ):
                wav_out.writeframes(chunk.tobytes())

        yield Path(wav_tmp)
    finally:
        if wav_tmp and os.path.exists(wav_tmp):
            try:
                os.unlink(wav_tmp)
            except OSError:
                pass
