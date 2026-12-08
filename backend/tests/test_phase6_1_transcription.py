"""Phase 6.1 integration tests: secure audio ingestion, durable queue, Faster-Whisper pipeline & RBAC."""

from __future__ import annotations

import hashlib
import io
import os
import subprocess
import uuid
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import av
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.modules.audit.models import AuditLog
from app.modules.calling.models import BusinessCall, CallRecording
from app.modules.crm.models import Customer, Lead
from app.modules.identity.models import Company, EmployeeProfile, User
from app.modules.identity.service import ensure_role
from app.modules.transcription.audio_pipeline import prepare_whisper_input_wav
from app.modules.transcription.engine import (
    FasterWhisperEngine,
    TranscribedSegmentData,
    TranscriptionInferenceOutput,
)
from app.modules.transcription.models import (
    AudioRecording,
    TranscriptionJob,
    TranscriptionResult,
    TranscriptionSegment,
)
from app.modules.transcription.service import (
    ingest_exotel_call_recording_for_transcription,
    recover_stale_jobs,
    run_worker_iteration,
)


def _make_audio_bytes(
    *,
    fmt: str,
    codec: str,
    duration_seconds: float = 1.0,
    sample_rate: int = 16000,
    channels: int = 1,
) -> bytes:
    """Encode deterministic PCM/compressed audio bytes cleanly in memory using PyAV."""
    total_samples = max(1, int(sample_rate * duration_seconds))
    t = np.arange(total_samples, dtype=np.float64) / float(sample_rate)
    mono = (np.sin(2.0 * np.pi * 440.0 * t) * 12000.0).astype(np.int16)

    if channels == 2:
        stereo_samples = np.column_stack((mono, mono // 2)).astype(np.int16)
        layout = "stereo"
        # Packed s16 shape for PyAV: (1, total_samples * channels)
        raw = stereo_samples.reshape(1, -1)
    else:
        layout = "mono"
        raw = mono.reshape(1, -1)

    buf = io.BytesIO()
    with av.open(buf, mode="w", format=fmt) as container:
        stream = container.add_stream(codec, rate=sample_rate)
        stream.layout = layout
        frame = av.AudioFrame.from_ndarray(raw, format="s16", layout=layout)
        frame.sample_rate = sample_rate
        for packet in stream.encode(frame):
            container.mux(packet)
        for packet in stream.encode(None):
            container.mux(packet)
    return buf.getvalue()


def _seed_tenant(
    db: Session,
    *,
    name: str = "Apex Builders",
    slug: str = "apex-builders",
    admin_email: str = "admin@apex.in",
    sales_email: str = "sales@apex.in",
) -> dict[str, Any]:
    comp = Company(name=name, slug=slug, status="ACTIVE")
    db.add(comp)
    db.flush()

    admin_role = ensure_role(db, "ADMIN")
    sales_role = ensure_role(db, "SALESPERSON")

    admin = User(
        company_id=comp.id,
        role_id=admin_role.id,
        email=admin_email,
        password_hash=hash_password("AdminPassword123!"),
        status="ACTIVE",
        is_active=True,
        token_version=1,
    )
    sales = User(
        company_id=comp.id,
        role_id=sales_role.id,
        email=sales_email,
        password_hash=hash_password("SalesPassword123!"),
        status="ACTIVE",
        is_active=True,
        token_version=1,
    )
    db.add_all([admin, sales])
    db.flush()

    db.add_all(
        [
            EmployeeProfile(
                company_id=comp.id,
                user_id=admin.id,
                full_name=f"{name} Admin",
                phone="+919820000010",
                designation="Director",
            ),
            EmployeeProfile(
                company_id=comp.id,
                user_id=sales.id,
                full_name=f"{name} Salesperson",
                phone="+919820000020",
                designation="Sales Executive",
            ),
        ]
    )

    cust = Customer(
        company_id=comp.id,
        full_name="Vikram Joshi",
        primary_phone="+919820000030",
        contact_consent=True,
        created_by_user_id=admin.id,
    )
    db.add(cust)
    db.flush()

    lead = Lead(
        company_id=comp.id,
        customer_id=cust.id,
        assigned_to_user_id=sales.id,
        assigned_by_user_id=admin.id,
        status="NEW",
        priority="HIGH",
        created_by_user_id=admin.id,
    )
    db.add(lead)
    db.commit()

    return {
        "company": comp,
        "admin": admin,
        "sales": sales,
        "customer": cust,
        "lead": lead,
    }


def _login_headers(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "client_type": "MOBILE_APP"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _build_client(
    db_session_factory: sessionmaker[Session],
    *,
    tmp_path: Path,
    extra_settings: dict[str, Any] | None = None,
) -> tuple[TestClient, Settings]:
    base = get_settings()
    overrides: dict[str, Any] = {
        **base.model_dump(),
        "local_storage_dir": str(tmp_path / "storage"),
    }
    if extra_settings:
        overrides.update(extra_settings)
    custom_settings = Settings(**overrides)

    def _override_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: custom_settings
    return TestClient(app), custom_settings


class _FakeMultilingualEngine:
    """Fast deterministic engine double returning Hindi+English Devanagari/Latin segments."""

    def __init__(self, *, language: str = "hi", probability: float = 0.942) -> None:
        self.language = language
        self.probability = probability
        self.calls: list[dict[str, Any]] = []

    def transcribe_file(
        self,
        *,
        wav_path: Path,
        requested_language: str,
        settings: Settings,
    ) -> TranscriptionInferenceOutput:
        with wave.open(str(wav_path), "rb") as wf:
            assert wf.getnchannels() == 1
            assert wf.getframerate() == 16000
            assert wf.getsampwidth() == 2
            duration = round(wf.getnframes() / float(wf.getframerate()), 3)

        self.calls.append(
            {
                "wav_exists": wav_path.exists(),
                "requested_language": requested_language,
                "model": settings.whisper_model,
            }
        )
        return TranscriptionInferenceOutput(
            full_text="नमस्ते सर, मुझे 2 BHK फ्लैट देखना है। Budget around 65 lakh है।",
            detected_language=self.language,
            language_probability=self.probability,
            audio_duration_seconds=duration,
            model_name=settings.whisper_model,
            compute_type=settings.whisper_compute_type,
            processing_duration_seconds=0.42,
            vad_filter_used=settings.whisper_vad_filter,
            segments=[
                TranscribedSegmentData(
                    sequence_index=0,
                    start_seconds=0.0,
                    end_seconds=0.55,
                    text="नमस्ते सर, मुझे 2 BHK फ्लैट देखना है।",
                    avg_logprob=-0.21,
                    no_speech_prob=0.02,
                    compression_ratio=1.18,
                ),
                TranscribedSegmentData(
                    sequence_index=1,
                    start_seconds=0.55,
                    end_seconds=duration or 1.0,
                    text="Budget around 65 lakh है।",
                    avg_logprob=-0.25,
                    no_speech_prob=0.03,
                    compression_ratio=1.12,
                ),
            ],
        )


class _FailingEngine:
    def transcribe_file(
        self,
        *,
        wav_path: Path,
        requested_language: str,
        settings: Settings,
    ) -> TranscriptionInferenceOutput:
        raise RuntimeError("Simulated CTranslate2 inference error on CPU thread\nwith stack detail")


def test_rbac_blocks_unauthenticated_salesperson_and_cross_tenant(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    tenant_a = _seed_tenant(
        db_session,
        name="Alpha Builders",
        slug="alpha-builders",
        admin_email="admin@alpha.in",
        sales_email="sales@alpha.in",
    )
    tenant_b = _seed_tenant(
        db_session,
        name="Beta Builders",
        slug="beta-builders",
        admin_email="admin@beta.in",
        sales_email="sales@beta.in",
    )
    client, _ = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        wav_bytes = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=0.8)

        # 1. Unauthenticated access rejected cleanly
        assert client.get("/api/v1/ai/transcription/overview").status_code == 401
        assert client.get("/api/v1/ai/transcription/recordings").status_code == 401

        admin_a_h = _login_headers(client, "admin@alpha.in", "AdminPassword123!")
        sales_a_h = _login_headers(client, "sales@alpha.in", "SalesPassword123!")
        admin_b_h = _login_headers(client, "admin@beta.in", "AdminPassword123!")

        # 2. Admin uploads valid recording in Tenant A
        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("site_visit.wav", wav_bytes, "audio/wav")},
            data={
                "title": "Alpha Customer Discussion",
                "consent_confirmed": "true",
                "customer_id": str(tenant_a["customer"].id),
                "employee_id": str(tenant_a["sales"].id),
                "start_transcription": "true",
            },
            headers=admin_a_h,
        )
        assert up.status_code == 201, up.text
        rec_id = up.json()["id"]
        job_id = up.json()["latest_job"]["id"]

        # 3. Salesperson strictly forbidden from ALL AI transcription endpoints
        sales_checks = [
            client.get("/api/v1/ai/transcription/overview", headers=sales_a_h),
            client.post(
                "/api/v1/ai/transcription/recordings",
                files={"file": ("s.wav", wav_bytes, "audio/wav")},
                data={"title": "Blocked", "consent_confirmed": "true"},
                headers=sales_a_h,
            ),
            client.get("/api/v1/ai/transcription/recordings", headers=sales_a_h),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=sales_a_h),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/stream", headers=sales_a_h),
            client.post(f"/api/v1/ai/transcription/recordings/{rec_id}/jobs", headers=sales_a_h),
            client.get(f"/api/v1/ai/transcription/jobs/{job_id}", headers=sales_a_h),
            client.post(f"/api/v1/ai/transcription/jobs/{job_id}/retry", headers=sales_a_h),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/transcript", headers=sales_a_h),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/segments", headers=sales_a_h),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/export?format=txt", headers=sales_a_h),
            client.delete(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=sales_a_h),
        ]
        for resp in sales_checks:
            assert resp.status_code == 403, f"Expected 403, got {resp.status_code}: {resp.text}"

        # 4. Tenant B Admin cannot access Tenant A's recordings or jobs
        assert client.get(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=admin_b_h).status_code == 404
        assert client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/stream", headers=admin_b_h).status_code == 404
        assert client.post(f"/api/v1/ai/transcription/recordings/{rec_id}/jobs", headers=admin_b_h).status_code == 404
        assert client.get(f"/api/v1/ai/transcription/jobs/{job_id}", headers=admin_b_h).status_code == 404
        assert client.delete(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=admin_b_h).status_code == 404

        # 5. Cross-company entity binding rejected on upload
        cross_bind = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("cross.wav", wav_bytes, "audio/wav")},
            data={
                "title": "Cross Tenant Bind",
                "consent_confirmed": "true",
                "customer_id": str(tenant_b["customer"].id),
            },
            headers=admin_a_h,
        )
        assert cross_bind.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_upload_validation_and_supported_formats(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    _seed_tenant(db_session)
    client, _ = _build_client(
        db_session_factory,
        tmp_path=tmp_path,
        extra_settings={"max_audio_upload_mb": 1, "max_audio_duration_minutes": 1},
    )
    try:
        admin_h = _login_headers(client, "admin@apex.in", "AdminPassword123!")

        wav_bytes = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=0.7)

        # 1. Consent checkbox required
        no_consent = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("call.wav", wav_bytes, "audio/wav")},
            data={"title": "No Consent", "consent_confirmed": "false"},
            headers=admin_h,
        )
        assert no_consent.status_code == 400
        assert "consent" in no_consent.json()["detail"].lower()

        # 2. Fake corrupted payload disguised as .mp3 rejected cleanly
        corrupt = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("fake.mp3", b"ID3-not-really-valid-audio-frames" * 8, "audio/mpeg")},
            data={"title": "Corrupt Upload", "consent_confirmed": "true"},
            headers=admin_h,
        )
        assert corrupt.status_code in (400, 415)

        # 3. Empty file rejected
        empty_up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("empty.wav", b"", "audio/wav")},
            data={"title": "Empty Audio", "consent_confirmed": "true"},
            headers=admin_h,
        )
        assert empty_up.status_code == 400

        # 4. Non-audio executable MIME rejected
        bad_mime = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("payload.wav", wav_bytes, "application/x-msdownload")},
            data={"title": "Bad Mime", "consent_confirmed": "true"},
            headers=admin_h,
        )
        assert bad_mime.status_code == 415

        # 5. Exceeding max_audio_upload_mb=1 rejected with 413
        oversized = b"RIFF" + b"\x00" * (1024 * 1024 + 512)
        over_size_resp = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("huge.wav", oversized, "audio/wav")},
            data={"title": "Oversized Upload", "consent_confirmed": "true"},
            headers=admin_h,
        )
        assert over_size_resp.status_code == 413

        # 6. Exceeding max_audio_duration_minutes=1 (63s compressed MP3 well under 1MB) rejected with 400
        long_mp3 = _make_audio_bytes(
            fmt="mp3", codec="mp3", duration_seconds=63.0, sample_rate=16000
        )
        assert len(long_mp3) < 1024 * 1024
        over_dur_resp = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("long.mp3", long_mp3, "audio/mpeg")},
            data={"title": "Too Long Recording", "consent_confirmed": "true"},
            headers=admin_h,
        )
        assert over_dur_resp.status_code == 413
        assert "duration" in over_dur_resp.json()["detail"].lower()

        # 7. Valid uploads across WAV, MP3, M4A/AAC, OGG, FLAC, and WebM succeed cleanly
        format_cases = [
            ("sample.wav", "audio/wav", _make_audio_bytes(fmt="wav", codec="pcm_s16le")),
            ("sample.mp3", "audio/mpeg", _make_audio_bytes(fmt="mp3", codec="mp3")),
            ("sample.m4a", "audio/mp4", _make_audio_bytes(fmt="mp4", codec="aac")),
            ("sample.ogg", "audio/ogg", _make_audio_bytes(fmt="ogg", codec="libopus", sample_rate=48000)),
            ("sample.flac", "audio/flac", _make_audio_bytes(fmt="flac", codec="flac")),
            ("sample.webm", "audio/webm", _make_audio_bytes(fmt="webm", codec="libopus", sample_rate=48000)),
        ]
        for fname, mime, payload in format_cases:
            res = client.post(
                "/api/v1/ai/transcription/recordings",
                files={"file": (fname, payload, mime)},
                data={
                    "title": f"Valid {fname}",
                    "consent_confirmed": "true",
                    "start_transcription": "false",
                },
                headers=admin_h,
            )
            assert res.status_code == 201, f"Failed {fname}: {res.text}"
            body = res.json()
            assert body["mime_type"] == mime
            assert body["duration_seconds"] > 0.4
            assert body["sha256_checksum"] == hashlib.sha256(payload).hexdigest()
            assert body["latest_job"] is None
    finally:
        app.dependency_overrides.clear()


