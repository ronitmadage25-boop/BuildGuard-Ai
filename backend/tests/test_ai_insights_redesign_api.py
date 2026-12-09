"""Backend regression tests for redesigned AI Insights overview metrics, customer insights, and Calls linking."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.modules.calling.models import BusinessCall, CallRecording
from app.modules.transcription.analysis_engine import QwenOllamaAnalysisEngine
from app.modules.transcription.models import AudioRecording
from tests.test_phase6_2_diarization import _build_client, _login_headers, _seed_tenant
from tests.test_phase6_3_analysis import _Phase63DiarizationFake, _Phase63WhisperFake, _StubOllamaClient
from tests.test_phase6_4_price_verification import _seed_tanishq_inventory
from tests.test_phase6_5_pipeline_and_intelligence import _drive_pipeline_workers
from tests.test_step1_authorized_device_sim_calling import _make_pcm16_wav_bytes


def test_ai_insights_overview_customer_insights_and_rbac_isolation(
    db_session_factory: sessionmaker[Session],
    db_session: Session,
    tmp_path,
) -> None:
    tenant = _seed_tenant(db_session)
    _seed_tanishq_inventory(
        db_session,
        company_id=tenant["company"].id,
        admin_id=tenant["admin"].id,
        base_time=datetime.now(timezone.utc),
    )
    # Seed a clean BusinessCall linked to AudioRecording + an unlinked historical upload
    clean_call = BusinessCall(
        company_id=tenant["company"].id,
        employee_id=tenant["sales"].id,
        customer_id=tenant["customer"].id,
        provider_name="AUTHORIZED_DEVICE_SIM",
        is_simulated=False,
        from_number="+919820012345",
        to_number="+919820067890",
        direction="OUTBOUND_SIM",
        status="COMPLETED",
        recording_status="STORED",
        consent_notice_status="IN_APP_ACKNOWLEDGED",
        network_verification_status="VERIFIED_OFFICE_IP",
        duration_seconds=35,
        conversation_duration_seconds=32,
    )
    db_session.add(clean_call)
    db_session.commit()

    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        admin_h = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")
        sales_h = _login_headers(client, "sales@crest-builders.in", "SalesPassword123!")

        wav_bytes = _make_pcm16_wav_bytes(duration_seconds=2.0)

        # Recording 1: Clean conversation with customer budget & requirements, zero concerns
        up1 = client.post(
            "/api/v1/ai/transcription/recordings",
            headers=admin_h,
            files={"file": ("clean_call.wav", wav_bytes, "audio/wav")},
            data={
                "title": "Clean 2 BHK Inquiry",
                "consent_confirmed": "true",
                "customer_id": str(tenant["customer"].id),
                "employee_id": str(tenant["sales"].id),
                "business_call_id": str(clean_call.id),
                "run_complete_pipeline": "true",
            },
        )
        assert up1.status_code == 201, up1.text
        rec1_id = up1.json()["id"]

        # Recording 2: Unprocessed recording (must NEVER count as no concerns detected)
        up2 = client.post(
            "/api/v1/ai/transcription/recordings",
            headers=admin_h,
            files={"file": ("unprocessed.wav", wav_bytes, "audio/wav")},
            data={
                "title": "Awaiting Analysis Recording",
                "consent_confirmed": "true",
                "start_transcription": "false",
                "run_complete_pipeline": "false",
            },
        )
        assert up2.status_code == 201, up2.text

        _drive_pipeline_workers(
            db_session_factory,
            settings=settings,
            whisper_engine=_Phase63WhisperFake(
                [
                    "Customer wants a 2 BHK at Tanishq Residency with covered parking.",
                    "Customer budget is 50 lakh rupees and would like a site visit this Sunday.",
                ],
                language="en",
            ),
            diarization_engine=_Phase63DiarizationFake(),
            analysis_engine=QwenOllamaAnalysisEngine(
                client=_StubOllamaClient(
                    [
                        {
                            "conversation_overview": "Customer requested a 2 BHK with parking at Tanishq Residency and a Sunday site visit.",
                            "discussed_property_requirements": ["2 BHK", "Covered parking"],
                            "mentioned_monetary_amounts": [
                                {
                                    "raw_text": "50 lakh rupees",
                                    "classification": "CUSTOMER_BUDGET",
                                    "context": "Customer maximum budget",
                                    "recipient_or_purpose": "Customer budget",
                                    "is_negated_or_hypothetical": False,
                                    "uncertainty_note": "",
                                    "segment_ref": 1,
                                }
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
                                    "exact_quote": "2 BHK at Tanishq Residency",
                                    "segment_refs": [0],
                                }
                            ],
                            "important_commitments": ["Schedule site visit this Sunday"],
                            "limitations": [],
                            "concerns": [],
                        }
                    ]
                )  # type: ignore[arg-type]
            ),
        )

        ov = client.get("/api/v1/ai/transcription/intelligence/overview", headers=admin_h)
        assert ov.status_code == 200, ov.text
        ov_data = ov.json()
        assert ov_data["total_authorized_recordings"] == 2
        assert ov_data["analyzed_recordings"] == 1
        assert ov_data["awaiting_analysis_recordings"] == 1
        # Strictly 1 clean analyzed conversation; unprocessed recording is NOT counted safe
        assert ov_data["no_concerns_detected_conversations"] == 1
        assert ov_data["conversations_requiring_review"] == 0
        assert len(ov_data["recent_conversation_insights"]) == 2
        statuses_by_id = {
            x["recording_id"]: x["business_status"]
            for x in ov_data["recent_conversation_insights"]
        }
        assert statuses_by_id[rec1_id] == "NO_CONCERNS_DETECTED"
        assert statuses_by_id[up2.json()["id"]] == "AWAITING_ANALYSIS"

        # Customer Insights endpoint aggregates real extractions accurately
        ci = client.get(
            "/api/v1/ai/transcription/intelligence/customer-insights",
            headers=admin_h,
        )
        assert ci.status_code == 200, ci.text
        ci_data = ci.json()
        assert ci_data["analyzed_conversations_count"] == 1
        assert ci_data["conversations_with_requirements_count"] == 1
        assert ci_data["conversations_with_budget_count"] == 1
        assert ci_data["booking_or_site_visit_signals_count"] == 1
        assert any(c["label"] == "2 BHK" for c in ci_data["configurations_distribution"])
        assert any(p["label"] == "Tanishq Residency" for p in ci_data["projects_distribution"])
        assert ci_data["items"][0]["site_visit_discussed"] is True

        # Admin call detail includes ai_recording_id; Salesperson NEVER sees ai_recording_id or AI endpoints
        admin_call = client.get(f"/api/v1/calling/calls/{clean_call.id}", headers=admin_h)
        assert admin_call.status_code == 200, admin_call.text
        assert admin_call.json()["ai_recording_id"] == rec1_id
        assert admin_call.json()["ai_business_status"] == "NO_CONCERNS_DETECTED"

        sales_call = client.get(f"/api/v1/calling/calls/{clean_call.id}", headers=sales_h)
        assert sales_call.status_code == 200
        assert sales_call.json()["ai_recording_id"] is None
        assert sales_call.json()["ai_business_status"] is None
        assert (
            client.get(
                "/api/v1/ai/transcription/intelligence/customer-insights",
                headers=sales_h,
            ).status_code
            == 403
        )
    finally:
        from app.main import app

        app.dependency_overrides.clear()


def test_official_report_branding_html_txt_and_pdf() -> None:
    from app.modules.transcription.report_pdf import (
        BRAND_NAME,
        BRAND_TAGLINE,
        render_report_html,
        render_report_pdf_bytes,
        render_report_txt,
    )

    payload = {
        "recording_metadata": {
            "recording_id": "rec-brand-1",
            "title": "Sample Builder Conversation",
            "source_type": "BUSINESS_CALL",
            "duration_seconds": 45,
            "customer_name": "Amit Deshmukh",
            "employee_name": "Rohit Patil",
        },
        "processing_and_models": {
            "overall_status": "COMPLETED",
            "report_version": 1,
            "detected_language": "en",
        },
        "conversation_summary": "Customer inquired about 2 BHK availability and approved pricing.",
        "discussed_customer_requirements": ["2 BHK, Covered Parking"],
        "potential_policy_concerns": [],
        "monetary_statements": [],
        "verified_property_matches": [],
        "price_comparisons": [],
        "administrator_decisions": [],
        "transcript_quality_warnings": [],
        "analysis_limitations": [],
    }

    txt = render_report_txt(payload)
    assert "BUILDGUARD AI" in txt
    assert BRAND_TAGLINE in txt

    html_doc = render_report_html(payload)
    assert BRAND_NAME in html_doc
    assert BRAND_TAGLINE in html_doc
    assert "data:image/png;base64," in html_doc

    pdf_bytes = render_report_pdf_bytes(payload)
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert b"/Im1" in pdf_bytes
    assert BRAND_TAGLINE.encode("ascii") in pdf_bytes
    assert b"%%EOF" in pdf_bytes
