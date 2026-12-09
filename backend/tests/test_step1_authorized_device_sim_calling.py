"""Step 1 comprehensive integration & security tests for AUTHORIZED_DEVICE_SIM calling."""

from __future__ import annotations

import hashlib
import io
import uuid
import wave
from pathlib import Path
from typing import Any

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.modules.audit.models import AuditLog
from app.modules.calling.models import BusinessCall, CallRecording, CallStatusEvent
from app.modules.transcription.analysis_engine import QwenOllamaAnalysisEngine
from app.modules.transcription.models import (
    AdminNotification,
    AiPipelineRun,
    AudioRecording,
)
from tests.test_phase5_calling import _make_ip_client, _seed_calling_tenant
from tests.test_phase6_3_analysis import (
    _Phase63DiarizationFake,
    _Phase63WhisperFake,
    _StubOllamaClient,
)
from tests.test_phase6_5_pipeline_and_intelligence import _drive_pipeline_workers


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_pcm16_wav_bytes(
    *, duration_seconds: float = 2.0, sample_rate: int = 16000, freq_hz: float = 440.0
) -> bytes:
    n_samples = int(duration_seconds * sample_rate)
    t = np.linspace(0.0, duration_seconds, n_samples, endpoint=False)
    samples = (np.sin(2.0 * np.pi * freq_hz * t) * 10000.0).astype(np.int16)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(samples.tobytes())
    return buf.getvalue()


def _configure_device_sim_provider(
    client: TestClient, admin_headers: dict[str, str], cidr: str = "203.0.113.0/24"
) -> None:
    net_resp = client.post(
        "/api/v1/calling/networks",
        headers=admin_headers,
        json={"label": "Head Office Wi-Fi", "cidr": cidr},
    )
    assert net_resp.status_code == 201, net_resp.text

    cfg_resp = client.put(
        "/api/v1/calling/config",
        headers=admin_headers,
        json={
            "provider_name": "AUTHORIZED_DEVICE_SIM",
            "is_enabled": True,
            "kyc_verified": True,
            "recording_enabled": True,
            "recording_channels": "single",
            "recording_notice_mode": "DEVICE_IN_CALL_DISCLOSURE",
            "recording_notice_text": (
                "This authorized BuildGuard AI business call is being recorded on company phone."
            ),
            "retention_days": 90,
        },
    )
    assert cfg_resp.status_code == 200, cfg_resp.text
    body = cfg_resp.json()
    assert body["provider_name"] == "AUTHORIZED_DEVICE_SIM"
    assert body["is_simulation_mode"] is False
    assert body["device_sim_recording_mode"] is True


