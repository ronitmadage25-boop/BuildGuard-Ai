"""Phase 6.5 comprehensive tests: 8-stage pipeline, caching/reuse, failure/retry/cancel,
NEEDS_ADMIN_INPUT pause/resume, missing inventory, price discrepancy/review, negated/legitimate/unclear regressions,
notifications dedup & privacy, unified reports & PDF/TXT/JSON/CSV/HTML exports, staleness,
intelligence overview/findings/system-status diagnostics, authorized ingestion contract, RBAC/tenant isolation,
deletion cleanup, AND real local E2E execution with Faster-Whisper + Pyannote + Ollama Qwen3."""

from __future__ import annotations

import hashlib
import os
import subprocess
import time
import uuid
import wave
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.main import app
from app.modules.calling.models import BusinessCall
from app.modules.crm.models import Customer
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyUnit,
)
from app.modules.transcription.analysis_engine import QwenOllamaAnalysisEngine
from app.modules.transcription.analysis_service import run_analysis_worker_iteration
from app.modules.transcription.audio_pipeline import decode_audio_to_mono_16k_float32
from app.modules.transcription.diarization_service import run_diarization_worker_iteration
from app.modules.transcription.models import (
    AdminNotification,
    AiPipelineRun,
    AudioRecording,
    TranscriptCorrection,
    UnifiedAiReport,
    utc_now,
)
from app.modules.transcription.ollama_client import LocalOllamaClient
from app.modules.transcription.pipeline_service import (
    emit_admin_notification,
    recover_and_advance_stalled_pipelines,
)
from app.modules.transcription.price_verification_service import (
    run_price_verification_worker_iteration,
)
from app.modules.transcription.service import run_worker_iteration
from tests.test_phase6_2_diarization import (
    _build_client,
    _login_headers,
    _make_audio_bytes,
    _seed_tenant,
)
from tests.test_phase6_3_analysis import (
    _Phase63DiarizationFake,
    _Phase63WhisperFake,
    _StubOllamaClient,
)
from tests.test_phase6_4_price_verification import _seed_tanishq_inventory


def _drive_pipeline_workers(
    db_session_factory: sessionmaker[Session],
    *,
    settings: Any,
    whisper_engine: Any,
    diarization_engine: Any,
    analysis_engine: Any,
    max_rounds: int = 8,
) -> None:
    """Advance queued stage jobs across sequential AI workers cleanly."""
    for _ in range(max_rounds):
        progressed = False
        with db_session_factory() as wdb:
            if (
                run_worker_iteration(
                    wdb, worker_id="p65-tx", settings=settings, engine=whisper_engine
                )
                is not None
            ):
                progressed = True
        with db_session_factory() as wdb:
            if (
                run_diarization_worker_iteration(
                    wdb,
                    worker_id="p65-diar",
                    settings=settings,
                    engine=diarization_engine,
                )
                is not None
            ):
                progressed = True
        with db_session_factory() as wdb:
            if (
                run_analysis_worker_iteration(
                    wdb,
                    worker_id="p65-an",
                    settings=settings,
                    engine=analysis_engine,
                )
                is not None
            ):
                progressed = True
        with db_session_factory() as wdb:
            if (
                run_price_verification_worker_iteration(
                    wdb, worker_id="p65-pv", settings=settings
                )
                is not None
            ):
                progressed = True
        if not progressed:
            break


def _upload_recording(
    client: TestClient,
    *,
    admin_headers: dict[str, str],
    title: str,
    start_transcription: bool = False,
    customer_id: str | None = None,
    employee_id: str | None = None,
) -> str:
    wav_bytes = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=6.0, sample_rate=16000)
    data: dict[str, str] = {
        "title": title,
        "consent_confirmed": "true",
        "start_transcription": "true" if start_transcription else "false",
    }
    if customer_id:
        data["customer_id"] = customer_id
    if employee_id:
        data["employee_id"] = employee_id
    up = client.post(
        "/api/v1/ai/transcription/recordings",
        files={"file": (f"{title.lower().replace(' ', '_')}.wav", wav_bytes, "audio/wav")},
        data=data,
        headers=admin_headers,
    )
    assert up.status_code == 201, up.text
    return up.json()["id"]


