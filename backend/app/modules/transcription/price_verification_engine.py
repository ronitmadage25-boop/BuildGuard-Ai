"""Phase 6.4 Deterministic Company-Scoped Property Matching, Historical Price Lookup & Variance Engine."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.modules.bookings.models import Booking
from app.modules.calling.models import BusinessCall
from app.modules.crm.models import Customer, Lead
from app.modules.inventory.models import (
    Project,
    ProjectFloor,
    ProjectWing,
    PropertyPriceHistory,
    PropertyUnit,
)
from app.modules.transcription.currency_normalizer import (
    format_inr_indian_grouping,
    normalize_indian_currency_text,
    normalize_property_config,
)
from app.modules.transcription.models import AudioRecording
from app.modules.transcription.transcript_quality import AnalysisInputSegment

VERIFICATION_OUTCOMES = (
    "PRICE_MATCHED",
    "POTENTIAL_OVERQUOTE",
    "POTENTIAL_UNAUTHORIZED_DISCOUNT",
    "UNVERIFIED_ADDITIONAL_CHARGE",
    "AMBIGUOUS_PROPERTY",
    "INSUFFICIENT_PRICE_EVIDENCE",
    "HISTORICAL_PRICE_UNAVAILABLE",
    "NON_COMPARABLE_AMOUNTS",
    "NEEDS_ADMIN_VERIFICATION",
)

PROPERTY_MATCH_STATUSES = (
    "EXACT_MATCH",
    "ADMIN_VERIFIED_MATCH",
    "MULTIPLE_CANDIDATES",
    "NO_MATCH",
    "INSUFFICIENT_INFORMATION",
)

COMPARABLE_QUOTE_CLASSES = {
    "SALESPERSON_QUOTED_PRICE",
    "FINAL_AGREED_DEAL_VALUE",
    "NEGOTIATED_OFFER",
    "OFFICIAL_PROPERTY_PRICE",
}

NON_COMPARABLE_SKIP_CLASSES = {
    "CUSTOMER_BUDGET",
    "HYPOTHETICAL_PRICE",
    "HISTORICAL_PRICE",
    "OTHER_PROPERTY_PRICE",
    "QUOTED_THIRD_PARTY_STATEMENT",
    "BOOKING_TOKEN",
    "INSTALLMENT",
}

_UNIT_CODE_RE = re.compile(
    r"\b(?:flat|unit|apartment|apt|no\.?)?\s*([A-Za-z]\s*[-]?\s*\d{2,4}|\d{3,4})\b",
    re.IGNORECASE,
)
_WING_RE = re.compile(
    r"\b(?:wing|tower|building)\s*[-:]?\s*([A-Za-z0-9]{1,8})\b|"
    r"\b([A-Za-z])\s+(?:wing|tower)\b",
    re.IGNORECASE,
)
_BHK_RE = re.compile(r"\b(\d\s*[-]?\s*(?:bhk|rk))\b", re.IGNORECASE)
_BOOKING_REF_RE = re.compile(r"\b(BG-\d{8}-[A-Z0-9]{4,10})\b", re.IGNORECASE)
_EXTRA_CHARGE_HINT_RE = re.compile(
    r"\b(parking|car\s+park|clubhouse|club|stamp\s+duty|registration|gst|tax|taxes|maintenance|"
    r"extra\s+charge|additional\s+charge|development\s+charge)\b|पार्किंग|रजिस्ट्रेशन|मेंटीनेन्स|मेंटेनेंस",
    re.IGNORECASE,
)
_TAX_INCLUSIVE_HINT_RE = re.compile(
    r"\b(all\s+inclusive|including\s+(?:gst|tax|taxes|stamp\s+duty|registration)|stamp\s+duty\s+and\s+registration)\b",
    re.IGNORECASE,
)


def _norm_token(value: str | None) -> str:
    return re.sub(r"[^a-z0-9\u0900-\u097f]+", "", (value or "").lower())


def _norm_spaces(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


@dataclass(frozen=True)
class UnitCatalogEntry:
    unit: PropertyUnit
    project: Project
    wing: ProjectWing
    floor: ProjectFloor
    price_history: list[PropertyPriceHistory]


@dataclass(frozen=True)
class DiscussedPropertySpec:
    project_name: str | None = None
    project_code: str | None = None
    wing_or_tower: str | None = None
    floor_number: str | None = None
    flat_or_unit_number: str | None = None
    property_configuration: str | None = None
    carpet_area_sqft: str | None = None
    exact_quote: str | None = None
    segment_refs: list[int] = field(default_factory=list)


@dataclass(frozen=True)
class PropertyMatchEvaluation:
    descriptor: DiscussedPropertySpec
    match_status: str  # EXACT_MATCH | ADMIN_VERIFIED_MATCH | MULTIPLE_CANDIDATES | NO_MATCH | INSUFFICIENT_INFORMATION
    match_method: str
    matched_unit: UnitCatalogEntry | None
    candidate_units: list[dict[str, Any]] = field(default_factory=list)
    matching_evidence: list[str] = field(default_factory=list)
    is_admin_confirmed: bool = False
    inventory_available: bool = True


@dataclass(frozen=True)
class HistoricalPriceSnapshot:
    status: str  # RESOLVED | HISTORICAL_PRICE_UNAVAILABLE | UNVERIFIED_DATE_SINGLE_VERSION
    pricing_history_id: uuid.UUID | None
    pricing_version: int | None
    effective_at: datetime | None
    comparison_date_used: datetime | None
    comparison_date_source: str  # ADMIN_OVERRIDE | RECORDED_AT | BUSINESS_CALL_INITIATED_AT | UNVERIFIED_SINGLE_V1 | MISSING
    approved_base_price: Decimal | None
    verified_additional_charges: Decimal | None
    verified_applicable_taxes: Decimal | None
    approved_total_price: Decimal | None
    verified_authorized_discount: Decimal
    expected_deal_value: Decimal | None
    booking_id: uuid.UUID | None = None
    booking_reference: str | None = None
    booking_proposed_price: Decimal | None = None
    booking_variance_amount: Decimal | None = None
    booking_price_exception_authorized: bool = False
    limitation_note: str | None = None


@dataclass(frozen=True)
class NormalizedStatementInput:
    raw_text: str
    classification: str
    context_note: str
    recipient_or_purpose: str | None
    is_negated_or_hypothetical: bool
    is_corrupted_or_uncertain: bool
    uncertainty_reason: str | None
    currency: str
    normalized_amount_inr: Decimal | None
    range_min_inr: Decimal | None
    range_max_inr: Decimal | None
    parsed_unit_scale: str | None
    segment_index: int
    evidence_segment_ids: list[str]
    speaker_label: str
    verified_speaker_role: str | None
    start_seconds: float
    end_seconds: float
    exact_quote: str


@dataclass(frozen=True)
class EvaluatedDiscrepancyData:
    statement: NormalizedStatementInput | None
    property_match: PropertyMatchEvaluation
    price_snapshot: HistoricalPriceSnapshot | None
    outcome: str
    review_priority: str  # LOW | MEDIUM | HIGH
    quoted_amount: Decimal | None
    approved_amount: Decimal | None
    verified_charges: Decimal | None
    verified_taxes: Decimal | None
    verified_discounts: Decimal | None
    expected_deal_value: Decimal | None
    unexplained_difference: Decimal | None
    variance_percentage: Decimal | None
    explanation: str
    legitimate_interpretations: list[str]
    booking_variance_note: str | None = None


def load_company_unit_catalog(
    db: Session, *, company_id: uuid.UUID
) -> list[UnitCatalogEntry]:
    """Load strictly tenant-scoped PropertyUnits along with Project/Wing/Floor/History."""
    projects = {
        p.id: p
        for p in db.scalars(
            select(Project).where(Project.company_id == company_id)
        ).all()
    }
    wings = {
        w.id: w
        for w in db.scalars(
            select(ProjectWing).where(ProjectWing.company_id == company_id)
        ).all()
    }
    floors = {
        f.id: f
        for f in db.scalars(
            select(ProjectFloor).where(ProjectFloor.company_id == company_id)
        ).all()
    }
    units = db.scalars(
        select(PropertyUnit)
        .options(selectinload(PropertyUnit.price_history))
        .where(PropertyUnit.company_id == company_id)
        .order_by(PropertyUnit.unit_number.asc())
    ).all()

    catalog: list[UnitCatalogEntry] = []
    for u in units:
        proj = projects.get(u.project_id)
        wing = wings.get(u.wing_id)
        floor = floors.get(u.floor_id)
        if proj is None or wing is None or floor is None:
            continue
        hist = sorted(u.price_history, key=lambda h: h.pricing_version, reverse=True)
        catalog.append(
            UnitCatalogEntry(
                unit=u,
                project=proj,
                wing=wing,
                floor=floor,
                price_history=hist,
            )
        )
    return catalog


def extract_deterministic_property_clues(
    *,
    segments: list[AnalysisInputSegment],
    catalog: list[UnitCatalogEntry],
    existing_specs: list[dict[str, Any]] | None = None,
) -> list[DiscussedPropertySpec]:
    """Combine AI-extracted property clues with deterministic company-catalog pattern scans."""
    specs: list[DiscussedPropertySpec] = []
    seen_keys: set[tuple[str, str, str]] = set()

    for raw in existing_specs or []:
        p_name = (raw.get("project_name") or "").strip() or None
        p_code = (raw.get("project_code") or "").strip() or None
        wing = (raw.get("wing_or_tower") or "").strip() or None
        floor = (raw.get("floor_number") or "").strip() or None
        unit_no = (raw.get("flat_or_unit_number") or "").strip() or None
        cfg = normalize_property_config(raw.get("property_configuration"))
        area = (raw.get("carpet_area_sqft") or "").strip() or None
        refs = [int(i) for i in (raw.get("segment_refs") or [])]
        if any([p_name, p_code, wing, floor, unit_no, cfg, area]):
            k = (_norm_token(p_name or p_code), _norm_token(unit_no), _norm_token(cfg))
            if k not in seen_keys:
                seen_keys.add(k)
                specs.append(
                    DiscussedPropertySpec(
                        project_name=p_name,
                        project_code=p_code,
                        wing_or_tower=wing,
                        floor_number=floor,
                        flat_or_unit_number=unit_no,
                        property_configuration=cfg,
                        carpet_area_sqft=area,
                        exact_quote=(raw.get("exact_quote") or "").strip() or None,
                        segment_refs=refs,
                    )
                )

    # Scan transcript segments against actual company Project names/codes, Wing codes, Unit numbers & BHK strings
    project_names = [
        (entry.project.name, entry.project.code)
        for entry in catalog
    ]
    unit_numbers = {
        _norm_token(entry.unit.unit_number): entry.unit.unit_number for entry in catalog
    }

    for seg in segments:
        txt = seg.text
        lower = _norm_spaces(txt)
        matched_proj: str | None = None
        for pname, pcode in project_names:
            if pname and _norm_spaces(pname) in lower:
                matched_proj = pname
                break
            if pcode and len(pcode.strip()) >= 3 and re.search(rf"\b{re.escape(pcode.strip())}\b", txt, re.IGNORECASE):
                matched_proj = pname
                break

        matched_unit: str | None = None
        for m in _UNIT_CODE_RE.finditer(txt):
            tok = _norm_token(m.group(1))
            if tok in unit_numbers:
                matched_unit = unit_numbers[tok]
                break
            # Also match bare room numbers if e.g. "A-302" -> "302" only when preceded by flat/unit keyword
            full_phrase = m.group(0).lower()
            if any(k in full_phrase for k in ("flat", "unit", "apt", "apartment")):
                matched_unit = m.group(1).strip().upper()
                break

        m_wing = _WING_RE.search(txt)
        matched_wing = (m_wing.group(1) or m_wing.group(2)).strip().upper() if m_wing else None
        m_bhk = _BHK_RE.search(txt)
        matched_cfg = normalize_property_config(m_bhk.group(1)) if m_bhk else None

        if any([matched_proj, matched_unit, matched_wing, matched_cfg]):
            k = (_norm_token(matched_proj), _norm_token(matched_unit), _norm_token(matched_cfg))
            if k not in seen_keys:
                seen_keys.add(k)
                specs.append(
                    DiscussedPropertySpec(
                        project_name=matched_proj,
                        wing_or_tower=matched_wing,
                        flat_or_unit_number=matched_unit,
                        property_configuration=matched_cfg,
                        exact_quote=txt[:300],
                        segment_refs=[seg.segment_index],
                    )
                )

    if not specs:
        return [DiscussedPropertySpec()]

    # Consolidate fragmented single-field clues if transcript clearly only mentions one flat + one project across consecutive turns
    if len(specs) > 1:
        distinct_units = {_norm_token(s.flat_or_unit_number) for s in specs if s.flat_or_unit_number}
        distinct_projs = {_norm_token(s.project_name or s.project_code) for s in specs if (s.project_name or s.project_code)}
        if len(distinct_units) <= 1 and len(distinct_projs) <= 1:
            merged_refs = sorted({r for s in specs for r in s.segment_refs})
            return [
                DiscussedPropertySpec(
                    project_name=next((s.project_name for s in specs if s.project_name), None),
                    project_code=next((s.project_code for s in specs if s.project_code), None),
                    wing_or_tower=next((s.wing_or_tower for s in specs if s.wing_or_tower), None),
                    floor_number=next((s.floor_number for s in specs if s.floor_number), None),
                    flat_or_unit_number=next((s.flat_or_unit_number for s in specs if s.flat_or_unit_number), None),
                    property_configuration=next((s.property_configuration for s in specs if s.property_configuration), None),
                    carpet_area_sqft=next((s.carpet_area_sqft for s in specs if s.carpet_area_sqft), None),
                    exact_quote=next((s.exact_quote for s in specs if s.exact_quote), None),
                    segment_refs=merged_refs,
                )
            ]

    return specs


def _serialize_candidate(entry: UnitCatalogEntry, *, reason: str) -> dict[str, Any]:
    return {
        "property_unit_id": str(entry.unit.id),
        "project_id": str(entry.project.id),
        "project_name": entry.project.name,
        "project_code": entry.project.code,
        "wing_name": entry.wing.name,
        "wing_code": entry.wing.code,
        "floor_number": entry.floor.floor_number,
        "unit_number": entry.unit.unit_number,
        "property_type": entry.unit.property_type,
        "carpet_area_sqft": str(entry.unit.carpet_area_sqft),
        "approved_base_price": str(entry.unit.approved_base_price),
        "additional_charges": str(entry.unit.additional_charges),
        "applicable_taxes": str(entry.unit.applicable_taxes),
        "approved_total_price": str(entry.unit.approved_total_price),
        "pricing_version": entry.unit.pricing_version,
        "availability_status": entry.unit.availability_status,
        "match_reason": reason,
    }


def match_properties_for_recording(
    db: Session,
    *,
    recording: AudioRecording,
    segments: list[AnalysisInputSegment],
    specs: list[DiscussedPropertySpec],
    admin_confirmed_unit_ids: list[uuid.UUID] | None = None,
) -> list[PropertyMatchEvaluation]:
    """Deterministic company-scoped property matching using exact DB hierarchy & CRM links."""
    catalog = load_company_unit_catalog(db, company_id=recording.company_id)
    if not catalog:
        return [
            PropertyMatchEvaluation(
                descriptor=specs[0] if specs else DiscussedPropertySpec(),
                match_status="NO_MATCH",
                match_method="NO_PROPERTY_INVENTORY",
                matched_unit=None,
                candidate_units=[],
                matching_evidence=[
                    "No property units exist in company inventory. Add property units and approved prices first."
                ],
                inventory_available=False,
            )
        ]

    by_unit_id = {e.unit.id: e for e in catalog}

    # Check explicitly linked CRM/Calling entities (strictly same company!)
    linked_call: BusinessCall | None = None
    if recording.business_call_id is not None:
        linked_call = db.scalar(
            select(BusinessCall).where(
                BusinessCall.id == recording.business_call_id,
                BusinessCall.company_id == recording.company_id,
            )
        )

    customer_leads: list[Lead] = []
    linked_customer: Customer | None = None
    if recording.customer_id is not None:
        linked_customer = db.scalar(
            select(Customer).where(
                Customer.id == recording.customer_id,
                Customer.company_id == recording.company_id,
            )
        )
        customer_leads = list(
            db.scalars(
                select(Lead)
                .where(
                    Lead.customer_id == recording.customer_id,
                    Lead.company_id == recording.company_id,
                )
                .order_by(Lead.updated_at.desc())
            ).all()
        )

    customer_bookings: list[Booking] = []
    if recording.customer_id is not None:
        customer_bookings = list(
            db.scalars(
                select(Booking)
                .where(
                    Booking.customer_id == recording.customer_id,
                    Booking.company_id == recording.company_id,
                    Booking.status.in_(("PENDING_APPROVAL", "APPROVED")),
                )
                .order_by(Booking.requested_at.desc())
            ).all()
        )

    # Check if booking reference spoken verbatim in transcript
    full_text = " ".join(s.text for s in segments)
    spoken_booking_refs = [m.upper() for m in _BOOKING_REF_RE.findall(full_text)]
    spoken_bookings: list[Booking] = []
    if spoken_booking_refs:
        spoken_bookings = list(
            db.scalars(
                select(Booking).where(
                    Booking.company_id == recording.company_id,
                    Booking.booking_reference.in_(spoken_booking_refs),
                )
            ).all()
        )

    # If Administrator explicitly confirmed one or more property_unit_ids, honor those directly
    if admin_confirmed_unit_ids:
        confirmed_evals: list[PropertyMatchEvaluation] = []
        for idx, uid in enumerate(admin_confirmed_unit_ids):
            entry = by_unit_id.get(uid)
            if entry is None:
                continue
            desc = specs[idx] if idx < len(specs) else DiscussedPropertySpec(
                project_name=entry.project.name,
                wing_or_tower=entry.wing.code,
                flat_or_unit_number=entry.unit.unit_number,
                property_configuration=normalize_property_config(entry.unit.property_type),
            )
            confirmed_evals.append(
                PropertyMatchEvaluation(
                    descriptor=desc,
                    match_status="ADMIN_VERIFIED_MATCH",
                    match_method="ADMIN_CONFIRMED",
                    matched_unit=entry,
                    candidate_units=[_serialize_candidate(entry, reason="Confirmed by administrator")],
                    matching_evidence=[
                        f"Administrator verified match to {entry.project.name} · Unit {entry.unit.unit_number}."
                    ],
                    is_admin_confirmed=True,
                )
            )
        if confirmed_evals:
            return confirmed_evals

    results: list[PropertyMatchEvaluation] = []
    for spec in specs:
        has_clue = any(
            [
                spec.project_name,
                spec.project_code,
                spec.wing_or_tower,
                spec.floor_number,
                spec.flat_or_unit_number,
                spec.property_configuration,
            ]
        )

        # Priority 1: Explicitly linked BusinessCall.property_unit_id (when no conflicting flat/project discussed)
        if linked_call and linked_call.property_unit_id in by_unit_id:
            entry = by_unit_id[linked_call.property_unit_id]
            conflicts = False
            if spec.flat_or_unit_number and _norm_token(spec.flat_or_unit_number) != _norm_token(entry.unit.unit_number):
                conflicts = True
            if spec.project_name and _norm_token(spec.project_name) not in _norm_token(entry.project.name):
                conflicts = True
            if not conflicts:
                results.append(
                    PropertyMatchEvaluation(
                        descriptor=spec,
                        match_status="EXACT_MATCH",
                        match_method="LINKED_BUSINESS_CALL_UNIT",
                        matched_unit=entry,
                        candidate_units=[_serialize_candidate(entry, reason="Linked to source business call")],
                        matching_evidence=[
                            f"Matched directly via linked BusinessCall property_unit_id ({entry.project.name} · {entry.unit.unit_number})."
                        ],
                    )
                )
                continue

        # Filter catalog progressively by spoken clues
        pool = list(catalog)
        ev_notes: list[str] = []

        if spec.project_name or spec.project_code:
            pn = _norm_token(spec.project_name)
            pc = _norm_token(spec.project_code)
            proj_filtered = [
                e
                for e in pool
                if (pn and (pn in _norm_token(e.project.name) or _norm_token(e.project.name) in pn))
                or (pc and _norm_token(e.project.code) == pc)
            ]
            if proj_filtered:
                pool = proj_filtered
                ev_notes.append(f"Matched project '{spec.project_name or spec.project_code}'.")
            else:
                results.append(
                    PropertyMatchEvaluation(
                        descriptor=spec,
                        match_status="NO_MATCH",
                        match_method="PROJECT_NOT_FOUND",
                        matched_unit=None,
                        candidate_units=[],
                        matching_evidence=[
                            f"Discussed project '{spec.project_name or spec.project_code}' did not match any project in company inventory."
                        ],
                    )
                )
                continue

        if spec.wing_or_tower:
            wn = _norm_token(spec.wing_or_tower)
            wing_filtered = [
                e
                for e in pool
                if wn in (_norm_token(e.wing.code), _norm_token(e.wing.name))
                or f"wing{wn}" == _norm_token(e.wing.name)
            ]
            if wing_filtered:
                pool = wing_filtered
                ev_notes.append(f"Matched wing '{spec.wing_or_tower}'.")

        if spec.floor_number:
            fn_digits = re.sub(r"\D+", "", spec.floor_number)
            if fn_digits:
                floor_filtered = [e for e in pool if str(e.floor.floor_number) == fn_digits]
                if floor_filtered:
                    pool = floor_filtered
                    ev_notes.append(f"Matched floor {fn_digits}.")

        # Priority 2 & 3: Exact unit_number match within pool
        if spec.flat_or_unit_number:
            un = _norm_token(spec.flat_or_unit_number)
            exact_units = [
                e
                for e in pool
                if _norm_token(e.unit.unit_number) == un
                or _norm_token(e.unit.unit_number).endswith(un)
            ]
            if len(exact_units) == 1:
                entry = exact_units[0]
                ev_notes.append(f"Exact unit match '{entry.unit.unit_number}'.")
                results.append(
                    PropertyMatchEvaluation(
                        descriptor=spec,
                        match_status="EXACT_MATCH",
                        match_method=(
                            "EXACT_PROJECT_WING_FLOOR_UNIT"
                            if (spec.project_name or spec.project_code) and (spec.wing_or_tower or spec.floor_number)
                            else "EXACT_PROJECT_AND_UNIT"
                            if (spec.project_name or spec.project_code)
                            else "UNIQUE_UNIT_NUMBER_IN_COMPANY"
                        ),
                        matched_unit=entry,
                        candidate_units=[_serialize_candidate(entry, reason="; ".join(ev_notes))],
                        matching_evidence=ev_notes,
                    )
                )
                continue
            elif len(exact_units) > 1:
                results.append(
                    PropertyMatchEvaluation(
                        descriptor=spec,
                        match_status="MULTIPLE_CANDIDATES",
                        match_method="AMBIGUOUS_UNIT_ACROSS_PROJECTS",
                        matched_unit=None,
                        candidate_units=[
                            _serialize_candidate(e, reason="Matching unit number across multiple projects/wings")
                            for e in exact_units[:12]
                        ],
                        matching_evidence=[
                            f"Multiple company units match '{spec.flat_or_unit_number}'; administrator confirmation required."
                        ],
                    )
                )
                continue
            else:
                results.append(
                    PropertyMatchEvaluation(
                        descriptor=spec,
                        match_status="NO_MATCH",
                        match_method="UNIT_NUMBER_NOT_FOUND",
                        matched_unit=None,
                        candidate_units=[
                            _serialize_candidate(e, reason="Available unit in matched project")
                            for e in pool[:8]
                        ],
                        matching_evidence=[
                            f"Discussed flat/unit '{spec.flat_or_unit_number}' not found in matched project."
                        ],
                    )
                )
                continue

        # Priority 4: Booking reference spoken or linked on customer when no conflicting unit spoken
        if spoken_bookings:
            bk_units = [by_unit_id[b.property_unit_id] for b in spoken_bookings if b.property_unit_id in by_unit_id]
            if len(bk_units) == 1:
                entry = bk_units[0]
                results.append(
                    PropertyMatchEvaluation(
                        descriptor=spec,
                        match_status="EXACT_MATCH",
                        match_method="SPOKEN_BOOKING_REFERENCE",
                        matched_unit=entry,
                        candidate_units=[_serialize_candidate(entry, reason=f"Booking reference {spoken_bookings[0].booking_reference}")],
                        matching_evidence=[f"Matched via booking reference {spoken_bookings[0].booking_reference}."],
                    )
                )
                continue

        # Priority 5 & 6: Configuration + Contextual Customer/Lead Interest
        if spec.property_configuration:
            cfg_norm = normalize_property_config(spec.property_configuration)
            cfg_filtered = [
                e
                for e in pool
                if normalize_property_config(e.unit.property_type) == cfg_norm
            ]
            if cfg_filtered:
                pool = cfg_filtered
                ev_notes.append(f"Filtered by configuration {cfg_norm}.")
            else:
                results.append(
                    PropertyMatchEvaluation(
                        descriptor=spec,
                        match_status="NO_MATCH",
                        match_method="CONFIGURATION_NOT_FOUND",
                        matched_unit=None,
                        candidate_units=[],
                        matching_evidence=[f"No {cfg_norm} units matched inside candidate project scope."],
                    )
                )
                continue

        # Rank any CRM lead interested unit / booking at top WITHOUT falsely pretending lead interest proves flat identity!
        interested_unit_ids = {
            ld.interested_unit_id for ld in customer_leads if ld.interested_unit_id is not None
        } | {bk.property_unit_id for bk in customer_bookings}

        if len(pool) == 1 and has_clue:
            entry = pool[0]
            # If only generic "2 BHK" was said without unit number, require confirmation only if ambiguous;
            # single matching unit in project+config can match cleanly while noting method
            method = (
                "PROJECT_AND_CONFIG_SINGLE_UNIT"
                if (spec.project_name or spec.project_code) and spec.property_configuration
                else "SINGLE_CANDIDATE_CONFIG_MATCH"
            )
            results.append(
                PropertyMatchEvaluation(
                    descriptor=spec,
                    match_status="EXACT_MATCH" if method == "PROJECT_AND_CONFIG_SINGLE_UNIT" else "MULTIPLE_CANDIDATES",
                    match_method=method,
                    matched_unit=entry if method == "PROJECT_AND_CONFIG_SINGLE_UNIT" else None,
                    candidate_units=[_serialize_candidate(entry, reason="; ".join(ev_notes) or "Only matching unit")],
                    matching_evidence=ev_notes + [
                        f"Matched single {entry.unit.property_type} unit ({entry.project.name} · {entry.unit.unit_number})."
                    ],
                )
            )
            continue

        if len(pool) > 1 and has_clue:
            ordered = sorted(
                pool,
                key=lambda e: (0 if e.unit.id in interested_unit_ids else 1, e.project.name, e.unit.unit_number),
            )
            cands = [
                _serialize_candidate(
                    e,
                    reason=(
                        "Contextual CRM Lead/Booking interest + attributes"
                        if e.unit.id in interested_unit_ids
                        else "; ".join(ev_notes) or "Matching configuration"
                    ),
                )
                for e in ordered[:15]
            ]
            results.append(
                PropertyMatchEvaluation(
                    descriptor=spec,
                    match_status="MULTIPLE_CANDIDATES",
                    match_method="AMBIGUOUS_ATTRIBUTES_REQUIRES_CONFIRMATION",
                    matched_unit=None,
                    candidate_units=cands,
                    matching_evidence=ev_notes + [
                        f"{len(pool)} matching units exist in inventory. Administrator confirmation required instead of guessing."
                    ],
                )
            )
            continue

        # No spoken property clue at all -> inspect contextual Lead/Booking/Customer info strictly as candidates!
        contextual_cands: list[UnitCatalogEntry] = [
            by_unit_id[uid] for uid in interested_unit_ids if uid in by_unit_id
        ]
        if contextual_cands:
            results.append(
                PropertyMatchEvaluation(
                    descriptor=spec,
                    match_status="MULTIPLE_CANDIDATES",
                    match_method="CONTEXTUAL_LEAD_OR_BOOKING_INTEREST",
                    matched_unit=None,
                    candidate_units=[
                        _serialize_candidate(e, reason="Contextual Lead/Booking record only (not explicitly spoken in call)")
                        for e in contextual_cands[:10]
                    ],
                    matching_evidence=[
                        "Transcript did not identify a specific flat number; showing linked customer lead/booking unit(s) as context for administrator confirmation."
                    ],
                )
            )
            continue

        pref_cfg = (
            normalize_property_config(linked_customer.preferred_property_type)
            if linked_customer and linked_customer.preferred_property_type
            else None
        )
        fallback_cands = [
            e
            for e in catalog
            if not pref_cfg or normalize_property_config(e.unit.property_type) == pref_cfg
        ][:10]
        results.append(
            PropertyMatchEvaluation(
                descriptor=spec,
                match_status="INSUFFICIENT_INFORMATION",
                match_method="NO_PROPERTY_CLUES_IN_TRANSCRIPT",
                matched_unit=None,
                candidate_units=[
                    _serialize_candidate(e, reason="Company inventory unit for manual selection")
                    for e in fallback_cands
                ],
                matching_evidence=[
                    "Conversation did not specify project name, unit number, or configuration. Select a property manually to verify prices."
                ],
            )
        )

    return results


def resolve_historical_pricing(
    db: Session,
    *,
    entry: UnitCatalogEntry,
    recording: AudioRecording,
    linked_call: BusinessCall | None,
    comparison_date_override: datetime | None = None,
) -> HistoricalPriceSnapshot:
    """Retrieve exact historical approved price version at conversation timestamp without guessing."""
    comparison_date: datetime | None = None
    date_source = "MISSING"

    if comparison_date_override is not None:
        comparison_date = comparison_date_override
        date_source = "ADMIN_OVERRIDE"
    elif recording.recorded_at is not None:
        comparison_date = recording.recorded_at
        date_source = "RECORDED_AT"
    elif linked_call is not None and linked_call.initiated_at is not None:
        comparison_date = linked_call.initiated_at
        date_source = "BUSINESS_CALL_INITIATED_AT"

    history = entry.price_history  # descending pricing_version

    # Resolve any existing Booking on this unit for authorized discount / booking variance consistency
    booking_stmt = select(Booking).where(
        Booking.company_id == recording.company_id,
        Booking.property_unit_id == entry.unit.id,
        Booking.status.in_(("PENDING_APPROVAL", "APPROVED")),
    )
    bookings = list(db.scalars(booking_stmt.order_by(Booking.requested_at.desc())).all())
    linked_booking: Booking | None = None
    if bookings:
        if recording.customer_id:
            linked_booking = next((b for b in bookings if b.customer_id == recording.customer_id), bookings[0])
        else:
            linked_booking = bookings[0]

    auth_discount = Decimal("0.00")
    if (
        linked_booking is not None
        and linked_booking.status == "APPROVED"
        and linked_booking.price_exception_authorized
        and linked_booking.price_variance_amount < Decimal("0.00")
    ):
        auth_discount = abs(linked_booking.price_variance_amount).quantize(Decimal("0.01"))

    if not history:
        return HistoricalPriceSnapshot(
            status="HISTORICAL_PRICE_UNAVAILABLE",
            pricing_history_id=None,
            pricing_version=None,
            effective_at=None,
            comparison_date_used=comparison_date,
            comparison_date_source=date_source,
            approved_base_price=None,
            verified_additional_charges=None,
            verified_applicable_taxes=None,
            approved_total_price=None,
            verified_authorized_discount=auth_discount,
            expected_deal_value=None,
            booking_id=linked_booking.id if linked_booking else None,
            booking_reference=linked_booking.booking_reference if linked_booking else None,
            booking_proposed_price=linked_booking.proposed_price if linked_booking else None,
            booking_variance_amount=linked_booking.price_variance_amount if linked_booking else None,
            booking_price_exception_authorized=bool(linked_booking.price_exception_authorized) if linked_booking else False,
            limitation_note="Unit has no immutable pricing ledger entries in PropertyPriceHistory.",
        )

    matched_hist: PropertyPriceHistory | None = None
    status = "RESOLVED"
    limitation: str | None = None

    if comparison_date is not None:
        for h in history:
            if h.created_at <= comparison_date:
                matched_hist = h
                break
        if matched_hist is None:
            return HistoricalPriceSnapshot(
                status="HISTORICAL_PRICE_UNAVAILABLE",
                pricing_history_id=None,
                pricing_version=None,
                effective_at=None,
                comparison_date_used=comparison_date,
                comparison_date_source=date_source,
                approved_base_price=None,
                verified_additional_charges=None,
                verified_applicable_taxes=None,
                approved_total_price=None,
                verified_authorized_discount=auth_discount,
                expected_deal_value=None,
                booking_id=linked_booking.id if linked_booking else None,
                booking_reference=linked_booking.booking_reference if linked_booking else None,
                booking_proposed_price=linked_booking.proposed_price if linked_booking else None,
                booking_variance_amount=linked_booking.price_variance_amount if linked_booking else None,
                booking_price_exception_authorized=bool(linked_booking.price_exception_authorized) if linked_booking else False,
                limitation_note=(
                    f"Conversation date ({comparison_date.isoformat()}) precedes the earliest recorded ledger version v{history[-1].pricing_version} ({history[-1].created_at.isoformat()}). Historical price cannot be verified."
                ),
            )
    else:
        # Unverified conversation date: NEVER silently substitute newest price when multiple price revisions exist!
        if len(history) > 1:
            return HistoricalPriceSnapshot(
                status="HISTORICAL_PRICE_UNAVAILABLE",
                pricing_history_id=None,
                pricing_version=None,
                effective_at=None,
                comparison_date_used=None,
                comparison_date_source="MISSING",
                approved_base_price=None,
                verified_additional_charges=None,
                verified_applicable_taxes=None,
                approved_total_price=None,
                verified_authorized_discount=auth_discount,
                expected_deal_value=None,
                booking_id=linked_booking.id if linked_booking else None,
                booking_reference=linked_booking.booking_reference if linked_booking else None,
                booking_proposed_price=linked_booking.proposed_price if linked_booking else None,
                booking_variance_amount=linked_booking.price_variance_amount if linked_booking else None,
                booking_price_exception_authorized=bool(linked_booking.price_exception_authorized) if linked_booking else False,
                limitation_note=(
                    f"Recording date is missing and property has {len(history)} historical price versions. Verify recording date to select the applicable ledger version."
                ),
            )
        # Single version v1 exists
        sole_v1 = history[0]
        if sole_v1.created_at > recording.created_at:
            return HistoricalPriceSnapshot(
                status="HISTORICAL_PRICE_UNAVAILABLE",
                pricing_history_id=None,
                pricing_version=None,
                effective_at=None,
                comparison_date_used=None,
                comparison_date_source="MISSING",
                approved_base_price=None,
                verified_additional_charges=None,
                verified_applicable_taxes=None,
                approved_total_price=None,
                verified_authorized_discount=auth_discount,
                expected_deal_value=None,
                booking_id=linked_booking.id if linked_booking else None,
                booking_reference=linked_booking.booking_reference if linked_booking else None,
                booking_proposed_price=linked_booking.proposed_price if linked_booking else None,
                booking_variance_amount=linked_booking.price_variance_amount if linked_booking else None,
                booking_price_exception_authorized=bool(linked_booking.price_exception_authorized) if linked_booking else False,
                limitation_note="Recording uploaded before pricing ledger v1 existed; confirm recording date before comparing.",
            )
        matched_hist = sole_v1
        date_source = "UNVERIFIED_SINGLE_V1"
        comparison_date = recording.created_at
        status = "UNVERIFIED_DATE_SINGLE_VERSION"
        limitation = (
            f"Recording timestamp was omitted; using sole recorded price version v{sole_v1.pricing_version} (created {sole_v1.created_at.strftime('%Y-%m-%d')}). Confirm conversation date if needed."
        )

    base = matched_hist.new_base_price.quantize(Decimal("0.01"))
    charges = matched_hist.new_additional_charges.quantize(Decimal("0.01"))
    taxes = matched_hist.new_applicable_taxes.quantize(Decimal("0.01"))
    total_approved = matched_hist.new_total_price.quantize(Decimal("0.01"))
    expected = (base + charges + taxes - auth_discount).quantize(Decimal("0.01"))
    if expected < Decimal("0.00"):
        expected = Decimal("0.00")

    return HistoricalPriceSnapshot(
        status=status,
        pricing_history_id=matched_hist.id,
        pricing_version=matched_hist.pricing_version,
        effective_at=matched_hist.created_at,
        comparison_date_used=comparison_date,
        comparison_date_source=date_source,
        approved_base_price=base,
        verified_additional_charges=charges,
        verified_applicable_taxes=taxes,
        approved_total_price=total_approved,
        verified_authorized_discount=auth_discount,
        expected_deal_value=expected,
        booking_id=linked_booking.id if linked_booking else None,
        booking_reference=linked_booking.booking_reference if linked_booking else None,
        booking_proposed_price=linked_booking.proposed_price if linked_booking else None,
        booking_variance_amount=linked_booking.price_variance_amount if linked_booking else None,
        booking_price_exception_authorized=bool(linked_booking.price_exception_authorized) if linked_booking else False,
        limitation_note=limitation,
    )


def evaluate_price_comparisons(
    *,
    statements: list[NormalizedStatementInput],
    property_matches: list[PropertyMatchEvaluation],
    snapshots_by_match_idx: dict[int, HistoricalPriceSnapshot],
    segments: list[AnalysisInputSegment],
    variance_threshold_percent: Decimal = Decimal("0.50"),
) -> list[EvaluatedDiscrepancyData]:
    """Perform pure-Python exact Decimal monetary comparisons and assign outcomes cleanly."""
    seg_by_idx = {s.segment_index: s for s in segments}
    extra_charge_in_conversation = any(
        _EXTRA_CHARGE_HINT_RE.search(s.text) or st.classification == "LEGITIMATE_ADDITIONAL_CHARGE"
        for s in segments
        for st in statements[:1]
    ) or any(
        st.classification in ("LEGITIMATE_ADDITIONAL_CHARGE", "UNOFFICIAL_ADDITIONAL_PAYMENT")
        for st in statements
    )
    tax_inclusive_hint = any(_TAX_INCLUSIVE_HINT_RE.search(s.text) for s in segments)

    findings: list[EvaluatedDiscrepancyData] = []
    primary_match = property_matches[0]
    primary_snap = snapshots_by_match_idx.get(0)

    # Check if inventory is completely empty or property unresolved before per-statement math
    comparable_statements = [
        st
        for st in statements
        if st.classification in COMPARABLE_QUOTE_CLASSES
        and not st.is_negated_or_hypothetical
    ]
    uncertain_only = [
        st
        for st in statements
        if st.classification in COMPARABLE_QUOTE_CLASSES
        and st.is_corrupted_or_uncertain
        and st.normalized_amount_inr is None
        and not st.is_negated_or_hypothetical
    ]
    personal_or_unofficial = [
        st
        for st in statements
        if st.classification in ("PERSONAL_PAYMENT_REQUEST", "UNOFFICIAL_ADDITIONAL_PAYMENT")
        and not st.is_negated_or_hypothetical
    ]

    if not primary_match.inventory_available:
        findings.append(
            EvaluatedDiscrepancyData(
                statement=comparable_statements[0] if comparable_statements else None,
                property_match=primary_match,
                price_snapshot=None,
                outcome="AMBIGUOUS_PROPERTY",
                review_priority="MEDIUM",
                quoted_amount=comparable_statements[0].normalized_amount_inr if comparable_statements else None,
                approved_amount=None,
                verified_charges=None,
                verified_taxes=None,
                verified_discounts=None,
                expected_deal_value=None,
                unexplained_difference=None,
                variance_percentage=None,
                explanation="No property inventory is available for price verification. Add property units and approved prices first.",
                legitimate_interpretations=["Company property units have not been configured in Property Inventory yet."],
            )
        )
        return findings

    if not comparable_statements:
        # Handle Scenario 6 (Customer budget ₹60L only) & Scenario 16 (Personal payment only) & empty quotes
        has_budget = any(st.classification == "CUSTOMER_BUDGET" for st in statements)
        outcome = "INSUFFICIENT_PRICE_EVIDENCE"
        expl = "No authoritative salesperson property quotation or final deal figure was identified for ledger comparison."
        if has_budget:
            expl = "Only customer budget/inquiry amounts were spoken; customer budgets are not compared as salesperson quotations."
        findings.append(
            EvaluatedDiscrepancyData(
                statement=statements[0] if statements else None,
                property_match=primary_match,
                price_snapshot=primary_snap,
                outcome=outcome,
                review_priority="HIGH" if personal_or_unofficial else "LOW",
                quoted_amount=None,
                approved_amount=primary_snap.approved_base_price if primary_snap else None,
                verified_charges=primary_snap.verified_additional_charges if primary_snap else None,
                verified_taxes=primary_snap.verified_applicable_taxes if primary_snap else None,
                verified_discounts=primary_snap.verified_authorized_discount if primary_snap else None,
                expected_deal_value=primary_snap.expected_deal_value if primary_snap else None,
                unexplained_difference=None,
                variance_percentage=None,
                explanation=expl,
                legitimate_interpretations=[
                    "Salesperson may have discussed pricing only verbally on another call or awaits official quote sheet."
                ],
            )
        )
        return findings

    # Match each comparable statement to the best property_match by segment overlap (supports multi-property calls!)
    for st in comparable_statements:
        match_idx = 0
        for idx, pm in enumerate(property_matches):
            if pm.descriptor.segment_refs and st.segment_index in pm.descriptor.segment_refs:
                match_idx = idx
                break
            if len(property_matches) > 1 and pm.descriptor.segment_refs:
                nearest = min(abs(st.segment_index - r) for r in pm.descriptor.segment_refs)
                best_nearest = min(
                    abs(st.segment_index - r)
                    for r in (property_matches[match_idx].descriptor.segment_refs or [0])
                )
                if nearest < best_nearest:
                    match_idx = idx

        pm = property_matches[match_idx]
        snap = snapshots_by_match_idx.get(match_idx)

        if st.is_corrupted_or_uncertain or st.normalized_amount_inr is None:
            findings.append(
                EvaluatedDiscrepancyData(
                    statement=st,
                    property_match=pm,
                    price_snapshot=snap,
                    outcome="NEEDS_ADMIN_VERIFICATION",
                    review_priority="MEDIUM",
                    quoted_amount=None,
                    approved_amount=snap.approved_base_price if snap else None,
                    verified_charges=snap.verified_additional_charges if snap else None,
                    verified_taxes=snap.verified_applicable_taxes if snap else None,
                    verified_discounts=snap.verified_authorized_discount if snap else None,
                    expected_deal_value=snap.expected_deal_value if snap else None,
                    unexplained_difference=None,
                    variance_percentage=None,
                    explanation=(
                        f"Quoted amount '{st.raw_text}' lacks clear units or scale ({st.uncertainty_reason or 'ambiguous'}). "
                        "Play audio and confirm exact amount before comparing."
                    ),
                    legitimate_interpretations=[
                        "Automatic speech recognition may have truncated units such as lakh or crore."
                    ],
                )
            )
            continue

        if pm.matched_unit is None or pm.match_status in ("MULTIPLE_CANDIDATES", "NO_MATCH", "INSUFFICIENT_INFORMATION"):
            findings.append(
                EvaluatedDiscrepancyData(
                    statement=st,
                    property_match=pm,
                    price_snapshot=None,
                    outcome="AMBIGUOUS_PROPERTY",
                    review_priority="MEDIUM",
                    quoted_amount=st.normalized_amount_inr,
                    approved_amount=None,
                    verified_charges=None,
                    verified_taxes=None,
                    verified_discounts=None,
                    expected_deal_value=None,
                    unexplained_difference=None,
                    variance_percentage=None,
                    explanation=(
                        f"Quoted {format_inr_indian_grouping(st.normalized_amount_inr)} ('{st.raw_text}'), "
                        f"but exact property unit could not be unambiguously matched ({pm.match_status}). Confirm target unit below."
                    ),
                    legitimate_interpretations=[
                        "Caller and salesperson discussed a configuration or project with multiple candidate flats."
                    ],
                )
            )
            continue

        if snap is None or snap.status == "HISTORICAL_PRICE_UNAVAILABLE" or snap.expected_deal_value is None or snap.expected_deal_value <= Decimal("0.00"):
            findings.append(
                EvaluatedDiscrepancyData(
                    statement=st,
                    property_match=pm,
                    price_snapshot=snap,
                    outcome="HISTORICAL_PRICE_UNAVAILABLE",
                    review_priority="MEDIUM",
                    quoted_amount=st.normalized_amount_inr,
                    approved_amount=None,
                    verified_charges=None,
                    verified_taxes=None,
                    verified_discounts=snap.verified_authorized_discount if snap else Decimal("0.00"),
                    expected_deal_value=None,
                    unexplained_difference=None,
                    variance_percentage=None,
                    explanation=(
                        snap.limitation_note
                        if snap and snap.limitation_note
                        else "Applicable historical approved pricing version could not be determined safely."
                    ),
                    legitimate_interpretations=[
                        "Verify exact recording date so the historical approved price version can be resolved."
                    ],
                )
            )
            continue

        quoted = st.normalized_amount_inr.quantize(Decimal("0.01"))
        expected = snap.expected_deal_value
        diff = (quoted - expected).quantize(Decimal("0.01"))
        pct = ((diff / expected) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        booking_note: str | None = None
        if snap.booking_id is not None and snap.booking_proposed_price is not None:
            booking_diff = (quoted - snap.booking_proposed_price).quantize(Decimal("0.01"))
            if abs(booking_diff) <= Decimal("1.00"):
                booking_note = (
                    f"Matches booking {snap.booking_reference} proposed price ({format_inr_indian_grouping(snap.booking_proposed_price)}, "
                    f"authorized_exception={snap.booking_price_exception_authorized})."
                )
            else:
                booking_note = (
                    f"Differs from booking {snap.booking_reference} proposed price ({format_inr_indian_grouping(snap.booking_proposed_price)}) "
                    f"by {format_inr_indian_grouping(booking_diff)}."
                )

        seg_txt = seg_by_idx[st.segment_index].text if st.segment_index in seg_by_idx else st.exact_quote
        is_seg_tax_inclusive = bool(_TAX_INCLUSIVE_HINT_RE.search(seg_txt)) or tax_inclusive_hint
        has_extra_charge_context = bool(_EXTRA_CHARGE_HINT_RE.search(seg_txt)) or extra_charge_in_conversation

        if abs(pct) <= variance_threshold_percent:
            outcome = "PRICE_MATCHED"
            prio = "LOW"
            expl = (
                f"Quoted {format_inr_indian_grouping(quoted)} matches expected approved value "
                f"{format_inr_indian_grouping(expected)} for {pm.matched_unit.project.name} · Unit {pm.matched_unit.unit.unit_number} (v{snap.pricing_version})."
            )
            legit = ["Pricing aligns with the builder-approved ledger."]
        elif diff > Decimal("0.00"):
            if is_seg_tax_inclusive and (snap.verified_applicable_taxes or Decimal("0.00")) == Decimal("0.00"):
                outcome = "NON_COMPARABLE_AMOUNTS"
                prio = "MEDIUM"
                expl = (
                    f"Quoted {format_inr_indian_grouping(quoted)} references all-inclusive statutory taxes/registration, "
                    f"while ledger v{snap.pricing_version} lists applicable_taxes as ₹0. Verify itemized breakup."
                )
                legit = [
                    "Government stamp duty, registration, or GST may be bundled in the verbal estimate without separate ledger tax entry."
                ]
            elif has_extra_charge_context and (snap.verified_additional_charges or Decimal("0.00")) == Decimal("0.00"):
                outcome = "UNVERIFIED_ADDITIONAL_CHARGE"
                prio = "HIGH" if abs(pct) >= Decimal("5.00") or diff >= Decimal("200000") else "MEDIUM"
                expl = (
                    f"Quoted {format_inr_indian_grouping(quoted)} exceeds ledger expected value "
                    f"{format_inr_indian_grouping(expected)} by {format_inr_indian_grouping(diff)} ({pct}%). "
                    "Conversation cites an additional charge (e.g., parking/fee) not recorded in DB additional_charges (₹0)."
                )
                legit = [
                    "Builder may permit an optional amenity/parking add-on that has not been added to this unit's pricing ledger."
                ]
            else:
                outcome = "POTENTIAL_OVERQUOTE"
                prio = "HIGH" if abs(pct) >= Decimal("5.00") or diff >= Decimal("200000") else "MEDIUM"
                expl = (
                    f"Quoted {format_inr_indian_grouping(quoted)} is {format_inr_indian_grouping(diff)} ({pct}%) above "
                    f"expected approved deal value {format_inr_indian_grouping(expected)} (v{snap.pricing_version}). "
                    "Requires administrator review."
                )
                legit = [
                    "Could reflect an unrecorded optional charge, misunderstanding, or verbal figure requiring audio check."
                ]
        else:
            # diff < 0 -> below expected deal value without authorized booking discount
            outcome = "POTENTIAL_UNAUTHORIZED_DISCOUNT"
            prio = "HIGH" if abs(pct) >= Decimal("5.00") or abs(diff) >= Decimal("200000") else "MEDIUM"
            expl = (
                f"Quoted {format_inr_indian_grouping(quoted)} is {format_inr_indian_grouping(abs(diff))} ({abs(pct)}%) below "
                f"expected approved value {format_inr_indian_grouping(expected)} (v{snap.pricing_version}) without an approved discount/booking exception in PostgreSQL."
            )
            legit = [
                "Management may grant a booking price exception during approval, or quote excluded additional charges/taxes."
            ]

        if snap.limitation_note:
            legit.append(snap.limitation_note)

        findings.append(
            EvaluatedDiscrepancyData(
                statement=st,
                property_match=pm,
                price_snapshot=snap,
                outcome=outcome,
                review_priority=prio,
                quoted_amount=quoted,
                approved_amount=snap.approved_base_price,
                verified_charges=snap.verified_additional_charges,
                verified_taxes=snap.verified_applicable_taxes,
                verified_discounts=snap.verified_authorized_discount,
                expected_deal_value=expected,
                unexplained_difference=diff,
                variance_percentage=pct,
                explanation=expl,
                legitimate_interpretations=legit,
                booking_variance_note=booking_note,
            )
        )

    return findings