def test_step1_device_sim_readiness_gating_lifecycle_upload_and_ai_pipeline(
    db_session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    """Verify full Step 1 lifecycle: config -> readiness/Wi-Fi block -> initiate -> device state -> upload -> Phase 6.5 AI."""
    with db_session_factory() as db:
        tenant = _seed_calling_tenant(
            db,
            company_name="Apex Builders",
            company_slug="apex-builders",
            admin_email="admin@apex.example",
            sales_email="sales@apex.example",
        )
        cust_id = str(tenant["customer"].id)

    with _make_ip_client(
        db_session_factory, peer_ip="203.0.113.25", tmp_path=tmp_path
    ) as client:
        admin_headers = _login(client, "admin@apex.example", "AdminPassword123!")
        sales_headers = _login(client, "sales@apex.example", "SalesPassword123!")

        _configure_device_sim_provider(client, admin_headers, cidr="203.0.113.0/24")

        # Eligibility shows AUTHORIZED_DEVICE_SIM enabled and allows in-app SIM calling
        elig = client.get(
            f"/api/v1/calling/eligibility?customer_id={cust_id}",
            headers=sales_headers,
        )
        assert elig.status_code == 200, elig.text
        elig_json = elig.json()
        assert elig_json["eligible"] is True
        assert elig_json["provider_name"] == "AUTHORIZED_DEVICE_SIM"
        assert elig_json["device_sim_recording_mode"] is True
        assert elig_json["allows_in_app_sim_calling"] is True
        assert elig_json["is_simulation_mode"] is False

        # Outside office Wi-Fi is blocked even when recorder_ready is True
        with _make_ip_client(
            db_session_factory, peer_ip="198.51.100.77", tmp_path=tmp_path
        ) as outside_client:
            out_sales_headers = _login(
                outside_client, "sales@apex.example", "SalesPassword123!"
            )
            outside_resp = outside_client.post(
                "/api/v1/calling/calls",
                headers=out_sales_headers,
                json={
                    "customer_id": cust_id,
                    "recording_notice_acknowledged": True,
                    "recorder_ready": True,
                    "device_recorder_status": "READY",
                },
            )
            assert outside_resp.status_code == 403

        # 1. Fail-closed readiness check: unready Shizuku / rebooted phone must block initiation
        blocked_resp = client.post(
            "/api/v1/calling/calls",
            headers=sales_headers,
            json={
                "customer_id": cust_id,
                "recording_notice_acknowledged": True,
                "recorder_ready": False,
                "device_recorder_status": "SHIZUKU_REBOOT_STOPPED",
            },
        )
        assert blocked_resp.status_code == 400, blocked_resp.text
        assert "SHIZUKU_REBOOT_STOPPED" in blocked_resp.text

        # Notice acknowledgement missing is also blocked
        no_notice_resp = client.post(
            "/api/v1/calling/calls",
            headers=sales_headers,
            json={
                "customer_id": cust_id,
                "recording_notice_acknowledged": False,
                "recorder_ready": True,
                "device_recorder_status": "READY",
            },
        )
        assert no_notice_resp.status_code == 400

        # 2. Valid initiation with recorder ready + notice acknowledged
        init_resp = client.post(
            "/api/v1/calling/calls",
            headers=sales_headers,
            json={
                "customer_id": cust_id,
                "idempotency_key": f"sim-idem-{uuid.uuid4().hex}",
                "recording_notice_acknowledged": True,
                "recorder_ready": True,
                "device_recorder_status": "READY",
            },
        )
        assert init_resp.status_code == 201, init_resp.text
        call_data = init_resp.json()
        call_id = call_data["id"]
        assert call_data["provider_name"] == "AUTHORIZED_DEVICE_SIM"
        assert call_data["is_simulated"] is False
        assert call_data["direction"] == "OUTBOUND_SIM"
        assert call_data["status"] == "INITIATED"
        assert call_data["recording_status"] == "PENDING"

        # 3. Device lifecycle transitions: RINGING -> IN_PROGRESS -> COMPLETED
        for st, extra in [
            ("RINGING", {}),
            ("IN_PROGRESS", {}),
            ("COMPLETED", {"duration_seconds": 6}),
        ]:
            st_resp = client.post(
                f"/api/v1/calling/calls/{call_id}/device-state",
                headers=sales_headers,
                json={"status": st, **extra},
            )
            assert st_resp.status_code == 200, st_resp.text

        synced = client.post(
            f"/api/v1/calling/calls/{call_id}/sync", headers=sales_headers
        )
        assert synced.status_code == 200, synced.text
        assert synced.json()["status"] == "COMPLETED"
        assert synced.json()["duration_seconds"] == 6

        # 4. Upload real valid PCM16 WAV with SHA-256 checksum
        wav_bytes = _make_pcm16_wav_bytes(duration_seconds=2.0)
        sha256 = hashlib.sha256(wav_bytes).hexdigest()

        # Checksum mismatch rejected
        bad_hash = client.post(
            f"/api/v1/calling/calls/{call_id}/device-recording",
            headers=sales_headers,
            data={"consent_confirmed": "true", "sha256_checksum": "0" * 64},
            files={"audio_file": ("call.wav", wav_bytes, "audio/wav")},
        )
        assert bad_hash.status_code == 422

        # Consent not confirmed rejected
        no_consent = client.post(
            f"/api/v1/calling/calls/{call_id}/device-recording",
            headers=sales_headers,
            data={"consent_confirmed": "false", "sha256_checksum": sha256},
            files={"audio_file": ("call.wav", wav_bytes, "audio/wav")},
        )
        assert no_consent.status_code == 400

        # Valid upload -> creates CallRecording + AudioRecording + triggers Phase 6.5 pipeline
        up_resp = client.post(
            f"/api/v1/calling/calls/{call_id}/device-recording",
            headers=sales_headers,
            data={"consent_confirmed": "true", "sha256_checksum": sha256},
            files={"audio_file": ("business_call.wav", wav_bytes, "audio/wav")},
        )
        assert up_resp.status_code == 201, up_resp.text
        up_json = up_resp.json()
        assert up_json["recording_status"] == "STORED"
        assert up_json["deduplicated"] is False
        assert up_json["sha256_checksum"] == sha256
        assert up_json["audio_recording_id"] is not None
        assert up_json["pipeline_run_id"] is not None

        # Idempotent retry with identical SHA-256 succeeds safely without duplicate upload
        dup_up = client.post(
            f"/api/v1/calling/calls/{call_id}/device-recording",
            headers=sales_headers,
            data={"consent_confirmed": "true", "sha256_checksum": sha256},
            files={"audio_file": ("business_call.wav", wav_bytes, "audio/wav")},
        )
        assert dup_up.status_code == 201, dup_up.text
        assert dup_up.json()["deduplicated"] is True

        # Conflicting different audio upload for same call is rejected with 409 Conflict
        other_wav = _make_pcm16_wav_bytes(duration_seconds=2.5, freq_hz=660.0)
        conflict_up = client.post(
            f"/api/v1/calling/calls/{call_id}/device-recording",
            headers=sales_headers,
            data={
                "consent_confirmed": "true",
                "sha256_checksum": hashlib.sha256(other_wav).hexdigest(),
            },
            files={"audio_file": ("other.wav", other_wav, "audio/wav")},
        )
        assert conflict_up.status_code == 409

        # Verify DB records + run Phase 6.5 pipeline workers to completion
        base_settings = get_settings()
        settings = Settings(
            **{
                **base_settings.model_dump(),
                "local_storage_dir": str(tmp_path / "uploads"),
            }
        )
        with db_session_factory() as db:
            audio_rec = db.scalar(
                select(AudioRecording).where(
                    AudioRecording.id == uuid.UUID(up_json["audio_recording_id"])
                )
            )
            assert audio_rec is not None
            assert audio_rec.source_type == "AUTHORIZED_DEVICE_RECORDING"
            assert audio_rec.business_call_id == uuid.UUID(call_id)

            run_row = db.scalar(
                select(AiPipelineRun).where(
                    AiPipelineRun.id == uuid.UUID(up_json["pipeline_run_id"])
                )
            )
            assert run_row is not None
            assert run_row.trigger_source == "INGESTION_WEBHOOK"

        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=_Phase63WhisperFake(
                ["Hello, this is an authorized BuildGuard AI follow-up call."],
                language="en",
            ),
            diarization_engine=_Phase63DiarizationFake(),
            analysis_engine=QwenOllamaAnalysisEngine(
                client=_StubOllamaClient(
                    [
                        {
                            "conversation_overview": "Routine follow-up call.",
                            "discussed_property_requirements": [],
                            "mentioned_monetary_amounts": [],
                            "discussed_properties": [],
                            "important_commitments": [],
                            "limitations": [],
                            "concerns": [],
                        }
                    ]
                )  # type: ignore[arg-type]
            ),
        )

        # Admin can inspect completed pipeline & stream recording; Salesperson strictly forbidden (403)
        admin_pipe = client.get(
            f"/api/v1/ai/transcription/recordings/{up_json['audio_recording_id']}/pipeline",
            headers=admin_headers,
        )
        assert admin_pipe.status_code == 200, admin_pipe.text
        assert admin_pipe.json()["overall_status"] in (
            "COMPLETED",
            "COMPLETED_WITH_WARNINGS",
            "NEEDS_ADMIN_INPUT",
        )

        admin_stream = client.get(
            f"/api/v1/calling/calls/{call_id}/recording/stream",
            headers=admin_headers,
        )
        assert admin_stream.status_code == 200
        assert admin_stream.content == wav_bytes

        # Salesperson blocked from admin audio, AI recordings & pipelines
        assert (
            client.get(
                f"/api/v1/calling/calls/{call_id}/recording/stream",
                headers=sales_headers,
            ).status_code
            == 403
        )
        assert (
            client.get(
                "/api/v1/ai/transcription/recordings", headers=sales_headers
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/ai/transcription/recordings/{up_json['audio_recording_id']}/pipeline",
                headers=sales_headers,
            ).status_code
            == 403
        )


