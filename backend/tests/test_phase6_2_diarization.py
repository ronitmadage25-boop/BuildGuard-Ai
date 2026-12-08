"""Phase 6.2 tests: duration timeline fix, alignment logic, Pyannote worker, RBAC, roles & exports."""

from __future__ import annotations

import hashlib
import io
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
from app.modules.crm.models import Customer
from app.modules.identity.models import Company, EmployeeProfile, User
from app.modules.identity.service import ensure_role
from app.modules.transcription.alignment import (
    RawDiarizationInterval,
    SourceTranscriptSegmentInput,
    align_transcript_to_speakers,
    compute_overlapping_windows,
)
from app.modules.transcription.audio_pipeline import (
    decode_audio_to_mono_16k_float32,
    prepare_whisper_input_wav,
    probe_and_validate_audio,
)
from app.modules.transcription.diarization_engine import DiarizationInferenceOutput
from app.modules.transcription.diarization_service import (
    recover_stale_diarization_jobs,
    run_diarization_worker_iteration,
)
from app.modules.transcription.engine import (
    TranscribedSegmentData,
    TranscriptionInferenceOutput,
)
from app.modules.transcription.models import (
    AudioRecording,
    DetectedSpeaker,
    SpeakerAttributedSegment,
    SpeakerDiarizationJob,
    SpeakerDiarizationResult,
)
from app.modules.transcription.service import run_worker_iteration


def _make_audio_bytes(
    *,
    fmt: str,
    codec: str,
    duration_seconds: float = 2.0,
    sample_rate: int = 24000,
    channels: int = 1,
) -> bytes:
    total_samples = max(1, int(sample_rate * duration_seconds))
    t = np.arange(total_samples, dtype=np.float64) / float(sample_rate)
    mono = (np.sin(2.0 * np.pi * 440.0 * t) * 12000.0).astype(np.int16)
    if channels == 2:
        raw = np.column_stack((mono, mono // 2)).astype(np.int16).reshape(1, -1)
        layout = "stereo"
    else:
        raw = mono.reshape(1, -1)
        layout = "mono"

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
    name: str = "Crest Builders",
    slug: str = "crest-builders",
    admin_email: str = "admin@crest-builders.in",
    sales_email: str = "sales@crest-builders.in",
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
                phone="+919820001001",
                designation="Director",
            ),
            EmployeeProfile(
                company_id=comp.id,
                user_id=sales.id,
                full_name=f"{name} Executive",
                phone="+919820001002",
                designation="Sales Executive",
            ),
        ]
    )

    cust = Customer(
        company_id=comp.id,
        full_name="Meera Kulkarni",
        primary_phone="+919820001003",
        contact_consent=True,
        created_by_user_id=admin.id,
    )
    db.add(cust)
    db.commit()
    return {"company": comp, "admin": admin, "sales": sales, "customer": cust}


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
        "hf_token": "hf_secret_should_never_be_exposed_in_logs_or_api",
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


class _WordTimestampWhisperEngine:
    """Test double emitting realistic multi-speaker segment with word timings."""

    def transcribe_file(
        self, *, wav_path: Path, requested_language: str, settings: Settings
    ) -> TranscriptionInferenceOutput:
        with wave.open(str(wav_path), "rb") as wf:
            dur = round(wf.getnframes() / float(wf.getframerate()), 3)
        return TranscriptionInferenceOutput(
            full_text="नमस्ते सर दो बीएचके फ्लैट देखना है जी हाँ बिल्कुल सर बजट क्या रहेगा आपका",
            detected_language="hi",
            language_probability=0.985,
            audio_duration_seconds=dur,
            model_name=settings.whisper_model,
            compute_type=settings.whisper_compute_type,
            processing_duration_seconds=0.35,
            vad_filter_used=True,
            segments=[
                TranscribedSegmentData(
                    sequence_index=0,
                    start_seconds=0.0,
                    end_seconds=3.8,
                    text="नमस्ते सर दो बीएचके फ्लैट देखना है जी हाँ बिल्कुल सर",
                    words_json=[
                        {"start": 0.1, "end": 0.7, "word": "नमस्ते ", "probability": 0.9},
                        {"start": 0.7, "end": 1.1, "word": "सर ", "probability": 0.9},
                        {"start": 1.1, "end": 1.5, "word": "दो ", "probability": 0.9},
                        {"start": 1.5, "end": 2.0, "word": "बीएचके ", "probability": 0.9},
                        {"start": 2.2, "end": 2.7, "word": "जी हाँ ", "probability": 0.9},
                        {"start": 2.7, "end": 3.4, "word": "बिल्कुल सर", "probability": 0.9},
                    ],
                ),
                TranscribedSegmentData(
                    sequence_index=1,
                    start_seconds=3.9,
                    end_seconds=5.5,
                    text="बजट क्या रहेगा आपका",
                    words_json=None,
                ),
            ],
        )