def test_non_destructive_stereo_preservation_worker_lifecycle_export_streaming_and_delete(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    seed = _seed_tenant(db_session)
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@apex.in", "AdminPassword123!")

        # Upload a stereo WAV so we prove Phase 6.1 preserves stereo channels untouched on disk
        stereo_wav = _make_audio_bytes(
            fmt="wav", codec="pcm_s16le", duration_seconds=1.1, channels=2
        )
        expected_sha = hashlib.sha256(stereo_wav).hexdigest()

        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("stereo_call.wav", stereo_wav, "audio/wav")},
            data={
                "title": "Stereo Sales Pitch — Baner 2 BHK",
                "consent_confirmed": "true",
                "customer_id": str(seed["customer"].id),
                "employee_id": str(seed["sales"].id),
                "notes": "Recorded with consent on office line",
                "start_transcription": "true",
                "requested_language": "auto",
            },
            headers=admin_h,
        )
        assert up.status_code == 201, up.text
        created = up.json()
        rec_id = created["id"]
        job_id = created["latest_job"]["id"]
        assert created["channels"] == 2
        assert created["latest_job"]["status"] == "QUEUED"

        # Verify calling summary remains completely unaffected (0 calls, 0 simulated, 0 recordings)
        calling_summary = client.get("/api/v1/calling/summary", headers=admin_h).json()
        assert calling_summary["total_calls"] == 0
        assert calling_summary["available_recordings"] == 0

        # Duplicate job creation blocked while queued
        dup_job = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/jobs",
            json={"requested_language": "auto"},
            headers=admin_h,
        )
        assert dup_job.status_code == 409

        # Overview reflects queued job
        ov1 = client.get("/api/v1/ai/transcription/overview", headers=admin_h).json()
        assert ov1["total_recordings"] == 1
        assert ov1["queued_jobs"] == 1
        assert ov1["completed_transcriptions"] == 0

        # Simulate worker failure first -> sanitize error -> retry -> succeed cleanly
        with db_session_factory() as wdb:
            failed_job = run_worker_iteration(
                wdb,
                worker_id="pytest-worker-1",
                settings=settings,
                engine=_FailingEngine(),
            )
            assert failed_job is not None
            assert failed_job.status == "FAILED"
            assert "\n" not in (failed_job.error_message or "")
            assert "Simulated CTranslate2" in (failed_job.error_message or "")

        retried = client.post(
            f"/api/v1/ai/transcription/jobs/{job_id}/retry", headers=admin_h
        )
        assert retried.status_code == 200, retried.text
        assert retried.json()["status"] == "QUEUED"
        assert retried.json()["attempt_number"] == 2

        fake_engine = _FakeMultilingualEngine(language="hi", probability=0.9512)
        with db_session_factory() as wdb:
            done_job = run_worker_iteration(
                wdb,
                worker_id="pytest-worker-1",
                settings=settings,
                engine=fake_engine,
            )
            assert done_job is not None
            assert done_job.status == "COMPLETED"
            assert len(fake_engine.calls) == 1
            # No idle jobs left
            assert run_worker_iteration(wdb, worker_id="w", settings=settings, engine=fake_engine) is None

        # Verify stored original stereo audio on disk is untouched bit-for-bit
        with db_session_factory() as check_db:
            rec_row = check_db.scalar(
                select(AudioRecording).where(AudioRecording.id == uuid.UUID(rec_id))
            )
            assert rec_row is not None and rec_row.object_key is not None
            stored_path = Path(settings.local_storage_dir) / rec_row.object_key
            assert stored_path.exists()
            assert hashlib.sha256(stored_path.read_bytes()).hexdigest() == expected_sha
            # Original filename not used on disk
            assert "stereo_call" not in stored_path.name

        # Verify overview, library filters, detail, segment search & exports
        ov2 = client.get("/api/v1/ai/transcription/overview", headers=admin_h).json()
        assert ov2["completed_transcriptions"] == 1
        assert ov2["queued_jobs"] == 0
        assert ov2["languages_detected"] == ["hi"]
        assert ov2["total_processed_audio_seconds"] > 0.9

        filtered = client.get(
            "/api/v1/ai/transcription/recordings?job_status=COMPLETED&language=hi&search=Baner",
            headers=admin_h,
        )
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1
        assert filtered.json()["items"][0]["customer_name"] == "Vikram Joshi"

        transcript = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/transcript", headers=admin_h
        )
        assert transcript.status_code == 200
        tjson = transcript.json()
        assert tjson["detected_language"] == "hi"
        assert len(tjson["segments"]) == 2
        assert "नमस्ते" in tjson["segments"][0]["text"]

        segs_filtered = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/segments?search=65",
            headers=admin_h,
        )
        assert segs_filtered.status_code == 200
        assert len(segs_filtered.json()) == 1
        assert "65 lakh" in segs_filtered.json()[0]["text"]

        txt_exp = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/export?format=txt",
            headers=admin_h,
        )
        assert txt_exp.status_code == 200
        assert "Automated AI transcript" in txt_exp.text
        assert "नमस्ते" in txt_exp.text

        srt_exp = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/export?format=srt",
            headers=admin_h,
        )
        assert srt_exp.status_code == 200
        assert "00:00:00,000 --> 00:00:00,550" in srt_exp.text

        vtt_exp = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/export?format=vtt",
            headers=admin_h,
        )
        assert vtt_exp.status_code == 200
        assert vtt_exp.text.startswith("WEBVTT")

        # HTTP 200 & 206 byte-range audio streaming
        stream_full = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/stream", headers=admin_h
        )
        assert stream_full.status_code == 200
        assert stream_full.headers["accept-ranges"] == "bytes"
        assert stream_full.content == stereo_wav

        stream_partial = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/stream",
            headers={**admin_h, "Range": "bytes=0-127"},
        )
        assert stream_partial.status_code == 206
        assert stream_partial.headers["content-range"] == f"bytes 0-127/{len(stereo_wav)}"
        assert stream_partial.content == stereo_wav[:128]

        stream_bad_range = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/stream",
            headers={**admin_h, "Range": "bytes=99999999-"},
        )
        assert stream_bad_range.status_code == 416

        # Delete removes file on disk and cascades derived transcript
        deleted = client.delete(
            f"/api/v1/ai/transcription/recordings/{rec_id}",
            headers=admin_h,
        )
        assert deleted.status_code == 200, deleted.text
        assert deleted.json()["status"] == "DELETED"
        assert not stored_path.exists()
        assert (
            client.get(
                f"/api/v1/ai/transcription/recordings/{rec_id}/stream", headers=admin_h
            ).status_code
            == 410
        )
        assert (
            client.get("/api/v1/ai/transcription/recordings", headers=admin_h).json()["total"]
            == 0
        )
    finally:
        app.dependency_overrides.clear()