def test_step1_security_isolation_mock_rejection_and_corrupt_audio_rejection(
    db_session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    """Verify cross-user/tenant isolation, MOCK upload rejection, corrupt audio rejection, and offline failed-call cleanup."""
    with db_session_factory() as db:
        t1 = _seed_calling_tenant(
            db,
            company_name="Crest Realty",
            company_slug="crest-realty",
            admin_email="admin@crest.example",
            sales_email="sales@crest.example",
        )
        t2 = _seed_calling_tenant(
            db,
            company_name="Other Realty",
            company_slug="other-realty",
            admin_email="admin@other.example",
            sales_email="sales@other.example",
        )
        t1_cust_id = str(t1["customer"].id)
        t1_other_sales_email = t1["other_sales"].email

    with _make_ip_client(
        db_session_factory, peer_ip="203.0.113.25", tmp_path=tmp_path
    ) as client:
        admin_headers = _login(client, "admin@crest.example", "AdminPassword123!")
        sales_headers = _login(client, "sales@crest.example", "SalesPassword123!")
        same_co_other_headers = _login(
            client, t1_other_sales_email, "SalesPassword123!"
        )
        other_co_sales_headers = _login(
            client, "sales@other.example", "SalesPassword123!"
        )

        # Configure network while keeping default MOCK first
        net_r = client.post(
            "/api/v1/calling/networks",
            headers=admin_headers,
            json={"label": "Office LAN", "cidr": "203.0.113.0/24"},
        )
        assert net_r.status_code == 201, net_r.text

        # MOCK call works untouched and rejects device recording uploads
        mock_call = client.post(
            "/api/v1/calling/calls",
            headers=sales_headers,
            json={"customer_id": t1_cust_id, "recording_notice_acknowledged": True},
        )
        assert mock_call.status_code == 201, mock_call.text
        mock_call_id = mock_call.json()["id"]
        assert mock_call.json()["provider_name"] == "MOCK"

        wav_bytes = _make_pcm16_wav_bytes(duration_seconds=1.5)
        mock_up = client.post(
            f"/api/v1/calling/calls/{mock_call_id}/device-recording",
            headers=sales_headers,
            data={"consent_confirmed": "true"},
            files={"audio_file": ("mock.wav", wav_bytes, "audio/wav")},
        )
        assert mock_up.status_code == 400

        # Complete the mock call before initiating another call for the same customer
        assert (
            client.post(
                f"/api/v1/calling/calls/{mock_call_id}/sync", headers=sales_headers
            ).status_code
            == 200
        )

        # Switch to AUTHORIZED_DEVICE_SIM
        cfg_r = client.put(
            "/api/v1/calling/config",
            headers=admin_headers,
            json={
                "provider_name": "AUTHORIZED_DEVICE_SIM",
                "is_enabled": True,
                "kyc_verified": True,
                "recording_enabled": True,
                "recording_channels": "single",
                "recording_notice_mode": "DEVICE_IN_CALL_DISCLOSURE",
                "recording_notice_text": "Authorized SIM business call recorded.",
                "retention_days": 90,
            },
        )
        assert cfg_r.status_code == 200, cfg_r.text

        sim_call = client.post(
            "/api/v1/calling/calls",
            headers=sales_headers,
            json={
                "customer_id": t1_cust_id,
                "recording_notice_acknowledged": True,
                "recorder_ready": True,
                "device_recorder_status": "READY",
            },
        )
        assert sim_call.status_code == 201, sim_call.text
        sim_call_id = sim_call.json()["id"]

        # Another salesperson in SAME company cannot update state or upload recording (403 Forbidden)
        assert (
            client.post(
                f"/api/v1/calling/calls/{sim_call_id}/device-state",
                headers=same_co_other_headers,
                json={"status": "IN_PROGRESS"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/calling/calls/{sim_call_id}/device-recording",
                headers=same_co_other_headers,
                data={"consent_confirmed": "true"},
                files={"audio_file": ("theft.wav", wav_bytes, "audio/wav")},
            ).status_code
            == 403
        )

        # User in ANOTHER company cannot access or upload (404)
        assert (
            client.post(
                f"/api/v1/calling/calls/{sim_call_id}/device-recording",
                headers=other_co_sales_headers,
                data={"consent_confirmed": "true"},
                files={"audio_file": ("cross.wav", wav_bytes, "audio/wav")},
            ).status_code
            == 404
        )

        # Corrupt non-audio payload is rejected cleanly
        corrupt_up = client.post(
            f"/api/v1/calling/calls/{sim_call_id}/device-recording",
            headers=sales_headers,
            data={"consent_confirmed": "true"},
            files={"audio_file": ("fake.wav", b"not real audio data", "audio/wav")},
        )
        assert corrupt_up.status_code in (400, 415, 422)

        # Reporting FAILED clears PENDING call recording_status cleanly
        failed_resp = client.post(
            f"/api/v1/calling/calls/{sim_call_id}/device-state",
            headers=sales_headers,
            json={
                "status": "FAILED",
                "failure_reason": "User declined cellular call before connecting.",
            },
        )
        assert failed_resp.status_code == 200
        assert failed_resp.json()["status"] == "FAILED"
        assert failed_resp.json()["recording_status"] == "NONE"

        # Admin deletion of uploaded call recording cascades cleanly to linked AudioRecording
        sim_call_2 = client.post(
            "/api/v1/calling/calls",
            headers=sales_headers,
            json={
                "customer_id": t1_cust_id,
                "recording_notice_acknowledged": True,
                "recorder_ready": True,
                "device_recorder_status": "READY",
            },
        )
        assert sim_call_2.status_code == 201
        c2_id = sim_call_2.json()["id"]

        up2 = client.post(
            f"/api/v1/calling/calls/{c2_id}/device-recording",
            headers=sales_headers,
            data={"consent_confirmed": "true"},
            files={"audio_file": ("c2.wav", wav_bytes, "audio/wav")},
        )
        assert up2.status_code == 201
        audio_id_2 = uuid.UUID(up2.json()["audio_recording_id"])

        del_resp = client.request(
            "DELETE",
            f"/api/v1/calling/calls/{c2_id}/recording",
            headers=admin_headers,
            json={"reason": "Customer requested removal under privacy policy"},
        )
        assert del_resp.status_code == 200
        assert del_resp.json()["status"] == "DELETED"

        with db_session_factory() as db:
            ar = db.scalar(
                select(AudioRecording).where(AudioRecording.id == audio_id_2)
            )
            assert ar is not None
            assert ar.status == "DELETED"
            assert ar.object_key is None