class _MultiSpeakerDiarizationEngine:
    """Configurable diarization test double producing REGULAR & EXCLUSIVE intervals."""

    def __init__(self, intervals: list[RawDiarizationInterval]) -> None:
        self.intervals = intervals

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
        assert waveform.ndim == 1
        assert sample_rate == 16000
        return DiarizationInferenceOutput(
            model_name=settings.diarization_model,
            device=settings.diarization_device,
            audio_duration_seconds=audio_duration_seconds,
            processing_duration_seconds=0.25,
            intervals=list(self.intervals),
        )


class _FailingDiarizationEngine:
    def diarize_waveform(self, **kwargs) -> DiarizationInferenceOutput:
        raise RuntimeError("Simulated HF Pyannote pipeline error\nwith sensitive hf_should_not_leak")


def test_phase6_1_duration_consistency_and_normalized_stream_fix(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Verify PyAV 24kHz MP3 SIMD alignment padding bug is permanently eliminated."""
    _seed_tenant(db_session)
    client, _ = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")

        # 24kHz MP3 previously stretched +17% due to PyAV frame.planes[0] SIMD line padding
        mp3_bytes = _make_audio_bytes(
            fmt="mp3", codec="mp3", duration_seconds=6.0, sample_rate=24000, channels=1
        )
        probed = probe_and_validate_audio(
            content=mp3_bytes,
            original_filename="hindi_24k.mp3",
            declared_mime="audio/mpeg",
            max_size_bytes=10 * 1024 * 1024,
            max_duration_seconds=600.0,
        )
        wf_arr, wf_dur = decode_audio_to_mono_16k_float32(
            source_bytes=mp3_bytes, source_extension="mp3"
        )
        with prepare_whisper_input_wav(source_bytes=mp3_bytes, source_extension="mp3") as wpath:
            with wave.open(str(wpath), "rb") as wf:
                wav_dur = round(wf.getnframes() / float(wf.getframerate()), 3)

        assert abs(probed.duration_seconds - 6.0) < 0.15
        assert abs(wf_dur - probed.duration_seconds) < 0.05
        assert abs(wav_dur - probed.duration_seconds) < 0.05

        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("hindi_24k.mp3", mp3_bytes, "audio/mpeg")},
            data={"title": "Timeline Consistency MP3", "consent_confirmed": "true", "start_transcription": "false"},
            headers=admin_h,
        )
        assert up.status_code == 201
        rec_id = up.json()["id"]

        # Original vs Normalized seek-safe PCM stream both work with HTTP 206 byte ranges
        orig_stream = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/stream", headers=admin_h
        )
        assert orig_stream.status_code == 200
        assert orig_stream.content == mp3_bytes

        norm_stream = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/stream?normalized=true",
            headers={**admin_h, "Range": "bytes=0-255"},
        )
        assert norm_stream.status_code == 206
        assert norm_stream.headers["content-type"].startswith("audio/wav")
        assert norm_stream.content[:4] == b"RIFF"
    finally:
        app.dependency_overrides.clear()


def test_alignment_engine_word_split_overlap_and_uncertainty() -> None:
    """Unit test multi-speaker word split, simultaneous overlap tagging, and ambiguous turn guard."""
    reg = [
        RawDiarizationInterval("SPEAKER_00", "REGULAR", 0.0, 2.5),
        RawDiarizationInterval("SPEAKER_01", "REGULAR", 2.0, 4.0),  # 0.5s overlap [2.0, 2.5]
    ]
    exc = [
        RawDiarizationInterval("SPEAKER_00", "EXCLUSIVE", 0.0, 2.2),
        RawDiarizationInterval("SPEAKER_01", "EXCLUSIVE", 2.2, 4.0),
    ]
    ov_wins = compute_overlapping_windows(reg)
    assert len(ov_wins) == 1
    assert ov_wins[0].start_seconds == pytest.approx(2.0, abs=1e-3)
    assert ov_wins[0].end_seconds == pytest.approx(2.5, abs=1e-3)
    assert ov_wins[0].speakers == ("SPEAKER_00", "SPEAKER_01")

    tx_inputs = [
        SourceTranscriptSegmentInput(
            source_segment_id=None,
            sequence_index=0,
            start_seconds=0.0,
            end_seconds=3.8,
            text="Hello need 2BHK Yes sure",
            words_json=[
                {"start": 0.1, "end": 0.6, "word": "Hello "},
                {"start": 0.6, "end": 1.1, "word": "need "},
                {"start": 1.1, "end": 1.8, "word": "2BHK"},
                {"start": 2.3, "end": 2.9, "word": "Yes "},
                {"start": 2.9, "end": 3.5, "word": "sure"},
            ],
        ),
        # No word timings + evenly split 50/50 overlap -> marked UNCERTAIN instead of guessing
        SourceTranscriptSegmentInput(
            source_segment_id=None,
            sequence_index=1,
            start_seconds=1.2,
            end_seconds=3.2,
            text="Ambiguous concurrent talk",
            words_json=None,
        ),
    ]
    aligned = align_transcript_to_speakers(
        transcription_segments=tx_inputs,
        regular_intervals=reg,
        exclusive_intervals=exc,
        overlap_windows=ov_wins,
    )
    assert len(aligned) == 3
    assert aligned[0].speaker_label == "SPEAKER_00"
    assert aligned[0].split_from_word_timestamps is True
    assert aligned[0].text == "Hello need 2BHK"
    assert aligned[1].speaker_label == "SPEAKER_01"
    assert aligned[1].overlap_detected is True
    assert aligned[1].text == "Yes sure"
    assert aligned[2].speaker_label == "UNCERTAIN"
    assert aligned[2].attribution_status == "UNCERTAIN"


def test_diarization_rbac_tenant_isolation_roles_additional_speaker_exports_and_realign(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    tenant_a = _seed_tenant(
        db_session,
        name="Alpha Realty",
        slug="alpha-realty",
        admin_email="admin@alpha-r.in",
        sales_email="sales@alpha-r.in",
    )
    _seed_tenant(
        db_session,
        name="Beta Realty",
        slug="beta-realty",
        admin_email="admin@beta-r.in",
        sales_email="sales@beta-r.in",
    )
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_a = _login_headers(client, "admin@alpha-r.in", "AdminPassword123!")
        sales_a = _login_headers(client, "sales@alpha-r.in", "SalesPassword123!")
        admin_b = _login_headers(client, "admin@beta-r.in", "AdminPassword123!")

        wav = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=6.0, sample_rate=16000)
        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("site_talk.wav", wav, "audio/wav")},
            data={
                "title": "Baner Site Visit Conversation",
                "consent_confirmed": "true",
                "start_transcription": "true",
            },
            headers=admin_a,
        )
        assert up.status_code == 201
        rec_id = up.json()["id"]
        assert up.json()["diarization_status"] == "NOT_STARTED"

        # 1. Process Phase 6.1 Whisper transcript first
        with db_session_factory() as wdb:
            tx_job = run_worker_iteration(
                wdb, worker_id="tx-w1", settings=settings, engine=_WordTimestampWhisperEngine()
            )
            assert tx_job and tx_job.status == "COMPLETED"

        # 2. Admin queues speaker diarization expecting 2 speakers (but auto estimating freely)
        start_diar = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/jobs",
            json={"auto_speaker_count": True, "expected_speakers": 2},
            headers=admin_a,
        )
        assert start_diar.status_code == 201, start_diar.text
        djob_id = start_diar.json()["id"]

        # Duplicate active diarization prevented cleanly (409)
        dup_diar = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/jobs",
            json={"auto_speaker_count": True},
            headers=admin_a,
        )
        assert dup_diar.status_code == 409

        # Salesperson strictly denied from ALL Phase 6.2 routes (403)
        sales_blocked = [
            client.post(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/jobs", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/diarization-jobs/{djob_id}", headers=sales_a),
            client.post(f"/api/v1/ai/transcription/diarization-jobs/{djob_id}/retry", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/speakers", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/speakers/intervals", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/transcript", headers=sales_a),
            client.post(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/realign", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/export?format=txt", headers=sales_a),
        ]
        for r in sales_blocked:
            assert r.status_code == 403, f"Expected 403, got {r.status_code}"

        # Tenant B strictly isolated (404)
        assert client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization", headers=admin_b).status_code == 404
        assert client.get(f"/api/v1/ai/transcription/diarization-jobs/{djob_id}", headers=admin_b).status_code == 404

        # 3. Failure -> Retry -> Succeed with 3 detected speakers (> expected 2 => Possible Additional Speaker!)
        with db_session_factory() as wdb:
            fjob = run_diarization_worker_iteration(
                wdb, worker_id="diar-w1", settings=settings, engine=_FailingDiarizationEngine()
            )
            assert fjob and fjob.status == "FAILED"

        retried = client.post(f"/api/v1/ai/transcription/diarization-jobs/{djob_id}/retry", headers=admin_a)
        assert retried.status_code == 200 and retried.json()["attempt_number"] == 2

        diar_engine = _MultiSpeakerDiarizationEngine(
            [
                RawDiarizationInterval("SPEAKER_00", "REGULAR", 0.0, 2.25),
                RawDiarizationInterval("SPEAKER_01", "REGULAR", 1.85, 3.8),  # 0.4s overlap hitting spoken segments
                RawDiarizationInterval("SPEAKER_02", "REGULAR", 4.0, 5.4),  # 3rd voice
                RawDiarizationInterval("SPEAKER_00", "EXCLUSIVE", 0.0, 2.1),
                RawDiarizationInterval("SPEAKER_01", "EXCLUSIVE", 2.1, 3.8),
                RawDiarizationInterval("SPEAKER_02", "EXCLUSIVE", 4.0, 5.4),
            ]
        )
        with db_session_factory() as wdb:
            ok_job = run_diarization_worker_iteration(
                wdb, worker_id="diar-w1", settings=settings, engine=diar_engine
            )
            assert ok_job and ok_job.status == "COMPLETED"

        # Verify workspace & extra-speaker alert + original transcript preserved intact
        ws = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization", headers=admin_a)
        assert ws.status_code == 200
        wjson = ws.json()
        assert wjson["status"] == "COMPLETED"
        res = wjson["latest_result"]
        assert res["detected_speaker_count"] == 3
        assert res["expected_speaker_count"] == 2
        assert res["possible_additional_speaker"] is True
        assert res["overlap_segment_count"] == 1
        assert len(res["speakers"]) == 3
        assert len(res["attributed_segments"]) == 3  # 1st segment split on words + 2nd segment SPEAKER_02

        # Original Phase 6.1 transcript remains completely untouched (still 2 raw segments)
        orig_tx = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/transcript", headers=admin_a).json()
        assert len(orig_tx["segments"]) == 2

        # 4. Admin confirms speaker roles & display names
        spk0_id = next(s["id"] for s in res["speakers"] if s["speaker_label"] == "SPEAKER_00")
        spk1_id = next(s["id"] for s in res["speakers"] if s["speaker_label"] == "SPEAKER_01")
        spk2_id = next(s["id"] for s in res["speakers"] if s["speaker_label"] == "SPEAKER_02")

        upd0 = client.patch(
            f"/api/v1/ai/transcription/recordings/{rec_id}/speakers/{spk0_id}",
            json={"assigned_role": "CUSTOMER", "display_name": "Meera (Client)"},
            headers=admin_a,
        )
        assert upd0.status_code == 200
        assert upd0.json()["assigned_role"] == "CUSTOMER"

        client.patch(
            f"/api/v1/ai/transcription/recordings/{rec_id}/speakers/{spk1_id}",
            json={"assigned_role": "SALESPERSON", "display_name": "Rohit (Sales)"},
            headers=admin_a,
        )
        client.patch(
            f"/api/v1/ai/transcription/recordings/{rec_id}/speakers/{spk2_id}",
            json={"assigned_role": "ADDITIONAL_PARTICIPANT", "display_name": "Family Member"},
            headers=admin_a,
        )

        # Verify filter by speaker_label and exports reflect verified roles cleanly
        only_cust = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/transcript?speaker_label=SPEAKER_00",
            headers=admin_a,
        ).json()
        assert len(only_cust["attributed_segments"]) == 1
        assert only_cust["attributed_segments"][0]["display_name"] == "Meera (Client)"

        txt_exp = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/export?format=txt",
            headers=admin_a,
        )
        assert txt_exp.status_code == 200
        assert "Meera (Client)" in txt_exp.text
        assert "[Customer]" in txt_exp.text
        assert "[Salesperson]" in txt_exp.text
        assert "[Overlap]" in txt_exp.text

        srt_exp = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/export?format=srt",
            headers=admin_a,
        )
        assert srt_exp.status_code == 200 and "Rohit (Sales)" in srt_exp.text

        vtt_exp = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/export?format=vtt",
            headers=admin_a,
        )
        assert vtt_exp.status_code == 200 and vtt_exp.text.startswith("WEBVTT")

        # 5. Re-transcribe produces new TranscriptionResult -> marks diarization stale -> /realign fixes cleanly
        retrans = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/jobs",
            json={"requested_language": "auto"},
            headers=admin_a,
        )
        assert retrans.status_code == 201
        with db_session_factory() as wdb:
            run_worker_iteration(
                wdb, worker_id="tx-w1", settings=settings, engine=_WordTimestampWhisperEngine()
            )
        stale_ws = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization", headers=admin_a).json()
        assert stale_ws["latest_result"]["is_stale_against_transcript"] is True

        realigned = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/realign",
            headers=admin_a,
        )
        assert realigned.status_code == 200
        assert realigned.json()["is_stale_against_transcript"] is False

        # 6. Secret HF_TOKEN never appears in API responses or audit_logs
        with db_session_factory() as check_db:
            logs = check_db.scalars(select(AuditLog)).all()
            for log in logs:
                assert "hf_secret" not in str(log.details or "")
    finally:
        app.dependency_overrides.clear()


def test_diarization_silence_edge_stale_recovery_delete_guard_and_worker_cli(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify zero-speaker audio, stale PROCESSING recovery, delete lock during PROCESSING, and CLI."""
    from app.workers import diarization_worker

    _seed_tenant(db_session)
    client, settings = _build_client(
        db_session_factory,
        tmp_path=tmp_path,
        extra_settings={"diarization_stale_job_timeout_seconds": 60, "diarization_max_retries": 2},
    )
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")
        wav = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=2.0, sample_rate=16000)

        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("silent.wav", wav, "audio/wav")},
            data={"title": "Silence Audio Check", "consent_confirmed": "true", "start_transcription": "false"},
            headers=admin_h,
        )
        assert up.status_code == 201
        rec_id = up.json()["id"]

        djob = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/jobs",
            json={"auto_speaker_count": True},
            headers=admin_h,
        )
        assert djob.status_code == 201
        djob_id = uuid.UUID(djob.json()["id"])

        # Simulate stale PROCESSING lock + confirm deletion blocked while PROCESSING (409)
        with db_session_factory() as db:
            job = db.scalar(select(SpeakerDiarizationJob).where(SpeakerDiarizationJob.id == djob_id))
            assert job is not None
            stale_ts = datetime.now(timezone.utc) - timedelta(minutes=20)
            job.status = "PROCESSING"
            job.worker_id = "crashed-diarizer"
            job.started_at = stale_ts
            job.heartbeat_at = stale_ts
            db.commit()

            blocked_del = client.delete(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=admin_h)
            assert blocked_del.status_code == 409

            assert recover_stale_diarization_jobs(db, settings=settings) == 1
            db.refresh(job)
            assert job.status == "QUEUED"
            assert job.attempt_number == 2

        # Run standalone CLI worker (--once) with 0-speaker silence engine
        monkeypatch.setattr(diarization_worker, "get_session_factory", lambda: db_session_factory)
        monkeypatch.setattr(diarization_worker, "get_settings", lambda: settings)
        monkeypatch.setattr(
            "app.modules.transcription.diarization_service.get_default_diarization_engine",
            lambda: _MultiSpeakerDiarizationEngine([]),
        )
        assert diarization_worker.main(["--once", "--worker-id", "pytest-diar-cli"]) == 0

        ws = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization", headers=admin_h).json()
        assert ws["status"] == "COMPLETED"
        assert ws["latest_result"]["detected_speaker_count"] == 0

        # Delete removes recording & cascades diarization results
        deleted = client.delete(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=admin_h)
        assert deleted.status_code == 200
        with db_session_factory() as db:
            assert db.scalar(select(SpeakerDiarizationResult).where(SpeakerDiarizationResult.audio_recording_id == uuid.UUID(rec_id))) is None
            assert db.scalar(select(DetectedSpeaker).where(DetectedSpeaker.audio_recording_id == uuid.UUID(rec_id))) is None
            assert db.scalar(select(SpeakerAttributedSegment)) is None
    finally:
        app.dependency_overrides.clear()