def test_stale_job_recovery_and_mock_call_rejection_bridge(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    seed = _seed_tenant(db_session)
    client, settings = _build_client(
        db_session_factory,
        tmp_path=tmp_path,
        extra_settings={
            "transcription_stale_job_timeout_seconds": 60,
            "transcription_max_retries": 2,
        },
    )
    try:
        admin_h = _login_headers(client, "admin@apex.in", "AdminPassword123!")
        wav_bytes = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=0.6)

        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("stale_test.wav", wav_bytes, "audio/wav")},
            data={"title": "Stale Recovery Test", "consent_confirmed": "true"},
            headers=admin_h,
        )
        assert up.status_code == 201
        job_id = uuid.UUID(up.json()["latest_job"]["id"])

        # Put job into stale PROCESSING state
        with db_session_factory() as db:
            job = db.scalar(select(TranscriptionJob).where(TranscriptionJob.id == job_id))
            assert job is not None
            stale_ts = datetime.now(timezone.utc) - timedelta(minutes=10)
            job.status = "PROCESSING"
            job.worker_id = "crashed-worker"
            job.started_at = stale_ts
            job.heartbeat_at = stale_ts
            db.commit()

            # Attempt 1 < max_attempts (2) -> recovered to QUEUED
            assert recover_stale_jobs(db, settings=settings) == 1
            db.refresh(job)
            assert job.status == "QUEUED"
            assert job.attempt_number == 2

            # Make attempt 2 also go stale -> hits max_attempts -> FAILED cleanly
            job.status = "PROCESSING"
            job.worker_id = "crashed-worker-2"
            job.started_at = stale_ts
            job.heartbeat_at = stale_ts
            db.commit()

            assert recover_stale_jobs(db, settings=settings) == 1
            db.refresh(job)
            assert job.status == "FAILED"

        # Future Exotel bridge strictly blocks synthetic MOCK calls
        with db_session_factory() as db:
            bcall = BusinessCall(
                company_id=seed["company"].id,
                employee_id=seed["sales"].id,
                customer_id=seed["customer"].id,
                provider_name="MOCK",
                is_simulated=True,
                from_number="+919820000020",
                to_number="+919820000030",
                status="COMPLETED",
                recording_status="STORED",
                consent_notice_status="IN_APP_ACKNOWLEDGED",
                network_verification_status="VERIFIED_OFFICE_IP",
            )
            db.add(bcall)
            db.flush()
            crec = CallRecording(
                company_id=seed["company"].id,
                business_call_id=bcall.id,
                storage_backend="local",
                object_key="fake/key.wav",
                mime_type="audio/wav",
                status="AVAILABLE",
            )
            db.add(crec)
            db.commit()

            with pytest.raises(Exception) as exc_info:
                ingest_exotel_call_recording_for_transcription(
                    db,
                    call_recording=crec,
                    business_call=bcall,
                    admin_user=seed["admin"],
                    settings=settings,
                )
            assert "Synthetic MOCK call" in str(exc_info.value)
    finally:
        app.dependency_overrides.clear()


