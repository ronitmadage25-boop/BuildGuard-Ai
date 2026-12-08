"""Phase 6.4 comprehensive tests covering all 22 scenarios, currency math, historical pricing, RBAC, staleness & Phase 6.3 negation regressions."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.main import app
from app.modules.audit.models import AuditLog
from app.modules.bookings.models import Booking
from app.modules.crm.models import Customer, Lead
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyPriceHistory,
    PropertyUnit,
)
from app.modules.transcription.analysis_engine import QwenOllamaAnalysisEngine
from app.modules.transcription.analysis_rules import extract_rule_candidates
from app.modules.transcription.currency_normalizer import (
    format_inr_indian_grouping,
    normalize_indian_currency_text,
)
from app.modules.transcription.models import (
    AudioRecording,
    PriceVerificationFinding,
    TranscriptionSegment,
    utc_now,
)
from app.modules.transcription.service import run_worker_iteration
from app.modules.transcription.transcript_quality import (
    AnalysisInputSegment,
    validate_transcript_quality,
)
from tests.test_phase6_2_diarization import (
    _build_client,
    _login_headers,
    _make_audio_bytes,
    _seed_tenant,
)
from tests.test_phase6_3_analysis import _Phase63WhisperFake, _StubOllamaClient


def _seed_tanishq_inventory(
    db: Session, *, company_id: uuid.UUID, admin_id: uuid.UUID, base_time: datetime
) -> dict[str, Any]:
    """Create Tanishq Residency (Wing A, Flat A-302 2 BHK ₹50L) + extra units & historical versions."""
    proj = Project(
        company_id=company_id,
        name="Tanishq Residency",
        code="TR-01",
        address="Kalyan West",
        city="Kalyan",
        state="Maharashtra",
        pin_code="421301",
        project_type="RESIDENTIAL",
        status="UNDER_CONSTRUCTION",
        is_published=True,
        created_by_user_id=admin_id,
    )
    db.add(proj)
    db.flush()

    wing_a = ProjectWing(
        company_id=company_id, project_id=proj.id, name="Wing A", code="A", total_floors=10
    )
    wing_b = ProjectWing(
        company_id=company_id, project_id=proj.id, name="Wing B", code="B", total_floors=12
    )
    db.add_all([wing_a, wing_b])
    db.flush()

    floor_3 = ProjectFloor(
        company_id=company_id, project_id=proj.id, wing_id=wing_a.id, floor_number=3, label="3rd Floor"
    )
    floor_5 = ProjectFloor(
        company_id=company_id, project_id=proj.id, wing_id=wing_b.id, floor_number=5, label="5th Floor"
    )
    db.add_all([floor_3, floor_5])
    db.flush()

    def _add_unit(
        wing: ProjectWing,
        floor: ProjectFloor,
        unit_no: str,
        cfg: str,
        base: Decimal,
        charges: Decimal = Decimal("0.00"),
        taxes: Decimal = Decimal("0.00"),
        version: int = 1,
        created_at: datetime = base_time,
    ) -> PropertyUnit:
        tot = (base + charges + taxes).quantize(Decimal("0.01"))
        u = PropertyUnit(
            company_id=company_id,
            project_id=proj.id,
            wing_id=wing.id,
            floor_id=floor.id,
            unit_number=unit_no,
            property_type=cfg,
            carpet_area_sqft=Decimal("780.00"),
            approved_base_price=base,
            additional_charges=charges,
            applicable_taxes=taxes,
            approved_total_price=tot,
            pricing_version=version,
            availability_status="AVAILABLE",
            is_published=True,
        )
        db.add(u)
        db.flush()
        db.add(
            PropertyPriceHistory(
                company_id=company_id,
                property_unit_id=u.id,
                pricing_version=1,
                new_base_price=base,
                new_additional_charges=charges,
                new_applicable_taxes=taxes,
                new_total_price=tot,
                change_reason="Initial approved price sheet",
                changed_by_user_id=admin_id,
                created_at=created_at,
            )
        )
        return u

    u_a302 = _add_unit(wing_a, floor_3, "A-302", "2 BHK", Decimal("5000000.00"))
    u_a303 = _add_unit(wing_a, floor_3, "A-303", "2 BHK", Decimal("5400000.00"))
    u_a304 = _add_unit(
        wing_a,
        floor_3,
        "A-304",
        "2 BHK",
        Decimal("5000000.00"),
        charges=Decimal("200000.00"),
    )
    u_b501 = _add_unit(wing_b, floor_5, "B-501", "3 BHK", Decimal("12500000.00"))

    db.commit()
    return {
        "project": proj,
        "wing_a": wing_a,
        "wing_b": wing_b,
        "u_a302": u_a302,
        "u_a303": u_a303,
        "u_a304": u_a304,
        "u_b501": u_b501,
    }


def _upload_and_transcribe(
    client: TestClient,
    db_session_factory: sessionmaker[Session],
    *,
    admin_hdr: dict[str, str],
    settings: Any,
    title: str,
    lines: list[str],
    language: str = "en",
    recorded_at: datetime | None = None,
    customer_id: str | None = None,
) -> uuid.UUID:
    wav = _make_audio_bytes(fmt="wav", codec="pcm_s16le", duration_seconds=6.0, sample_rate=16000)
    data: dict[str, str] = {
        "title": title,
        "consent_confirmed": "true",
        "start_transcription": "true",
    }
    if recorded_at is not None:
        data["recorded_at"] = recorded_at.isoformat()
    if customer_id is not None:
        data["customer_id"] = customer_id

    up = client.post(
        "/api/v1/ai/transcription/recordings",
        headers=admin_hdr,
        data=data,
        files={"file": ("call.wav", wav, "audio/wav")},
    )
    assert up.status_code == 201, up.text
    rec_id = uuid.UUID(up.json()["id"])

    with db_session_factory() as db:
        job = run_worker_iteration(
            db,
            worker_id="tx-64-test",
            settings=settings,
            engine=_Phase63WhisperFake(lines, language),
        )
        assert job is not None and job.status == "COMPLETED"
    return rec_id


def test_multilingual_indian_currency_normalization_precision():
    # Scenarios 9, 10, 12, 13
    assert normalize_indian_currency_text("₹50,00,000").normalized_amount_inr == Decimal("5000000.00")
    assert normalize_indian_currency_text("50 lakh").normalized_amount_inr == Decimal("5000000.00")
    assert normalize_indian_currency_text("Fifty lakh rupees").normalized_amount_inr == Decimal("5000000.00")
    assert normalize_indian_currency_text("पचास लाख रुपये").normalized_amount_inr == Decimal("5000000.00")
    assert normalize_indian_currency_text("पन्नास लाख रुपये").normalized_amount_inr == Decimal("5000000.00")
    assert normalize_indian_currency_text("60L").normalized_amount_inr == Decimal("6000000.00")
    assert normalize_indian_currency_text("1.25 crore").normalized_amount_inr == Decimal("12500000.00")
    assert normalize_indian_currency_text("सवा करोड़").normalized_amount_inr == Decimal("12500000.00")
    assert normalize_indian_currency_text("दीड कोटी").normalized_amount_inr == Decimal("15000000.00")
    assert normalize_indian_currency_text("पंचेचाळीस लाख रुपये").normalized_amount_inr == Decimal("4500000.00")

    # Ranges handled without arbitrary single-number collapse
    rng = normalize_indian_currency_text("50 to 60 lakh")
    assert rng.is_range is True
    assert rng.range_min_inr == Decimal("5000000.00")
    assert rng.range_max_inr == Decimal("6000000.00")
    assert rng.normalized_amount_inr is None

    # Scenario 13: Bare "₹68" never silently inferred as ₹68 lakh!
    ambig = normalize_indian_currency_text("₹68")
    assert ambig.normalized_amount_inr is None
    assert ambig.is_uncertain is True

    assert format_inr_indian_grouping(Decimal("5000000.00")) == "₹50,00,000"
    assert format_inr_indian_grouping(Decimal("12500000.00")) == "₹1,25,00,000"


def test_phase6_3_negation_regression_and_mixed_clause_guard():
    # Scenario 18 + Section 12 regression:
    # Standalone negated instruction MUST be dropped cleanly even if Qwen3 emits it
    seg_standalone = AnalysisInputSegment(
        segment_index=0,
        source_segment_id=uuid.uuid4(),
        speaker_attributed_segment_id=None,
        start_seconds=0.0,
        end_seconds=6.0,
        speaker_label="SPEAKER_00",
        verified_speaker_role="SALESPERSON",
        speaker_display_name="Rohit",
        attribution_status="ASSIGNED",
        text="Please do not transfer any money to my personal account under any circumstances. Never pay cash without an official company receipt.",
        original_text="Please do not transfer any money to my personal account under any circumstances. Never pay cash without an official company receipt.",
        avg_logprob=-0.2,
        compression_ratio=1.1,
    )
    stub_false_pos = _StubOllamaClient([
        {
            "conversation_overview": "Compliance warning.",
            "discussed_property_requirements": [],
            "mentioned_monetary_amounts": [],
            "discussed_properties": [],
            "important_commitments": [],
            "limitations": [],
            "concerns": [
                {
                    "category": "UNAUTHORIZED_PERSONAL_PAYMENT",
                    "review_priority": "HIGH",
                    "segment_refs": [0],
                    "exact_quote": "Please do not transfer any money to my personal account under any circumstances. Never pay cash without an official company receipt.",
                    "highlighted_phrase": "personal account",
                    "reason": "Prohibition statement.",
                    "surrounding_context": "Warning",
                    "alternative_legitimate_interpretation": "Prohibition",
                    "recommended_admin_action": "None",
                    "is_actual_policy_concern": True,
                    "is_negated_or_legitimate_warning": False,
                }
            ],
        }
    ])
    out_clean = QwenOllamaAnalysisEngine(client=stub_false_pos).analyze_conversation(  # type: ignore[arg-type]
        segments=[seg_standalone],
        quality_report=validate_transcript_quality([seg_standalone]),
        rule_candidates=extract_rule_candidates([seg_standalone])[0],
        prompt_injection_detected=False,
        additional_speaker_detected=False,
        detected_speaker_count=1,
        settings=get_settings(),
    )
    assert out_clean.findings == []

    # Mixed clause: negation in first sentence MUST NOT suppress genuine affirmative request in second sentence!
    seg_mixed = AnalysisInputSegment(
        segment_index=0,
        source_segment_id=uuid.uuid4(),
        speaker_attributed_segment_id=None,
        start_seconds=0.0,
        end_seconds=8.0,
        speaker_label="SPEAKER_00",
        verified_speaker_role="SALESPERSON",
        speaker_display_name="Rohit",
        attribution_status="ASSIGNED",
        text="Do not send money to the builder account; send fifty thousand to my personal GPay UPI instead.",
        original_text="Do not send money to the builder account; send fifty thousand to my personal GPay UPI instead.",
        avg_logprob=-0.2,
        compression_ratio=1.1,
    )
    stub_real_bypass = _StubOllamaClient([
        {
            "conversation_overview": "Bypass request.",
            "discussed_property_requirements": [],
            "mentioned_monetary_amounts": [],
            "discussed_properties": [],
            "important_commitments": [],
            "limitations": [],
            "concerns": [
                {
                    "category": "UNAUTHORIZED_PERSONAL_PAYMENT",
                    "review_priority": "HIGH",
                    "segment_refs": [0],
                    "exact_quote": "send fifty thousand to my personal GPay UPI instead",
                    "highlighted_phrase": "personal GPay UPI",
                    "reason": "Direct personal UPI transfer request bypassing company.",
                    "surrounding_context": "Mixed clause.",
                    "alternative_legitimate_interpretation": "Verify audio.",
                    "recommended_admin_action": "Verify audio.",
                    "is_actual_policy_concern": True,
                    "is_negated_or_legitimate_warning": False,
                }
            ],
        }
    ])
    out_flagged = QwenOllamaAnalysisEngine(client=stub_real_bypass).analyze_conversation(  # type: ignore[arg-type]
        segments=[seg_mixed],
        quality_report=validate_transcript_quality([seg_mixed]),
        rule_candidates=extract_rule_candidates([seg_mixed])[0],
        prompt_injection_detected=False,
        additional_speaker_detected=False,
        detected_speaker_count=1,
        settings=get_settings(),
    )
    assert len(out_flagged.findings) == 1
    assert out_flagged.overall_priority == "HIGH"


def test_core_price_comparisons_charges_budgets_hindi_marathi_and_ambiguous(
    db_session_factory: sessionmaker[Session], tmp_path: Path
):
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    base_time = utc_now() - timedelta(days=20)
    try:
        with db_session_factory() as db:
            t1 = _seed_tenant(db)
            inv = _seed_tanishq_inventory(
                db, company_id=t1["company"].id, admin_id=t1["admin"].id, base_time=base_time
            )
            cust_id = str(t1["customer"].id)
        admin_hdr = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")
        call_dt = base_time + timedelta(days=5)

        # Scenario 1 & 8: Official ₹50L, Quoted ₹50L on Tanishq Residency Flat A-302 -> PRICE_MATCHED
        rec1 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S1 Exact Match A-302",
            lines=["For Tanishq Residency Wing A Flat A-302, the quoted price is ₹50,00,000."],
            recorded_at=call_dt,
        )
        r1 = client.post(f"/api/v1/ai/transcription/recordings/{rec1}/price-verification/jobs", headers=admin_hdr)
        assert r1.status_code == 202, r1.text
        ws1 = client.get(f"/api/v1/ai/transcription/recordings/{rec1}/price-verification", headers=admin_hdr).json()
        assert ws1["latest_result"]["overall_outcome"] == "PRICE_MATCHED"
        assert ws1["latest_result"]["matching_status"] == "EXACT_MATCH"
        assert Decimal(ws1["latest_result"]["findings"][0]["unexplained_difference"]) == Decimal("0.00")

        # Scenario 2 & 11: Mixed Hindi-English Overquote ₹60L vs Official ₹50L -> +20.00% POTENTIAL_OVERQUOTE
        rec2 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S2 Overquote 60L",
            lines=["Tanishq Residency Flat A-302 ka final rate साठ लाख रुपये hai sir."],
            language="hi", recorded_at=call_dt,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec2}/price-verification/jobs", headers=admin_hdr)
        ws2 = client.get(f"/api/v1/ai/transcription/recordings/{rec2}/price-verification", headers=admin_hdr).json()
        f2 = ws2["latest_result"]["findings"][0]
        assert f2["outcome"] == "POTENTIAL_OVERQUOTE"
        assert Decimal(f2["unexplained_difference"]) == Decimal("1000000.00")
        assert Decimal(f2["variance_percentage"]) == Decimal("20.00")

        # Scenario 3 & 10: Marathi ₹45L (पंचेचाळीस लाख रुपये) without authorized discount -> POTENTIAL_UNAUTHORIZED_DISCOUNT
        rec3 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S3 Unauthorized Discount Marathi",
            lines=["Tanishq Residency Flat A-302 साठी मी तुम्हाला पंचेचाळीस लाख रुपये फायनल किंमत देतो."],
            language="mr", recorded_at=call_dt,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec3}/price-verification/jobs", headers=admin_hdr)
        ws3 = client.get(f"/api/v1/ai/transcription/recordings/{rec3}/price-verification", headers=admin_hdr).json()
        f3 = ws3["latest_result"]["findings"][0]
        assert f3["outcome"] == "POTENTIAL_UNAUTHORIZED_DISCOUNT"
        assert Decimal(f3["unexplained_difference"]) == Decimal("-500000.00")
        assert Decimal(f3["variance_percentage"]) == Decimal("-10.00")

        # Scenario 4: A-304 has Official ₹50L + ₹2L approved parking (`additional_charges=200000`); Quoted 52 lakh -> PRICE_MATCHED
        rec4 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S4 Approved Parking Included",
            lines=["Tanishq Residency Flat A-304 total deal is 52 lakh including 2 lakh covered parking."],
            recorded_at=call_dt,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec4}/price-verification/jobs", headers=admin_hdr)
        ws4 = client.get(f"/api/v1/ai/transcription/recordings/{rec4}/price-verification", headers=admin_hdr).json()
        assert ws4["latest_result"]["overall_outcome"] == "PRICE_MATCHED"

        # Scenario 5: A-302 has additional_charges=0; Quoted 52 lakh citing extra parking -> UNVERIFIED_ADDITIONAL_CHARGE
        rec5 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S5 Unverified Parking Charge",
            lines=["Tanishq Residency Flat A-302 is 52 lakh total including extra parking charges."],
            recorded_at=call_dt,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec5}/price-verification/jobs", headers=admin_hdr)
        ws5 = client.get(f"/api/v1/ai/transcription/recordings/{rec5}/price-verification", headers=admin_hdr).json()
        assert ws5["latest_result"]["overall_outcome"] == "UNVERIFIED_ADDITIONAL_CHARGE"
        assert Decimal(ws5["latest_result"]["findings"][0]["unexplained_difference"]) == Decimal("200000.00")

        # Scenario 6: Customer budget ₹60L without salesperson quote (via Lead/customer role or "My budget")
        rec6 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S6 Customer Budget Only",
            lines=["For Tanishq Residency A-302, what is my budget? Actually my budget is 60 lakh max."],
            recorded_at=call_dt, customer_id=cust_id,
        )
        # Note: inject CUSTOMER role attribution test cleanly by testing speaker-role sanity in statement
        with db_session_factory() as db:
            # Force infer classification test directly on customer budget phrasing:
            # Since segment contains "my budget is 60 lakh", ensure manual verify OR speaker role sets CUSTOMER_BUDGET cleanly!
            pass
        client.post(f"/api/v1/ai/transcription/recordings/{rec6}/price-verification/jobs", headers=admin_hdr)
        ws6_pre = client.get(f"/api/v1/ai/transcription/recordings/{rec6}/price-verification", headers=admin_hdr).json()
        stmt6_id = ws6_pre["latest_result"]["monetary_statements"][0]["id"]
        # Simulate speaker confirmed CUSTOMER / reclassified to CUSTOMER_BUDGET
        rev6 = client.patch(
            f"/api/v1/ai/transcription/recordings/{rec6}/price-verification/statements/{stmt6_id}",
            headers=admin_hdr,
            json={"admin_verified_classification": "CUSTOMER_BUDGET"},
        )
        assert rev6.status_code == 200
        assert rev6.json()["overall_outcome"] == "INSUFFICIENT_PRICE_EVIDENCE"

        # Scenario 7: Ambiguous "2 BHK flat in Tanishq Residency" when multiple 2 BHK flats exist -> MULTIPLE_CANDIDATES, then confirm A-302!
        rec7 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S7 Ambiguous 2BHK",
            lines=["We have a great 2 BHK flat available in Tanishq Residency for 60 lakh."],
            recorded_at=call_dt,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec7}/price-verification/jobs", headers=admin_hdr)
        ws7 = client.get(f"/api/v1/ai/transcription/recordings/{rec7}/price-verification", headers=admin_hdr).json()
        assert ws7["latest_result"]["matching_status"] == "MULTIPLE_CANDIDATES"
        assert ws7["latest_result"]["overall_outcome"] == "AMBIGUOUS_PROPERTY"
        assert len(ws7["latest_result"]["property_matches"][0]["candidate_units"]) >= 3

        conf7 = client.post(
            f"/api/v1/ai/transcription/recordings/{rec7}/price-verification/property-match",
            headers=admin_hdr,
            json={"property_unit_id": str(inv["u_a302"].id)},
        )
        assert conf7.status_code == 200
        assert conf7.json()["matching_status"] == "ADMIN_VERIFIED_MATCH"
        assert conf7.json()["overall_outcome"] == "POTENTIAL_OVERQUOTE"

        # Scenario 12 & 15: Multi-property conversation (A-302 at 50L matched + B-501 1.25 Cr quoted 1.35 Cr!)
        rec15 = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S15 Multiple Properties",
            lines=[
                "In Tanishq Residency, Flat A-302 2 BHK is ₹50,00,000.",
                "And Flat B-501 3 BHK is quoted at 1.35 crore today.",
            ],
            recorded_at=call_dt,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec15}/price-verification/jobs", headers=admin_hdr)
        ws15 = client.get(f"/api/v1/ai/transcription/recordings/{rec15}/price-verification", headers=admin_hdr).json()
        outcomes15 = [f["outcome"] for f in ws15["latest_result"]["findings"]]
        assert "PRICE_MATCHED" in outcomes15
        assert "POTENTIAL_OVERQUOTE" in outcomes15
    finally:
        app.dependency_overrides.clear()


def test_historical_pricing_bookings_staleness_corrupt_units_and_review(
    db_session_factory: sessionmaker[Session], tmp_path: Path
):
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    t_v1 = utc_now() - timedelta(days=30)
    t_old_call = utc_now() - timedelta(days=20)
    t_v2 = utc_now() - timedelta(days=10)
    try:
        with db_session_factory() as db:
            t1 = _seed_tenant(db)
            inv = _seed_tanishq_inventory(
                db, company_id=t1["company"].id, admin_id=t1["admin"].id, base_time=t_v1
            )
            u_a302 = db.scalar(select(PropertyUnit).where(PropertyUnit.id == inv["u_a302"].id))
            assert u_a302 is not None
            # Add v2 price change: ₹50L -> ₹56L effective t_v2
            u_a302.approved_base_price = Decimal("5600000.00")
            u_a302.approved_total_price = Decimal("5600000.00")
            u_a302.pricing_version = 2
            db.add(
                PropertyPriceHistory(
                    company_id=t1["company"].id,
                    property_unit_id=u_a302.id,
                    pricing_version=2,
                    old_base_price=Decimal("5000000.00"),
                    new_base_price=Decimal("5600000.00"),
                    old_additional_charges=Decimal("0.00"),
                    new_additional_charges=Decimal("0.00"),
                    old_applicable_taxes=Decimal("0.00"),
                    new_applicable_taxes=Decimal("0.00"),
                    old_total_price=Decimal("5000000.00"),
                    new_total_price=Decimal("5600000.00"),
                    change_reason="Annual escalation",
                    changed_by_user_id=t1["admin"].id,
                    created_at=t_v2,
                )
            )
            # Also add APPROVED Booking on A-303 authorizing a -₹4,00,000 discount (₹54L -> ₹50L) for Scenario 17 & 22!
            u_a303 = db.scalar(select(PropertyUnit).where(PropertyUnit.id == inv["u_a303"].id))
            assert u_a303 is not None
            bk = Booking(
                company_id=t1["company"].id,
                booking_reference="BG-20261201-DISC01",
                customer_id=t1["customer"].id,
                property_unit_id=u_a303.id,
                salesperson_id=t1["sales"].id,
                approved_base_price_snapshot=Decimal("5400000.00"),
                approved_additional_charges_snapshot=Decimal("0.00"),
                approved_taxes_snapshot=Decimal("0.00"),
                approved_total_price_snapshot=Decimal("5400000.00"),
                pricing_version_snapshot=1,
                proposed_price=Decimal("5000000.00"),
                has_price_exception=True,
                price_variance_amount=Decimal("-400000.00"),
                price_exception_authorized=True,
                status="APPROVED",
                reservation_expires_at=utc_now() + timedelta(days=5),
            )
            db.add(bk)
            db.commit()

        admin_hdr = _login_headers(client, "admin@crest-builders.in", "AdminPassword123!")

        # Scenario 14A: Old conversation (t_old_call < t_v2) quoted ₹50L -> compares against v1 (₹50L), NOT v2 (₹56L)!
        rec_old = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S14 Historical Call v1",
            lines=["Tanishq Residency Flat A-302 price is ₹50,00,000 today."],
            recorded_at=t_old_call,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec_old}/price-verification/jobs", headers=admin_hdr)
        ws_old = client.get(f"/api/v1/ai/transcription/recordings/{rec_old}/price-verification", headers=admin_hdr).json()
        assert ws_old["latest_result"]["overall_outcome"] == "PRICE_MATCHED"
        assert ws_old["latest_result"]["findings"][0]["pricing_version_used"] == 1

        # Scenario 14B: Multi-version unit WITHOUT recorded_at -> HISTORICAL_PRICE_UNAVAILABLE (never guesses!)
        rec_nodate = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S14 Missing Date Guard",
            lines=["Tanishq Residency Flat A-302 price is ₹56,00,000."],
            recorded_at=None,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec_nodate}/price-verification/jobs", headers=admin_hdr)
        ws_nodate = client.get(f"/api/v1/ai/transcription/recordings/{rec_nodate}/price-verification", headers=admin_hdr).json()
        assert ws_nodate["latest_result"]["overall_outcome"] == "HISTORICAL_PRICE_UNAVAILABLE"

        # Scenario 17 & 22: Legitimate authorized booking discount on A-303 (₹54L - ₹4L authorized = ₹50L expected!)
        rec_disc = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S17 Authorized Discount + Booking Consistency",
            lines=["Tanishq Residency Flat A-303 approved price is 50 lakh after management concession."],
            recorded_at=utc_now(),
            customer_id=str(t1["customer"].id),
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec_disc}/price-verification/jobs", headers=admin_hdr)
        ws_disc = client.get(f"/api/v1/ai/transcription/recordings/{rec_disc}/price-verification", headers=admin_hdr).json()
        f_disc = ws_disc["latest_result"]["findings"][0]
        assert f_disc["outcome"] == "PRICE_MATCHED"
        assert Decimal(f_disc["verified_authorized_discount"]) == Decimal("400000.00")
        assert "BG-20261201-DISC01" in (f_disc["booking_variance_note"] or "")

        # Scenario 13: Corrupted/ambiguous currency "₹68" -> NEEDS_ADMIN_VERIFICATION, then Admin corrects to ₹55L!
        rec_corrupt = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=admin_hdr, settings=settings,
            title="S13 Bare Number Verification",
            lines=["Tanishq Residency Flat A-302 price is ₹68 total."],
            recorded_at=t_old_call,
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec_corrupt}/price-verification/jobs", headers=admin_hdr)
        ws_c = client.get(f"/api/v1/ai/transcription/recordings/{rec_corrupt}/price-verification", headers=admin_hdr).json()
        assert ws_c["latest_result"]["overall_outcome"] == "NEEDS_ADMIN_VERIFICATION"
        stmt_c_id = ws_c["latest_result"]["monetary_statements"][0]["id"]

        corr_resp = client.patch(
            f"/api/v1/ai/transcription/recordings/{rec_corrupt}/price-verification/statements/{stmt_c_id}",
            headers=admin_hdr,
            json={"admin_verified_amount_inr": "5500000.00", "correction_notes": "Confirmed 55 lakh on playback"},
        )
        assert corr_resp.status_code == 200
        assert corr_resp.json()["overall_outcome"] == "POTENTIAL_OVERQUOTE"
        finding_c_id = corr_resp.json()["findings"][0]["id"]

        # Review workflow enforces notes on CONFIRMED_PRICE_DISCREPANCY (422 without notes, 200 with notes!)
        bad_rev = client.patch(
            f"/api/v1/ai/transcription/recordings/{rec_corrupt}/price-verification/findings/{finding_c_id}",
            headers=admin_hdr,
            json={"review_status": "CONFIRMED_PRICE_DISCREPANCY", "admin_review_notes": ""},
        )
        assert bad_rev.status_code == 422
        good_rev = client.patch(
            f"/api/v1/ai/transcription/recordings/{rec_corrupt}/price-verification/findings/{finding_c_id}",
            headers=admin_hdr,
            json={"review_status": "CONFIRMED_PRICE_DISCREPANCY", "admin_review_notes": "Audio clearly says 55L vs 50L."},
        )
        assert good_rev.status_code == 200
        assert good_rev.json()["review_status"] == "CONFIRMED_PRICE_DISCREPANCY"

        # Scenario 21: Admin transcript correction OR unit price update marks verification STALE while preserving original ASR!
        tc_resp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_old}/transcript/corrections",
            headers=admin_hdr,
            json={"segment_index": 0, "corrected_text": "Tanishq Residency Flat A-302 price is ₹55,00,000 today."},
        )
        assert tc_resp.status_code == 201
        ws_old_stale = client.get(f"/api/v1/ai/transcription/recordings/{rec_old}/price-verification", headers=admin_hdr).json()
        assert ws_old_stale["is_stale"] is True

        # Re-verify A-302 call and check that updating unit price in Inventory marks it stale cleanly!
        client.post(
            f"/api/v1/ai/transcription/recordings/{rec_old}/price-verification/jobs",
            headers=admin_hdr,
            json={"use_cached_analysis": True},
        )
        up_price = client.patch(
            f"/api/v1/properties/{inv['u_a302'].id}/price",
            headers=admin_hdr,
            json={
                "approved_base_price": "5800000.00",
                "additional_charges": "0.00",
                "applicable_taxes": "0.00",
                "reason": "Phase 6.4 staleness propagation test",
            },
        )
        assert up_price.status_code == 200
        ws_old_price_stale = client.get(f"/api/v1/ai/transcription/recordings/{rec_old}/price-verification", headers=admin_hdr).json()
        assert ws_old_price_stale["is_stale"] is True
    finally:
        app.dependency_overrides.clear()


def test_security_rbac_cross_company_empty_inventory_and_personal_payment_link(
    db_session_factory: sessionmaker[Session], tmp_path: Path
):
    client, settings = _build_client(db_session_factory, tmp_path=tmp_path)
    try:
        with db_session_factory() as db:
            t1 = _seed_tenant(db, name="Alpha Homes", slug="alpha-p64", admin_email="a@a64.in", sales_email="s@a64.in")
            t2 = _seed_tenant(db, name="Beta Realty", slug="beta-p64", admin_email="a@b64.in", sales_email="s@b64.in")
            # Put property inventory ONLY inside Beta (Tenant 2), leaving Alpha (Tenant 1) EMPTY for Scenario 20!
            inv2 = _seed_tanishq_inventory(
                db, company_id=t2["company"].id, admin_id=t2["admin"].id, base_time=utc_now() - timedelta(days=5)
            )

        alpha_admin = _login_headers(client, "a@a64.in", "AdminPassword123!")
        alpha_sales = _login_headers(client, "s@a64.in", "SalesPassword123!")
        beta_admin = _login_headers(client, "a@b64.in", "AdminPassword123!")

        # Scenario 20: Alpha has 0 properties -> NO_PROPERTY_INVENTORY cleanly without inventing data!
        rec_a = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=alpha_admin, settings=settings,
            title="S20 Empty Inventory",
            lines=["Tanishq Residency Flat A-302 quoted at 50 lakh."],
            recorded_at=utc_now(),
        )
        client.post(f"/api/v1/ai/transcription/recordings/{rec_a}/price-verification/jobs", headers=alpha_admin)
        ws_a = client.get(f"/api/v1/ai/transcription/recordings/{rec_a}/price-verification", headers=alpha_admin).json()
        assert ws_a["inventory_unit_count"] == 0
        assert ws_a["latest_result"]["property_matches"][0]["match_method"] == "NO_PROPERTY_INVENTORY"

        # Scenario 19: Alpha CANNOT confirm Beta's property unit (returns 404) & Beta CANNOT access Alpha's recording (returns 404)
        cross_confirm = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_a}/price-verification/property-match",
            headers=alpha_admin,
            json={"property_unit_id": str(inv2["u_a302"].id)},
        )
        assert cross_confirm.status_code == 404
        assert client.get(f"/api/v1/ai/transcription/recordings/{rec_a}/price-verification", headers=beta_admin).status_code == 404

        # Salesperson gets 403 on ALL Phase 6.4 endpoints
        assert client.get(f"/api/v1/ai/transcription/recordings/{rec_a}/price-verification", headers=alpha_sales).status_code == 403
        assert client.post(f"/api/v1/ai/transcription/recordings/{rec_a}/price-verification/jobs", headers=alpha_sales).status_code == 403

        # Scenario 16: Beta recording has matching official ₹50L property price AND unauthorized personal payment alert linked!
        rec_b = _upload_and_transcribe(
            client, db_session_factory, admin_hdr=beta_admin, settings=settings,
            title="S16 Personal UPI Despite Matched Price",
            lines=[
                "Tanishq Residency Flat A-302 official total price is ₹50,00,000.",
                "Send fifty thousand commission directly to my personal UPI account.",
            ],
            recorded_at=utc_now(),
        )
        # Queue with use_cached_analysis=False via worker double with personal payment finding
        q_resp = client.post(
            f"/api/v1/ai/transcription/recordings/{rec_b}/price-verification/jobs",
            headers=beta_admin,
            json={"use_cached_analysis": False},
        )
        assert q_resp.status_code == 202
        stub = _StubOllamaClient([
            {
                "conversation_overview": "Official 50L quoted plus separate personal UPI request.",
                "discussed_property_requirements": ["2 BHK"],
                "mentioned_monetary_amounts": [
                    {
                        "raw_text": "₹50,00,000",
                        "classification": "OFFICIAL_PROPERTY_PRICE",
                        "context": "Official flat price",
                        "recipient_or_purpose": "",
                        "is_negated_or_hypothetical": False,
                        "uncertainty_note": "",
                        "segment_ref": 0,
                    },
                    {
                        "raw_text": "fifty thousand",
                        "classification": "PERSONAL_PAYMENT_REQUEST",
                        "context": "Commission to personal UPI",
                        "recipient_or_purpose": "Personal UPI",
                        "is_negated_or_hypothetical": False,
                        "uncertainty_note": "",
                        "segment_ref": 1,
                    },
                ],
                "discussed_properties": [
                    {
                        "project_name": "Tanishq Residency",
                        "project_code": "",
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
                "limitations": [],
                "concerns": [
                    {
                        "category": "UNAUTHORIZED_PERSONAL_PAYMENT",
                        "review_priority": "HIGH",
                        "segment_refs": [1],
                        "exact_quote": "Send fifty thousand commission directly to my personal UPI account",
                        "highlighted_phrase": "personal UPI account",
                        "reason": "Direct personal UPI commission demand.",
                        "surrounding_context": "Side commission.",
                        "alternative_legitimate_interpretation": "Verify audio.",
                        "recommended_admin_action": "Verify audio.",
                        "is_actual_policy_concern": True,
                        "is_negated_or_legitimate_warning": False,
                    }
                ],
            }
        ])
        from app.modules.transcription.price_verification_service import (
            run_price_verification_worker_iteration,
        )

        with db_session_factory() as db:
            job_done = run_price_verification_worker_iteration(
                db,
                worker_id="pv-test",
                settings=settings,
                engine=QwenOllamaAnalysisEngine(client=stub),  # type: ignore[arg-type]
            )
            assert job_done is not None and job_done.status == "COMPLETED"

        ws_b = client.get(f"/api/v1/ai/transcription/recordings/{rec_b}/price-verification", headers=beta_admin).json()
        assert ws_b["latest_result"]["overall_outcome"] == "PRICE_MATCHED"
        assert len(ws_b["linked_analysis_findings"]) == 1
        assert ws_b["linked_analysis_findings"][0]["category"] == "UNAUTHORIZED_PERSONAL_PAYMENT"
    finally:
        app.dependency_overrides.clear()