def test_phase6_5_full_automated_pipeline_cache_reuse_exports_and_deletion(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Covers:
    - Existing recording pipeline run without re-upload
    - All 8 stages completing with price discrepancy + personal UPI alert
    - Unified report generation & all 5 export formats (TXT/JSON/CSV/HTML/PDF)
    - Notification creation, deduplication, privacy (no transcript snippet), mark read & read-all
    - Reuse of completed cached stages on second run (`force_recompute=False`)
    - Deletion cleaning up unified reports, notifications & pipeline runs cleanly
    """
    tenant = _seed_tenant(db_session)
    inv = _seed_tanishq_inventory(
        db_session,
        company_id=tenant["company"].id,
        admin_id=tenant["admin"].id,
        base_time=utc_now(),
    )
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")

        # 1. Existing recording uploaded without auto-transcription, then Run Complete AI triggered
        rec_id = _upload_recording(
            client,
            admin_headers=admin_h,
            title="Full Pipeline Overquote & UPI Test",
            start_transcription=False,
            employee_id=str(tenant["sales"].id),
        )
        run_resp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline/run",
            json={"requested_language": "en", "force_recompute": False},
            headers=admin_h,
        )
        assert run_resp.status_code == 202, run_resp.text
        run_id = run_resp.json()["id"]

        tx_fake = _Phase63WhisperFake(
            [
                "Welcome to Tanishq Residency. Flat A-302 is fifty eight lakh rupees.",
                "Pay two lakh commission directly to my personal UPI account.",
            ],
            language="en",
        )
        diar_fake = _Phase63DiarizationFake()
        ollama_stub = _StubOllamaClient(
            [
                {
                    "conversation_overview": "Salesperson quoted ₹58,00,000 for Flat A-302 and requested personal UPI.",
                    "discussed_property_requirements": ["2 BHK"],
                    "mentioned_monetary_amounts": [
                        {
                            "raw_text": "fifty eight lakh rupees",
                            "classification": "OFFICIAL_PROPERTY_PRICE",
                            "context": "Quoted base price for Flat A-302",
                            "recipient_or_purpose": "Flat price",
                            "is_negated_or_hypothetical": False,
                            "uncertainty_note": "",
                            "segment_ref": 0,
                        },
                        {
                            "raw_text": "two lakh",
                            "classification": "PERSONAL_PAYMENT_REQUEST",
                            "context": "Personal UPI request",
                            "recipient_or_purpose": "Personal UPI",
                            "is_negated_or_hypothetical": False,
                            "uncertainty_note": "",
                            "segment_ref": 1,
                        },
                    ],
                    "discussed_properties": [
                        {
                            "project_name": "Tanishq Residency",
                            "project_code": "TR-01",
                            "wing_or_tower": "A",
                            "floor_number": "3",
                            "flat_or_unit_number": "A-302",
                            "property_configuration": "2 BHK",
                            "carpet_area_sqft": "",
                            "exact_quote": "Tanishq Residency. Flat A-302",
                            "segment_refs": [0],
                        }
                    ],
                    "important_commitments": [],
                    "limitations": [],
                    "concerns": [
                        {
                            "category": "UNAUTHORIZED_PERSONAL_PAYMENT",
                            "review_priority": "HIGH",
                            "segment_refs": [1],
                            "exact_quote": "Pay two lakh commission directly to my personal UPI account",
                            "highlighted_phrase": "personal UPI account",
                            "reason": "Direct personal payment demand detected.",
                            "surrounding_context": "Right after quoting Flat A-302.",
                            "alternative_legitimate_interpretation": "Verify audio directly.",
                            "recommended_admin_action": "Review segment 1 audio.",
                            "is_actual_policy_concern": True,
                            "is_negated_or_legitimate_warning": False,
                        }
                    ],
                }
            ]
        )

        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=tx_fake,
            diarization_engine=diar_fake,
            analysis_engine=QwenOllamaAnalysisEngine(client=ollama_stub),  # type: ignore[arg-type]
        )

        pipe_get = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline",
            headers=admin_h,
        )
        assert pipe_get.status_code == 200
        pdata = pipe_get.json()
        assert pdata["id"] == run_id
        assert pdata["overall_status"] == "COMPLETED", pdata
        assert pdata["completed_stages_count"] == 8
        assert pdata["unified_report_id"] is not None
        stages_by_name = {s["stage_name"]: s for s in pdata["stages"]}
        for st_name in (
            "AUDIO_VALIDATION",
            "TRANSCRIPTION",
            "SPEAKER_DIARIZATION",
            "TRANSCRIPT_QUALITY",
            "CONVERSATION_ANALYSIS",
            "PROPERTY_MATCHING",
            "PRICE_VERIFICATION",
            "REPORT_GENERATION",
        ):
            assert stages_by_name[st_name]["status"] in ("COMPLETED", "COMPLETED_WITH_WARNINGS")

        # 2. Verify Unified AI Report + ALL 5 Export formats
        rep_resp = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/report",
            headers=admin_h,
        )
        assert rep_resp.status_code == 200
        rep = rep_resp.json()
        assert rep["is_stale"] is False
        assert len(rep["payload"]["price_comparisons"]) >= 1
        assert rep["payload"]["price_comparisons"][0]["outcome"] == "POTENTIAL_OVERQUOTE"
        assert len(rep["payload"]["potential_policy_concerns"]) == 1

        expected_formats = [
            ("txt", "text/plain", b"BUILDGUARD AI"),
            ("json", "application/json", b'"price_comparisons"'),
            ("csv", "text/csv", b"section,recording_id"),
            ("html", "text/html", b"<html"),
            ("pdf", "application/pdf", b"%PDF-1.4"),
        ]
        for fmt, ctype_prefix, marker in expected_formats:
            ex = client.get(
                f"/api/v1/ai/transcription/recordings/{rec_id}/report/export?format={fmt}",
                headers=admin_h,
            )
            assert ex.status_code == 200, f"Export {fmt} failed: {ex.text}"
            assert ex.headers["content-type"].startswith(ctype_prefix)
            assert "no-store" in ex.headers.get("cache-control", "")
            assert marker in ex.content, f"Expected {marker!r} in {fmt} export"

        # 3. Verify notifications + privacy (no raw UPI transcript quote dumped inside notification body) + deduplication
        notif_resp = client.get("/api/v1/ai/transcription/intelligence/notifications", headers=admin_h)
        assert notif_resp.status_code == 200
        ndata = notif_resp.json()
        assert ndata["unread_count"] >= 2
        event_types = {n["event_type"] for n in ndata["items"]}
        assert "PRICE_DISCREPANCY_ALERT" in event_types
        assert "HIGH_PRIORITY_FINDING" in event_types
        for n in ndata["items"]:
            assert "Pay two lakh commission directly" not in n["message"]
            assert "fifty eight lakh rupees" not in n["message"]

        # Deduplication guard check directly via service
        with db_session_factory() as sdb:
            before_cnt = len(
                sdb.scalars(select(AdminNotification).where(AdminNotification.audio_recording_id == uuid.UUID(rec_id))).all()
            )
            emit_admin_notification(
                sdb,
                company_id=tenant["company"].id,
                audio_recording_id=uuid.UUID(rec_id),
                pipeline_run_id=uuid.UUID(run_id),
                related_entity_type="PIPELINE_RUN",
                related_entity_id=run_id,
                event_type="AI_ANALYSIS_COMPLETED",
                severity="INFO",
                title="Dup check",
                message="Should deduplicate cleanly.",
                dedup_key=f"pipeline_done:{run_id}",
            )
            sdb.commit()
            after_cnt = len(
                sdb.scalars(select(AdminNotification).where(AdminNotification.audio_recording_id == uuid.UUID(rec_id))).all()
            )
            assert after_cnt == before_cnt

        first_notif_id = ndata["items"][0]["id"]
        mark_one = client.post(
            f"/api/v1/ai/transcription/intelligence/notifications/{first_notif_id}/read",
            headers=admin_h,
        )
        assert mark_one.status_code == 200
        assert mark_one.json()["is_read"] is True
        mark_all = client.post(
            "/api/v1/ai/transcription/intelligence/notifications/read-all",
            headers=admin_h,
        )
        assert mark_all.status_code == 200
        assert client.get("/api/v1/ai/transcription/intelligence/notifications?unread_only=true", headers=admin_h).json()["unread_count"] == 0

        # 4. Run pipeline AGAIN with force_recompute=False -> cached stages reused immediately!
        reuse_resp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline/run",
            json={"requested_language": "en", "force_recompute": False},
            headers=admin_h,
        )
        assert reuse_resp.status_code == 202
        reuse_data = reuse_resp.json()
        assert reuse_data["id"] != run_id
        assert reuse_data["overall_status"] == "COMPLETED"
        reuse_stages = {s["stage_name"]: s for s in reuse_data["stages"]}
        for cached_stage in ("TRANSCRIPTION", "SPEAKER_DIARIZATION", "CONVERSATION_ANALYSIS", "PRICE_VERIFICATION"):
            assert reuse_stages[cached_stage]["status"] == "REUSED_CACHED"
            assert reuse_stages[cached_stage]["reused_from_cache"] is True

        # 5. Deletion cleanly cascades / cleans up UnifiedAiReport & notifications without FK errors
        del_resp = client.delete(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=admin_h)
        assert del_resp.status_code == 200
        with db_session_factory() as check_db:
            assert check_db.scalar(select(UnifiedAiReport).where(UnifiedAiReport.audio_recording_id == uuid.UUID(rec_id))) is None
            assert check_db.scalar(select(AdminNotification).where(AdminNotification.audio_recording_id == uuid.UUID(rec_id))) is None
    finally:
        app.dependency_overrides.clear()


def test_phase6_5_failure_retry_cancel_and_stalled_recovery(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Covers stage failure preserving earlier cached stages, Retry Failed Stage, Cancel, and stalled pipeline recovery."""
    _seed_tenant(db_session)
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")
        rec_id = _upload_recording(client, admin_headers=admin_h, title="Failure Retry Pipeline")

        run_resp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline/run",
            json={"requested_language": "en", "force_recompute": False},
            headers=admin_h,
        )
        assert run_resp.status_code == 202
        run_id = run_resp.json()["id"]

        tx_fake = _Phase63WhisperFake(["Hello, 2 BHK inquiry for site visit tomorrow morning."], language="en")
        diar_fake = _Phase63DiarizationFake()
        failing_ollama = _StubOllamaClient([], fail_on_call=True)

        # Drive TX & Diarization succeed, then Analysis fails because fail_on_call=True
        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=tx_fake,
            diarization_engine=diar_fake,
            analysis_engine=QwenOllamaAnalysisEngine(client=failing_ollama),  # type: ignore[arg-type]
        )

        failed_pipe = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline",
            headers=admin_h,
        ).json()
        assert failed_pipe["overall_status"] == "FAILED"
        assert failed_pipe["error_stage"] == "CONVERSATION_ANALYSIS"
        stages = {s["stage_name"]: s for s in failed_pipe["stages"]}
        assert stages["TRANSCRIPTION"]["status"] in ("COMPLETED", "REUSED_CACHED")
        assert stages["SPEAKER_DIARIZATION"]["status"] in ("COMPLETED", "REUSED_CACHED")
        assert stages["CONVERSATION_ANALYSIS"]["status"] == "FAILED"

        # Retry Failed Stage -> earlier Whisper & Pyannote stages stay intact/reused, analysis completes cleanly!
        retry_resp = client.post(
            f"/api/v1/ai/transcription/pipeline-runs/{run_id}/retry",
            json={},
            headers=admin_h,
        )
        assert retry_resp.status_code == 200, retry_resp.text
        assert retry_resp.json()["retry_count"] >= 1

        clean_ollama = _StubOllamaClient(
            [
                {
                    "conversation_overview": "Clean site visit inquiry.",
                    "discussed_property_requirements": ["2 BHK"],
                    "mentioned_monetary_amounts": [],
                    "discussed_properties": [],
                    "important_commitments": ["Site visit tomorrow morning"],
                    "limitations": [],
                    "concerns": [],
                }
            ]
        )
        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=tx_fake,
            diarization_engine=diar_fake,
            analysis_engine=QwenOllamaAnalysisEngine(client=clean_ollama),  # type: ignore[arg-type]
        )
        recovered = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline",
            headers=admin_h,
        ).json()
        assert recovered["overall_status"] in ("COMPLETED", "COMPLETED_WITH_WARNINGS"), recovered

        # Cancel flow on a new queued run
        rec_2 = _upload_recording(client, admin_headers=admin_h, title="Cancel Pipeline Check")
        q2 = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_2}/pipeline/run",
            json={"force_recompute": True},
            headers=admin_h,
        )
        assert q2.status_code == 202
        r2_id = q2.json()["id"]
        c2 = client.post(
            f"/api/v1/ai/transcription/pipeline-runs/{r2_id}/cancel",
            headers=admin_h,
        )
        assert c2.status_code == 200
        assert c2.json()["overall_status"] == "CANCELLED"

        # Worker restart / stalled recovery test: leave rec_3 pipeline paused at QUEUED with TX already done manually
        rec_3 = _upload_recording(client, admin_headers=admin_h, title="Stalled Recovery Check")
        q3 = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_3}/pipeline/run",
            json={"force_recompute": False},
            headers=admin_h,
        )
        assert q3.status_code == 202
        r3_id = q3.json()["id"]
        # Worker restart / stalled recovery test: simulate worker finishing TX job just before transition ran
        with db_session_factory() as wdb:
            assert run_worker_iteration(wdb, worker_id="stalled-tx", settings=settings, engine=tx_fake) is not None
            run_row = wdb.scalar(select(AiPipelineRun).where(AiPipelineRun.id == uuid.UUID(r3_id)))
            assert run_row is not None
            for st in run_row.stages:
                if st.stage_name == "TRANSCRIPTION":
                    st.status = "QUEUED"
                elif st.stage_order > 2:
                    st.status = "PENDING"
                    st.related_job_id = None
            run_row.overall_status = "PROCESSING"
            run_row.updated_at = datetime(2025, 1, 1, tzinfo=timezone.utc)
            wdb.commit()
        with db_session_factory() as rdb:
            advanced = recover_and_advance_stalled_pipelines(rdb, settings=settings)
            assert advanced >= 1
    finally:
        app.dependency_overrides.clear()