def test_real_faster_whisper_local_cpu_inference_on_spoken_audio(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Verify actual local Faster-Whisper model execution on spoken speech WAV."""
    if os.name != "nt":
        pytest.skip("Windows SAPI speech generation check runs on Windows.")

    speech_wav = tmp_path / "real_spoken_query.wav"
    ps_cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{str(speech_wav)}'); "
        "$s.Speak('Hello, please send me the floor plan and price list for the two bedroom apartment.'); "
        "$s.SetOutputToNull(); $s.Dispose()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_cmd],
        check=True,
        timeout=30,
    )
    assert speech_wav.exists() and speech_wav.stat().st_size > 10000

    _seed_tenant(db_session)
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@apex.in", "AdminPassword123!")
        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("real_spoken_query.wav", speech_wav.read_bytes(), "audio/wav")},
            data={
                "title": "Real Local Whisper Test",
                "consent_confirmed": "true",
                "start_transcription": "true",
                "requested_language": "auto",
            },
            headers=admin_h,
        )
        assert up.status_code == 201, up.text
        rec_id = up.json()["id"]

        with db_session_factory() as wdb:
            done_job = run_worker_iteration(
                wdb,
                worker_id="real-whisper-test-worker",
                settings=settings,
                engine=FasterWhisperEngine(),
            )
            assert done_job is not None
            assert done_job.status == "COMPLETED", done_job.error_message

        transcript = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/transcript",
            headers=admin_h,
        ).json()
        assert transcript["detected_language"] == "en"
        assert transcript["segment_count"] >= 1
        lowered = transcript["full_text"].lower()
        assert "floor plan" in lowered or "apartment" in lowered or "price list" in lowered
        assert len(transcript["segments"]) >= 1
        assert transcript["segments"][0]["end_seconds"] >= transcript["segments"][0]["start_seconds"]

        # Verify audit trail logged upload & completion
        with db_session_factory() as check_db:
            actions = {
                row.action
                for row in check_db.scalars(select(AuditLog)).all()
            }
            assert "AI_AUDIO_UPLOADED" in actions
            assert "AI_TRANSCRIPTION_COMPLETED" in actions
    finally:
        app.dependency_overrides.clear()


def test_worker_cli_once_entrypoint_and_heartbeat_flow(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify standalone worker CLI (`--once`) boots cleanly using get_session_factory()."""
    from app.workers import transcription_worker

    _seed_tenant(db_session)
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@apex.in", "AdminPassword123!")
        wav_bytes = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=0.8)
        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("worker_cli.wav", wav_bytes, "audio/wav")},
            data={"title": "Worker CLI Test", "consent_confirmed": "true"},
            headers=admin_h,
        )
        assert up.status_code == 201
        job_id = uuid.UUID(up.json()["latest_job"]["id"])

        monkeypatch.setattr(transcription_worker, "get_session_factory", lambda: db_session_factory)
        monkeypatch.setattr(transcription_worker, "get_settings", lambda: settings)
        monkeypatch.setattr(
            "app.modules.transcription.service.get_default_transcription_engine",
            lambda: _FakeMultilingualEngine(language="mr", probability=0.91),
        )

        exit_code = transcription_worker.main(
            ["--once", "--worker-id", "pytest-cli-worker"]
        )
        assert exit_code == 0

        job_resp = client.get(f"/api/v1/ai/transcription/jobs/{job_id}", headers=admin_h)
        assert job_resp.status_code == 200
        assert job_resp.json()["status"] == "COMPLETED"
        assert job_resp.json()["worker_id"] == "pytest-cli-worker"
    finally:
        app.dependency_overrides.clear()