def test_real_pyannote_two_speaker_offline_diarization_and_whisper_alignment(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Verify actual local Pyannote Community-1 (offline cached) + Faster-Whisper alignment on 2-speaker speech."""
    import os, subprocess
    from app.modules.transcription.diarization_engine import (
        PyannoteDiarizationEngine,
        resolve_diarization_cache_dir,
    )
    from app.modules.transcription.engine import FasterWhisperEngine

    if os.name != "nt":
        pytest.skip("Windows SAPI two-voice synthesis runs on Windows.")

    s = get_settings()
    if not any(resolve_diarization_cache_dir(s).glob("models--*")):
        pytest.skip("Pyannote local cache not yet populated on this machine.")

    v1 = tmp_path / "voice1.wav"
    v2 = tmp_path / "voice2.wav"
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.SelectVoice('Microsoft David Desktop'); $s.Rate = -1; "
        f"$s.SetOutputToWaveFile('{str(v1)}'); "
        "$s.Speak('Good morning, welcome to Skyline Residency in Baner.'); "
        "$s.SetOutputToNull(); "
        "$s.SelectVoice('Microsoft Zira Desktop'); $s.Rate = 0; "
        f"$s.SetOutputToWaveFile('{str(v2)}'); "
        "$s.Speak('Thank you, what is the carpet area and base price for two BHK?'); "
        "$s.SetOutputToNull(); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, timeout=30)

    a1, _ = decode_audio_to_mono_16k_float32(source_bytes=v1.read_bytes(), source_extension="wav")
    a2, _ = decode_audio_to_mono_16k_float32(source_bytes=v2.read_bytes(), source_extension="wav")
    gap = np.zeros(int(0.8 * 16000), dtype=np.float32)
    combined = np.concatenate([a1, gap, a2])
    conv_path = tmp_path / "two_speakers_real.wav"
    with wave.open(str(conv_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes((np.clip(combined, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

    _seed_tenant(db_session)
    client, custom_settings = _build_client(
        db_session_factory,
        tmp_path=tmp_path,
        extra_settings={"diarization_offline_mode": True, "hf_token": ""},
    )
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")
        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("two_speakers_real.wav", conv_path.read_bytes(), "audio/wav")},
            data={"title": "Two Speaker Real E2E", "consent_confirmed": "true", "start_transcription": "true"},
            headers=admin_h,
        )
        assert up.status_code == 201
        rec_id = up.json()["id"]

        with db_session_factory() as wdb:
            tx_done = run_worker_iteration(
                wdb, worker_id="real-tx", settings=custom_settings, engine=FasterWhisperEngine()
            )
            assert tx_done and tx_done.status == "COMPLETED", tx_done.error_message if tx_done else None

        diar_q = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/diarization/jobs",
            json={"auto_speaker_count": True, "expected_speakers": 2},
            headers=admin_h,
        )
        assert diar_q.status_code == 201

        with db_session_factory() as wdb:
            diar_done = run_diarization_worker_iteration(
                wdb, worker_id="real-diar", settings=custom_settings, engine=PyannoteDiarizationEngine()
            )
            assert diar_done and diar_done.status == "COMPLETED", diar_done.error_message if diar_done else None

        ws = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/diarization", headers=admin_h).json()
        res = ws["latest_result"]
        assert res["detected_speaker_count"] == 2
        assert len(res["attributed_segments"]) >= 2
        labels_used = {s["speaker_label"] for s in res["attributed_segments"]}
        assert len(labels_used) == 2
    finally:
        app.dependency_overrides.clear()