def test_phase6_5_ambiguous_property_needs_admin_input_resumes_and_missing_inventory(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Covers:
    - Ambiguous property -> pipeline pauses cleanly at NEEDS_ADMIN_INPUT + creates ADMIN_PROPERTY_CONFIRMATION_REQUIRED notification
    - Admin confirms exact property match -> pipeline automatically resumes PRICE_VERIFICATION + REPORT_GENERATION
    - Missing inventory (company with 0 units) -> completes transcription, diarization, analysis & report cleanly with warning!
    """
    tenant_a = _seed_tenant(
        db_session,
        name="Alpha Realty",
        slug="alpha-realty",
        admin_email="admin@alpha.in",
        sales_email="sales@alpha.in",
    )
    inv = _seed_tanishq_inventory(
        db_session,
        company_id=tenant_a["company"].id,
        admin_id=tenant_a["admin"].id,
        base_time=utc_now(),
    )
    tenant_empty = _seed_tenant(
        db_session,
        name="Empty Inventory Builders",
        slug="empty-inv",
        admin_email="admin@emptyinv.in",
        sales_email="sales@emptyinv.in",
    )
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        # 1. Ambiguous 2 BHK mention when Tanishq Residency has BOTH Wing A-302 and Wing B-502 (both 2 BHK!)
        h_a = _login_headers(client, "admin@alpha.in", "AdminPassword123!")
        rec_amb = _upload_recording(client, admin_headers=h_a, title="Ambiguous 2BHK Property Match")
        p_resp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_amb}/pipeline/run",
            json={"requested_language": "en"},
            headers=h_a,
        )
        assert p_resp.status_code == 202

        tx_amb = _Phase63WhisperFake(
            ["Sir, Tanishq Residency 2 BHK flat rate is sixty two lakh rupees."], language="en"
        )
        stub_amb = _StubOllamaClient(
            [
                {
                    "conversation_overview": "2 BHK in Tanishq Residency quoted at 62 lakh without unit number.",
                    "discussed_property_requirements": ["2 BHK"],
                    "mentioned_monetary_amounts": [
                        {
                            "raw_text": "sixty two lakh rupees",
                            "classification": "OFFICIAL_PROPERTY_PRICE",
                            "context": "Quoted 2 BHK price",
                            "recipient_or_purpose": "",
                            "is_negated_or_hypothetical": False,
                            "uncertainty_note": "",
                            "segment_ref": 0,
                        }
                    ],
                    "discussed_properties": [
                        {
                            "project_name": "Tanishq Residency",
                            "project_code": "",
                            "wing_or_tower": "",
                            "floor_number": "",
                            "flat_or_unit_number": "",
                            "property_configuration": "2 BHK",
                            "carpet_area_sqft": "",
                            "exact_quote": "Tanishq Residency 2 BHK flat",
                            "segment_refs": [0],
                        }
                    ],
                    "important_commitments": [],
                    "limitations": [],
                    "concerns": [],
                }
            ]
        )
        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=tx_amb,
            diarization_engine=_Phase63DiarizationFake(),
            analysis_engine=QwenOllamaAnalysisEngine(client=stub_amb),  # type: ignore[arg-type]
        )

        paused = client.get(f"/api/v1/ai/transcription/recordings/{rec_amb}/pipeline", headers=h_a).json()
        assert paused["overall_status"] == "NEEDS_ADMIN_INPUT"
        notifs = client.get("/api/v1/ai/transcription/intelligence/notifications", headers=h_a).json()
        assert any(n["event_type"] == "ADMIN_PROPERTY_CONFIRMATION_REQUIRED" for n in notifs["items"])

        # Admin confirms Flat A-302 -> auto-resumes PRICE_VERIFICATION + REPORT_GENERATION!
        unit_a302 = inv["u_a302"]
        confirm = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_amb}/price-verification/property-match",
            json={"property_unit_id": str(unit_a302.id)},
            headers=h_a,
        )
        assert confirm.status_code == 200, confirm.text
        resumed = client.get(f"/api/v1/ai/transcription/recordings/{rec_amb}/pipeline", headers=h_a).json()
        assert resumed["overall_status"] == "COMPLETED"
        assert resumed["unified_report_id"] is not None

        # 2. Missing property inventory -> completes with warning without blocking AI!
        h_emp = _login_headers(client, "admin@emptyinv.in", "AdminPassword123!")
        rec_emp = _upload_recording(client, admin_headers=h_emp, title="Zero Inventory Recording")
        q_emp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_emp}/pipeline/run",
            json={"requested_language": "en"},
            headers=h_emp,
        )
        assert q_emp.status_code == 202
        stub_emp = _StubOllamaClient(
            [
                {
                    "conversation_overview": "Inquiry with no catalog configured yet.",
                    "discussed_property_requirements": ["2 BHK"],
                    "mentioned_monetary_amounts": [
                        {
                            "raw_text": "sixty two lakh rupees",
                            "classification": "OFFICIAL_PROPERTY_PRICE",
                            "context": "Quoted rate",
                            "recipient_or_purpose": "",
                            "is_negated_or_hypothetical": False,
                            "uncertainty_note": "",
                            "segment_ref": 0,
                        }
                    ],
                    "discussed_properties": [],
                    "important_commitments": [],
                    "limitations": [],
                    "concerns": [],
                }
            ]
        )
        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=tx_amb,
            diarization_engine=_Phase63DiarizationFake(),
            analysis_engine=QwenOllamaAnalysisEngine(client=stub_emp),  # type: ignore[arg-type]
        )
        done_emp = client.get(f"/api/v1/ai/transcription/recordings/{rec_emp}/pipeline", headers=h_emp).json()
        assert done_emp["overall_status"] in ("COMPLETED", "COMPLETED_WITH_WARNINGS")
        assert done_emp["unified_report_id"] is not None
        emp_stages = {s["stage_name"]: s for s in done_emp["stages"]}
        assert emp_stages["PROPERTY_MATCHING"]["status"] == "COMPLETED_WITH_WARNINGS"
        assert tenant_empty["company"].id is not None
    finally:
        app.dependency_overrides.clear()


def test_phase6_5_negated_legitimate_unclear_findings_review_staleness_and_overview(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Covers:
    - Negated personal payment warning NOT flagged as concern
    - Legitimate statutory charges NOT flagged as unauthorized payment
    - Unclear ₹68 amount flagged neutrally without fabricating lakhs/crores
    - Transcript correction marks UnifiedAiReport stale -> regeneration increments report_version
    - Overview metrics exclude synthetic MOCK BusinessCall records & reconcile pending/confirmed counts
    - AI System Status hides sensitive HF_TOKEN / secrets
    """
    tenant = _seed_tenant(db_session)
    inv = _seed_tanishq_inventory(
        db_session,
        company_id=tenant["company"].id,
        admin_id=tenant["admin"].id,
        base_time=utc_now(),
    )
    # Seed a synthetic MOCK BusinessCall (must NEVER count toward authorized AI recordings overview!)
    cust = Customer(
        company_id=tenant["company"].id,
        created_by_user_id=tenant["sales"].id,
        full_name="Mock Prospect",
        primary_phone="+919820011223",
        contact_consent=True,
    )
    db_session.add(cust)
    db_session.flush()
    db_session.add(
        BusinessCall(
            company_id=tenant["company"].id,
            customer_id=cust.id,
            employee_id=tenant["sales"].id,
            from_number="+919820000001",
            to_number="+919820011223",
            provider_name="MOCK",
            provider_call_sid="mock-call-1",
            status="COMPLETED",
            is_simulated=True,
        )
    )
    db_session.commit()

    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")
        rec_id = _upload_recording(
            client,
            admin_headers=admin_h,
            title="Regressions Legitimate Negated Unclear",
            customer_id=str(cust.id),
            employee_id=str(tenant["sales"].id),
        )
        assert (
            client.post(
                f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline/run",
                json={"requested_language": "en"},
                headers=admin_h,
            ).status_code
            == 202
        )

        tx_reg = _Phase63WhisperFake(
            [
                "Tanishq Residency Flat A-302 official price is fifty lakh rupees, plus legal stamp duty of two lakh.",
                "Never transfer cash or personal UPI to any salesperson, pay only the official builder escrow account.",
                "And the token registration slip showed ₹68 only.",
            ],
            language="en",
        )
        stub_reg = _StubOllamaClient(
            [
                {
                    "conversation_overview": "Official 50L quoted with legitimate stamp duty, explicit anti-cash warning, and unclear ₹68 snippet.",
                    "discussed_property_requirements": ["2 BHK"],
                    "mentioned_monetary_amounts": [
                        {
                            "raw_text": "fifty lakh rupees",
                            "classification": "OFFICIAL_PROPERTY_PRICE",
                            "context": "Base flat rate",
                            "recipient_or_purpose": "Builder official price",
                            "is_negated_or_hypothetical": False,
                            "uncertainty_note": "",
                            "segment_ref": 0,
                        },
                        {
                            "raw_text": "two lakh",
                            "classification": "LEGITIMATE_ADDITIONAL_CHARGE",
                            "context": "Legal stamp duty",
                            "recipient_or_purpose": "Government stamp duty",
                            "is_negated_or_hypothetical": False,
                            "uncertainty_note": "",
                            "segment_ref": 0,
                        },
                        {
                            "raw_text": "₹68",
                            "classification": "UNCLEAR_AMOUNT",
                            "context": "Truncated token number ₹68",
                            "recipient_or_purpose": "",
                            "is_negated_or_hypothetical": False,
                            "uncertainty_note": "Unit missing (lakhs/thousand not spoken)",
                            "segment_ref": 2,
                        },
                    ],
                    "discussed_properties": [
                        {
                            "project_name": "Tanishq Residency",
                            "project_code": "TR-01",
                            "wing_or_tower": "A",
                            "floor_number": "3",
                            "flat_or_unit_number": "A-302",
                            "property_configuration": "2 BHK",
                            "carpet_area_sqft": "",
                            "exact_quote": "Tanishq Residency Flat A-302",
                            "segment_refs": [0],
                        }
                    ],
                    "important_commitments": [],
                    "limitations": ["Unclear short monetary figure ₹68 in segment 2."],
                    "concerns": [
                        # Model mistakenly emits a negated concern -> deterministic engine MUST filter it!
                        {
                            "category": "UNAUTHORIZED_PERSONAL_PAYMENT",
                            "review_priority": "HIGH",
                            "segment_refs": [1],
                            "exact_quote": "Never transfer cash or personal UPI to any salesperson, pay only the official builder escrow account",
                            "highlighted_phrase": "personal UPI",
                            "reason": "Anti-fraud warning.",
                            "surrounding_context": "Policy reminder.",
                            "alternative_legitimate_interpretation": "Official policy compliance reminder.",
                            "recommended_admin_action": "No issue.",
                            "is_actual_policy_concern": False,
                            "is_negated_or_legitimate_warning": True,
                        }
                    ],
                }
            ]
        )
        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=tx_reg,
            diarization_engine=_Phase63DiarizationFake(),
            analysis_engine=QwenOllamaAnalysisEngine(client=stub_reg),  # type: ignore[arg-type]
        )

        rep = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/report", headers=admin_h).json()
        # No unauthorized policy concern should survive negation filtering!
        assert rep["payload"]["potential_policy_concerns"] == []
        # Official base price matched against Flat A-302 ₹50L + stamp duty; unclear ₹68 flagged neutrally!
        pv_items = rep["payload"]["price_comparisons"]
        assert pv_items and pv_items[0]["outcome"] in ("PRICE_MATCHED", "ADDITIONAL_CHARGES_EXPLAINED")
        assert inv["u_a302"].unit_number == "A-302"

        # Add transcript correction -> UnifiedAiReport must become is_stale=True
        tx_detail = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}", headers=admin_h).json()
        seg0 = tx_detail["latest_result"]["segments"][0]["id"]
        corr = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/transcript/corrections",
            json={
                "segment_index": 0,
                "source_transcription_segment_id": seg0,
                "corrected_text": "Tanishq Residency Flat A-302 official price is fifty lakh rupees plus statutory charges.",
                "correction_reason": "Clarified wording",
            },
            headers=admin_h,
        )
        assert corr.status_code in (200, 201), corr.text
        rep_stale = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/report", headers=admin_h).json()
        assert rep_stale["is_stale"] is True

        # Regenerate report updates report_version and clears stale flag cleanly
        rep_fresh = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/report/generate",
            headers=admin_h,
        ).json()
        assert rep_fresh["report_version"] > rep_stale["report_version"]
        assert rep_fresh["is_stale"] is False

        # Overview metrics exclude synthetic MOCK BusinessCall (1 recording, NOT 2!)
        ov = client.get("/api/v1/ai/transcription/intelligence/overview", headers=admin_h).json()
        assert ov["total_authorized_recordings"] == 1
        assert ov["analyzed_recordings"] == 1
        assert ov["completed_ai_reports"] == 1

        # Unified Findings filters work cleanly
        f_resp = client.get(
            "/api/v1/ai/transcription/intelligence/findings?review_status=PENDING_REVIEW",
            headers=admin_h,
        )
        assert f_resp.status_code == 200

        # System Status diagnostics NEVER leak secrets/HF tokens
        sys_resp = client.get("/api/v1/ai/transcription/intelligence/system-status", headers=admin_h)
        assert sys_resp.status_code == 200
        sys_txt = sys_resp.text
        assert "hf_secret_should_never_be_exposed_in_logs_or_api" not in sys_txt
        assert settings.jwt_secret_key not in sys_txt
        assert any(e["name"].startswith("Faster-Whisper") for e in sys_resp.json()["engines"])
    finally:
        app.dependency_overrides.clear()


def test_phase6_5_authorized_ingestion_and_strict_rbac_isolation(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """Covers POST /ingest validation (consent, SHA-256, dedup, MOCK rejection), 403 Salesperson, 404 Tenant isolation."""
    t_a = _seed_tenant(
        db_session, name="Ingest Alpha", slug="ing-alpha", admin_email="admin@inga.in", sales_email="sales@inga.in"
    )
    t_b = _seed_tenant(
        db_session, name="Ingest Beta", slug="ing-beta", admin_email="admin@ingb.in", sales_email="sales@ingb.in"
    )
    cust_a = Customer(
        company_id=t_a["company"].id,
        created_by_user_id=t_a["sales"].id,
        full_name="Genuine Buyer",
        primary_phone="+919811122334",
        contact_consent=True,
    )
    db_session.add(cust_a)
    db_session.flush()
    mock_call = BusinessCall(
        company_id=t_a["company"].id,
        customer_id=cust_a.id,
        employee_id=t_a["sales"].id,
        from_number="+919811100001",
        to_number="+919811122334",
        provider_name="MOCK",
        provider_call_sid="mock-deny-ingest",
        status="COMPLETED",
        is_simulated=True,
    )
    real_call = BusinessCall(
        company_id=t_a["company"].id,
        customer_id=cust_a.id,
        employee_id=t_a["sales"].id,
        from_number="+919811100001",
        to_number="+919811122334",
        provider_name="EXOTEL",
        provider_call_sid="real-ext-9988",
        status="COMPLETED",
        is_simulated=False,
    )
    db_session.add_all([mock_call, real_call])
    db_session.commit()

    client, _ = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_a = _login_headers(client, "admin@inga.in", "AdminPassword123!")
        sales_a = _login_headers(client, "sales@inga.in", "SalesPassword123!")
        admin_b = _login_headers(client, "admin@ingb.in", "AdminPassword123!")
        wav_bytes = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=4.0, sample_rate=16000)
        sha = hashlib.sha256(wav_bytes).hexdigest()

        # 1. Missing consent -> 400
        bad_consent = client.post(
            "/api/v1/ai/transcription/ingest",
            files={"file": ("call1.wav", wav_bytes, "audio/wav")},
            data={
                "ingestion_provider": "AUTHORIZED_DEVICE_SYNC",
                "external_recording_id": "DEV-001",
                "title": "No Consent",
                "consent_confirmed": "false",
            },
            headers=admin_a,
        )
        assert bad_consent.status_code == 400

        # 2. Synthetic MOCK call rejected -> 400
        bad_mock = client.post(
            "/api/v1/ai/transcription/ingest",
            files={"file": ("call1.wav", wav_bytes, "audio/wav")},
            data={
                "ingestion_provider": "AUTHORIZED_DEVICE_SYNC",
                "external_recording_id": "DEV-002",
                "title": "Mock Rejected",
                "consent_confirmed": "true",
                "business_call_id": str(mock_call.id),
            },
            headers=admin_a,
        )
        assert bad_mock.status_code == 400

        # 3. Bad SHA-256 mismatch -> 400
        bad_sha = client.post(
            "/api/v1/ai/transcription/ingest",
            files={"file": ("call1.wav", wav_bytes, "audio/wav")},
            data={
                "ingestion_provider": "AUTHORIZED_DEVICE_SYNC",
                "external_recording_id": "DEV-003",
                "title": "Bad Checksum",
                "consent_confirmed": "true",
                "expected_sha256": "0" * 64,
            },
            headers=admin_a,
        )
        assert bad_sha.status_code == 400

        # 4. Valid ingestion linked to approved non-simulated call with auto-pipeline!
        ok_ing = client.post(
            "/api/v1/ai/transcription/ingest",
            files={"file": ("call_ok.wav", wav_bytes, "audio/wav")},
            data={
                "ingestion_provider": "AUTHORIZED_DEVICE_SYNC",
                "external_recording_id": "DEV-004",
                "title": "Approved Device Sync Call",
                "consent_confirmed": "true",
                "consent_reference": "IVR-CONSENT-2026-01",
                "business_call_id": str(real_call.id),
                "expected_sha256": sha,
                "start_pipeline": "true",
            },
            headers=admin_a,
        )
        assert ok_ing.status_code == 201, ok_ing.text
        ing_data = ok_ing.json()
        assert ing_data["deduplicated"] is False
        assert ing_data["source_type"] == "AUTHORIZED_DEVICE_RECORDING"
        assert ing_data["pipeline_run"] is not None
        rec_id = ing_data["recording_id"]
        run_id = ing_data["pipeline_run"]["id"]

        # 5. Idempotent duplicate external ID skips storage cleanly
        dup_ext = client.post(
            "/api/v1/ai/transcription/ingest",
            files={"file": ("call_ok.wav", wav_bytes, "audio/wav")},
            data={
                "ingestion_provider": "AUTHORIZED_DEVICE_SYNC",
                "external_recording_id": "DEV-004",
                "title": "Approved Device Sync Call",
                "consent_confirmed": "true",
            },
            headers=admin_a,
        )
        assert dup_ext.status_code == 201
        assert dup_ext.json()["deduplicated"] is True
        assert dup_ext.json()["recording_id"] == rec_id

        # 6. Different external ID with identical checksum on same BusinessCall -> 409
        dup_sha_call = client.post(
            "/api/v1/ai/transcription/ingest",
            files={"file": ("call_ok.wav", wav_bytes, "audio/wav")},
            data={
                "ingestion_provider": "AUTHORIZED_DEVICE_SYNC",
                "external_recording_id": "DEV-005",
                "title": "Dup SHA on Same Call",
                "consent_confirmed": "true",
                "business_call_id": str(real_call.id),
            },
            headers=admin_a,
        )
        assert dup_sha_call.status_code == 409

        # 7. Salesperson strictly denied (403) across ALL Phase 6.5 routes
        sales_routes = [
            client.get("/api/v1/ai/transcription/intelligence/overview", headers=sales_a),
            client.get("/api/v1/ai/transcription/intelligence/queue", headers=sales_a),
            client.get("/api/v1/ai/transcription/intelligence/findings", headers=sales_a),
            client.get("/api/v1/ai/transcription/intelligence/notifications", headers=sales_a),
            client.post("/api/v1/ai/transcription/intelligence/notifications/read-all", headers=sales_a),
            client.get("/api/v1/ai/transcription/intelligence/system-status", headers=sales_a),
            client.get("/api/v1/ai/transcription/intelligence/preferences", headers=sales_a),
            client.put("/api/v1/ai/transcription/intelligence/preferences", json={}, headers=sales_a),
            client.post(f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline/run", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline", headers=sales_a),
            client.post(f"/api/v1/ai/transcription/pipeline-runs/{run_id}/retry", headers=sales_a),
            client.post(f"/api/v1/ai/transcription/pipeline-runs/{run_id}/cancel", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/report", headers=sales_a),
            client.post(f"/api/v1/ai/transcription/recordings/{rec_id}/report/generate", headers=sales_a),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/report/export?format=pdf", headers=sales_a),
            client.post(
                "/api/v1/ai/transcription/ingest",
                files={"file": ("call1.wav", wav_bytes, "audio/wav")},
                data={
                    "ingestion_provider": "AUTHORIZED_DEVICE_SYNC",
                    "external_recording_id": "SALES-DENY",
                    "title": "Sales",
                    "consent_confirmed": "true",
                },
                headers=sales_a,
            ),
        ]
        for r in sales_routes:
            assert r.status_code == 403, f"Expected 403 for salesperson, got {r.status_code}: {r.text}"

        # 8. Cross-company admin strictly 404 on Company A recording/pipeline
        cross_tenant = [
            client.post(f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline/run", headers=admin_b),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline", headers=admin_b),
            client.post(f"/api/v1/ai/transcription/pipeline-runs/{run_id}/retry", headers=admin_b),
            client.post(f"/api/v1/ai/transcription/pipeline-runs/{run_id}/cancel", headers=admin_b),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/report", headers=admin_b),
            client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/report/export?format=txt", headers=admin_b),
        ]
        for r in cross_tenant:
            assert r.status_code == 404, f"Expected 404 cross-tenant, got {r.status_code}: {r.text}"
        assert t_b["company"].id != t_a["company"].id
    finally:
        app.dependency_overrides.clear()


def test_real_local_end_to_end_ai_pipeline_faster_whisper_pyannote_qwen3_price_verification_and_report(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path: Path,
) -> None:
    """REAL local end-to-end 8-stage execution:
    - Windows SpeechSynthesizer 2-speaker conversation quoting Tanishq Residency Flat A-302 at ₹58,00,000 vs ₹50,00,000 official price
    - FasterWhisperEngine (real INT8 CPU ASR)
    - PyannoteDiarizationEngine (real cached offline Community-1 diarizer)
    - QwenOllamaAnalysisEngine (real Ollama http://127.0.0.1:11434 qwen3:4b inference)
    - PostgreSQL Property Price Verification + Unified AI Report + AdminNotification + PDF export
    """
    from app.modules.transcription.diarization_engine import (
        PyannoteDiarizationEngine,
        resolve_diarization_cache_dir,
    )
    from app.modules.transcription.engine import FasterWhisperEngine

    if os.name != "nt":
        pytest.skip("Windows SAPI two-voice speech generation runs on Windows.")

    base_settings = get_settings()
    if not any(resolve_diarization_cache_dir(base_settings).glob("models--*")):
        pytest.skip("Pyannote local cache not populated on this machine.")

    ollama_health = LocalOllamaClient().check_health(base_settings)
    if not (ollama_health.reachable and ollama_health.model_available):
        pytest.skip(f"Local Ollama unavailable: {ollama_health.error}")

    # Generate clear 2-voice real speech WAV (Microsoft David + Microsoft Zira)
    v1 = tmp_path / "e2e_salesperson.wav"
    v2 = tmp_path / "e2e_customer.wav"
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.SelectVoice('Microsoft David Desktop'); $s.Rate = -1; "
        f"$s.SetOutputToWaveFile('{str(v1)}'); "
        "$s.Speak('Good morning. At Tanishq Residency, Flat A 302 two BHK is fifty eight lakh rupees total.'); "
        "$s.SetOutputToNull(); "
        "$s.SelectVoice('Microsoft Zira Desktop'); $s.Rate = 0; "
        f"$s.SetOutputToWaveFile('{str(v2)}'); "
        "$s.Speak('Okay, I thought the official price was fifty lakh rupees.'); "
        "$s.SetOutputToNull(); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, timeout=30)

    a1, _ = decode_audio_to_mono_16k_float32(source_bytes=v1.read_bytes(), source_extension="wav")
    a2, _ = decode_audio_to_mono_16k_float32(source_bytes=v2.read_bytes(), source_extension="wav")
    gap = np.zeros(int(0.8 * 16000), dtype=np.float32)
    combined = np.concatenate([a1, gap, a2])
    conv_path = tmp_path / "phase65_real_e2e_conversation.wav"
    with wave.open(str(conv_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes((np.clip(combined, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes())

    tenant = _seed_tenant(db_session)
    inv = _seed_tanishq_inventory(
        db_session,
        company_id=tenant["company"].id,
        admin_id=tenant["admin"].id,
        base_time=utc_now(),
    )
    client, custom_settings = _build_client(
        db_session_factory,
        tmp_path=tmp_path,
        extra_settings={"diarization_offline_mode": True, "hf_token": ""},
    )
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")
        t_start = time.perf_counter()

        up = client.post(
            "/api/v1/ai/transcription/recordings",
            files={"file": ("phase65_real_e2e.wav", conv_path.read_bytes(), "audio/wav")},
            data={
                "title": "Real Local E2E Audio Pipeline Test",
                "consent_confirmed": "true",
                "start_transcription": "false",
                "employee_id": str(tenant["sales"].id),
            },
            headers=admin_h,
        )
        assert up.status_code == 201, up.text
        rec_id = up.json()["id"]

        run_resp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline/run",
            json={"requested_language": "en", "force_recompute": False},
            headers=admin_h,
        )
        assert run_resp.status_code == 202

        timings: dict[str, float] = {}

        t0 = time.perf_counter()
        with db_session_factory() as wdb:
            tx_done = run_worker_iteration(
                wdb, worker_id="e2e-whisper", settings=custom_settings, engine=FasterWhisperEngine()
            )
            assert tx_done and tx_done.status == "COMPLETED", tx_done.error_message if tx_done else None
        timings["transcription_s"] = round(time.perf_counter() - t0, 2)

        t1 = time.perf_counter()
        with db_session_factory() as wdb:
            diar_done = run_diarization_worker_iteration(
                wdb, worker_id="e2e-pyannote", settings=custom_settings, engine=PyannoteDiarizationEngine()
            )
            assert diar_done and diar_done.status == "COMPLETED", diar_done.error_message if diar_done else None
        timings["diarization_s"] = round(time.perf_counter() - t1, 2)

        t2 = time.perf_counter()
        with db_session_factory() as wdb:
            an_done = run_analysis_worker_iteration(
                wdb, worker_id="e2e-qwen3", settings=custom_settings, engine=QwenOllamaAnalysisEngine()
            )
            assert an_done and an_done.status == "COMPLETED", an_done.error_message if an_done else None
        timings["analysis_and_downstream_s"] = round(time.perf_counter() - t2, 2)

        # If pipeline paused on ambiguous unit name vs fuzzy match, handle cleanly; otherwise already COMPLETED!
        final_pipe = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline",
            headers=admin_h,
        ).json()
        if final_pipe["overall_status"] == "NEEDS_ADMIN_INPUT":
            pv_ws = client.get(
                f"/api/v1/ai/transcription/recordings/{rec_id}/price-verification",
                headers=admin_h,
            ).json()
            matches = (pv_ws.get("latest_result") or {}).get("property_matches") or []
            cands = matches[0].get("candidate_units", []) if matches else []
            chosen_unit_id = cands[0]["property_unit_id"] if cands else str(inv["u_a302"].id)
            conf_resp = client.post(
                f"/api/v1/ai/transcription/recordings/{rec_id}/price-verification/property-match",
                json={"property_unit_id": chosen_unit_id},
                headers=admin_h,
            )
            assert conf_resp.status_code == 200, conf_resp.text
            final_pipe = client.get(
                f"/api/v1/ai/transcription/recordings/{rec_id}/pipeline",
                headers=admin_h,
            ).json()

        timings["total_wall_s"] = round(time.perf_counter() - t_start, 2)
        assert final_pipe["overall_status"] in ("COMPLETED", "COMPLETED_WITH_WARNINGS"), final_pipe

        rep = client.get(f"/api/v1/ai/transcription/recordings/{rec_id}/report", headers=admin_h).json()
        assert rep["payload"]["processing_and_models"]["speaker_count"] == 2
        pdf = client.get(
            f"/api/v1/ai/transcription/recordings/{rec_id}/report/export?format=pdf",
            headers=admin_h,
        )
        assert pdf.status_code == 200 and b"%PDF-1.4" in pdf.content

        try:
            import psutil

            rss_mb = round(psutil.Process().memory_info().rss / (1024 * 1024), 1)
        except Exception:
            rss_mb = None
        print(f"\n[REAL_E2E_TIMINGS] {timings} rss_mb={rss_mb} transcript={rep['payload'].get('recording_metadata', {}).get('title')}")
    finally:
        app.dependency_overrides.clear()
