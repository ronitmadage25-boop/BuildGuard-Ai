"""Business calling, office network verification, webhook handling, and recording services."""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import Settings
from app.core.rate_limit import call_rate_limiter
from app.core.storage import get_storage_backend
from app.modules.audit.service import record_audit_log
from app.modules.calling import repository
from app.modules.calling.models import (
    AuthorizedOfficeNetwork,
    BusinessCall,
    CallRecording,
    CallStatusEvent,
    TelephonyProviderConfig,
)
from app.modules.calling.network import (
    ClientIPResolution,
    ip_matches_cidr,
    normalize_cidr,
    normalize_phone_e164,
    resolve_verified_client_ip,
)
from app.modules.calling.provider import (
    ProviderInitiateRequest,
    ProviderWebhookEvent,
    TelephonyProvider,
    TelephonyProviderError,
    get_telephony_provider,
    redact_url,
)
from app.modules.calling.schemas import (
    BusinessCallInitiateRequest,
    BusinessCallResponse,
    CallingEligibilityResponse,
    CallingSummaryResponse,
    CallRecordingSummaryResponse,
    CallStatusEventResponse,
    DeviceCallStateUpdateRequest,
    DeviceRecordingUploadResponse,
    EmployeeCallingSummaryItem,
    EmployeePhoneReadinessItem,
    OfficeNetworkCreateRequest,
    OfficeNetworkListResponse,
    OfficeNetworkResponse,
    OfficeNetworkUpdateRequest,
    TelephonyConfigResponse,
    TelephonyConfigUpdateRequest,
    WebhookProcessResponse,
)
from app.modules.crm.models import LeadActivity
from app.modules.crm.repository import get_customer_for_user
from app.modules.identity.models import EmployeeProfile, Role, User
from app.modules.transcription.audio_pipeline import (
    probe_and_validate_audio,
    sanitize_display_filename,
)
from app.modules.transcription.models import AudioRecording

TERMINAL_CALL_STATUSES = {"COMPLETED", "BUSY", "NO_ANSWER", "FAILED", "CANCELED"}
STATUS_ORDER_RANK: dict[str, int] = {
    "INITIATED": 10,
    "QUEUED": 20,
    "RINGING": 30,
    "SALESPERSON_ANSWERED": 40,
    "IN_PROGRESS": 50,
    "COMPLETED": 100,
    "BUSY": 100,
    "NO_ANSWER": 100,
    "FAILED": 100,
    "CANCELED": 100,
}

SIMULATION_DISCLAIMER = (
    "Simulated mock call — development simulator only. No live PSTN call or physical recording took place."
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def mask_phone_number(phone: str | None) -> str:
    cleaned = (phone or "").strip()
    if len(cleaned) <= 4:
        return "****"
    prefix = cleaned[:3] if cleaned.startswith("+") else ""
    visible_tail = cleaned[-4:]
    masked_len = max(len(cleaned) - len(prefix) - len(visible_tail), 4)
    return f"{prefix}{'*' * masked_len}{visible_tail}"


def _build_default_config_values(settings: Settings) -> dict[str, Any]:
    provider_default = (
        "EXOTEL"
        if settings.telephony_provider.strip().upper() == "EXOTEL"
        else "MOCK"
    )
    default_mode = "IN_APP_ONLY"
    if provider_default == "EXOTEL":
        if settings.exotel_flow_url.strip():
            default_mode = "EXOTEL_FLOW_GREETING"
        elif settings.exotel_wait_url.strip():
            default_mode = "EXOTEL_WAIT_URL"
    return {
        "provider_name": provider_default,
        "is_enabled": True,
        "kyc_verified": bool(settings.exotel_kyc_verified),
        "caller_id_number": settings.exotel_caller_id.strip() or None,
        "account_sid_ref": None,
        "exotel_subdomain": settings.exotel_subdomain.strip() or "api.in.exotel.com",
        "flow_app_id": None,
        "recording_enabled": True,
        "recording_channels": (
            settings.exotel_recording_channels
            if settings.exotel_recording_channels in ("single", "dual")
            else "dual"
        ),
        "recording_notice_mode": default_mode,
        "recording_notice_text": (
            "Notice: This business call with the sales representative is recorded for "
            "service quality and pricing accuracy."
        ),
        "retention_days": settings.recording_retention_days,
    }


def _match_office_network(
    db: Session,
    *,
    company_id: uuid.UUID,
    ip_res: ClientIPResolution,
) -> AuthorizedOfficeNetwork | None:
    if ip_res.parsed_ip is None:
        return None
    active_networks = repository.list_office_networks(
        db, company_id=company_id, active_only=True
    )
    for net in active_networks:
        if ip_matches_cidr(ip_res.parsed_ip, net.cidr):
            return net
    return None


def _resolve_ai_links_for_calls(
    db: Session,
    *,
    company_id: uuid.UUID,
    calls: list[BusinessCall],
) -> dict[uuid.UUID, tuple[uuid.UUID, str]]:
    """Map business_call_id -> (audio_recording_id, business_status) strictly for admin callers."""
    if not calls:
        return {}
    call_ids = [c.id for c in calls]
    rows = db.scalars(
        select(AudioRecording)
        .options(
            selectinload(AudioRecording.analysis_results),
            selectinload(AudioRecording.price_verification_results),
            selectinload(AudioRecording.pipeline_runs),
        )
        .where(
            AudioRecording.company_id == company_id,
            AudioRecording.business_call_id.in_(call_ids),
            AudioRecording.status == "AVAILABLE",
        )
    ).unique().all()
    out: dict[uuid.UUID, tuple[uuid.UUID, str]] = {}
    for rec in rows:
        if rec.business_call_id is None:
            continue
        latest_run = rec.pipeline_runs[0] if rec.pipeline_runs else None
        latest_an = rec.analysis_results[0] if rec.analysis_results else None
        latest_pv = rec.price_verification_results[0] if rec.price_verification_results else None
        if latest_run and latest_run.overall_status in ("QUEUED", "PROCESSING"):
            st = "ANALYZING"
        elif latest_run and latest_run.overall_status == "FAILED":
            st = "ANALYSIS_FAILED"
        elif latest_run and latest_run.overall_status == "NEEDS_ADMIN_INPUT":
            st = "INFORMATION_REQUIRED"
        elif latest_an is not None:
            if latest_an.overall_priority == "HIGH":
                st = "HIGH_PRIORITY_CONCERN"
            elif latest_an.findings or (
                latest_pv is not None
                and any(
                    pf.outcome in (
                        "POTENTIAL_OVERQUOTE",
                        "POTENTIAL_UNAUTHORIZED_DISCOUNT",
                        "UNVERIFIED_ADDITIONAL_CHARGE",
                    )
                    for pf in latest_pv.findings
                )
            ):
                st = "REQUIRES_REVIEW"
            elif latest_an.analysis_status == "COMPLETED" and not latest_an.quality_warnings_json:
                st = "NO_CONCERNS_DETECTED"
            else:
                st = "REQUIRES_REVIEW"
        else:
            st = "AWAITING_ANALYSIS"
        out[rec.business_call_id] = (rec.id, st)
    return out


def _to_call_response(
    call: BusinessCall,
    *,
    employee_name: str | None = None,
    customer_name: str | None = None,
    deduplicated: bool = False,
    include_events: bool = True,
    ai_recording_id: uuid.UUID | None = None,
    ai_business_status: str | None = None,
) -> BusinessCallResponse:
    events_payload = (
        [CallStatusEventResponse.model_validate(ev) for ev in call.events]
        if include_events
        else []
    )
    recording_payload = (
        CallRecordingSummaryResponse.model_validate(call.recording)
        if call.recording is not None
        else None
    )
    return BusinessCallResponse(
        id=call.id,
        company_id=call.company_id,
        employee_id=call.employee_id,
        employee_name=employee_name,
        customer_id=call.customer_id,
        customer_name=customer_name,
        lead_id=call.lead_id,
        property_unit_id=call.property_unit_id,
        idempotency_key=call.idempotency_key,
        provider_name=call.provider_name,
        is_simulated=call.is_simulated,
        provider_call_sid=call.provider_call_sid,
        from_number_masked=mask_phone_number(call.from_number),
        to_number_masked=mask_phone_number(call.to_number),
        caller_id_number=call.caller_id_number,
        direction=call.direction,
        status=call.status,
        recording_status=call.recording_status,
        consent_notice_status=call.consent_notice_status,
        consent_notice_text=call.consent_notice_text,
        salesperson_notice_acknowledged_at=call.salesperson_notice_acknowledged_at,
        verified_network_id=call.verified_network_id,
        verified_client_ip=call.verified_client_ip,
        network_verification_status=call.network_verification_status,
        provider_status_raw=call.provider_status_raw,
        failure_reason=call.failure_reason,
        duration_seconds=call.duration_seconds,
        conversation_duration_seconds=call.conversation_duration_seconds,
        deduplicated=deduplicated,
        simulation_disclaimer=SIMULATION_DISCLAIMER if call.is_simulated else None,
        initiated_at=call.initiated_at,
        answered_at=call.answered_at,
        ended_at=call.ended_at,
        created_at=call.created_at,
        events=events_payload,
        recording=recording_payload,
        ai_recording_id=ai_recording_id,
        ai_business_status=ai_business_status,
    )


def list_office_networks_with_context(
    db: Session,
    *,
    admin_user: User,
    request: Request,
    settings: Settings,
) -> OfficeNetworkListResponse:
    items = repository.list_office_networks(db, company_id=admin_user.company_id)
    ip_res = resolve_verified_client_ip(request, settings)
    matched = _match_office_network(db, company_id=admin_user.company_id, ip_res=ip_res)
    return OfficeNetworkListResponse(
        items=[OfficeNetworkResponse.model_validate(item) for item in items],
        your_detected_ip=ip_res.client_ip,
        your_network_authorized=matched is not None,
        matched_network_label=matched.label if matched else None,
        forwarded_header_ignored=ip_res.forwarded_header_ignored,
        ip_detection_note=ip_res.reason,
    )


def create_office_network(
    db: Session,
    *,
    admin_user: User,
    payload: OfficeNetworkCreateRequest,
    ip_address: str,
    user_agent: str | None,
) -> AuthorizedOfficeNetwork:
    normalized_cidr = normalize_cidr(payload.cidr)
    row = AuthorizedOfficeNetwork(
        company_id=admin_user.company_id,
        label=payload.label.strip(),
        cidr=normalized_cidr,
        network_type=payload.network_type,
        notes=payload.notes.strip() if payload.notes else None,
        is_active=payload.is_active,
        created_by_user_id=admin_user.id,
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Office network CIDR '{normalized_cidr}' already exists for your company.",
        ) from exc

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="OFFICE_NETWORK_CREATED",
        resource_type="authorized_office_network",
        resource_id=str(row.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"label": row.label, "cidr": row.cidr, "network_type": row.network_type},
    )
    db.commit()
    db.refresh(row)
    return row


def update_office_network(
    db: Session,
    *,
    admin_user: User,
    network_id: uuid.UUID,
    payload: OfficeNetworkUpdateRequest,
    ip_address: str,
    user_agent: str | None,
) -> AuthorizedOfficeNetwork:
    row = repository.get_office_network(
        db, company_id=admin_user.company_id, network_id=network_id
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Authorized office network not found.",
        )

    if payload.label is not None:
        row.label = payload.label.strip()
    if payload.network_type is not None:
        row.network_type = payload.network_type
    if payload.notes is not None:
        row.notes = payload.notes.strip() or None
    if payload.is_active is not None:
        row.is_active = payload.is_active

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="OFFICE_NETWORK_UPDATED",
        resource_type="authorized_office_network",
        resource_id=str(row.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"is_active": row.is_active, "cidr": row.cidr},
    )
    db.commit()
    db.refresh(row)
    return row


def delete_office_network(
    db: Session,
    *,
    admin_user: User,
    network_id: uuid.UUID,
    ip_address: str,
    user_agent: str | None,
) -> None:
    row = repository.get_office_network(
        db, company_id=admin_user.company_id, network_id=network_id
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Authorized office network not found.",
        )
    deleted_cidr = row.cidr
    deleted_label = row.label
    db.delete(row)
    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="OFFICE_NETWORK_DELETED",
        resource_type="authorized_office_network",
        resource_id=str(network_id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"cidr": deleted_cidr, "label": deleted_label},
    )
    db.commit()


def _resolve_company_config(
    db: Session, *, company_id: uuid.UUID, settings: Settings
) -> tuple[TelephonyProviderConfig | None, dict[str, Any]]:
    row = repository.get_provider_config(db, company_id=company_id)
    if row is None:
        return None, _build_default_config_values(settings)
    return row, {
        "provider_name": row.provider_name,
        "is_enabled": row.is_enabled,
        "kyc_verified": bool(row.kyc_verified or settings.exotel_kyc_verified),
        "caller_id_number": row.caller_id_number or settings.exotel_caller_id.strip() or None,
        "account_sid_ref": row.account_sid_ref,
        "exotel_subdomain": row.exotel_subdomain or settings.exotel_subdomain.strip() or "api.in.exotel.com",
        "flow_app_id": row.flow_app_id,
        "recording_enabled": True,  # Mandatory recording compliance policy
        "recording_channels": row.recording_channels,
        "recording_notice_mode": row.recording_notice_mode,
        "recording_notice_text": row.recording_notice_text,
        "retention_days": row.retention_days,
    }


def _evaluate_exotel_readiness(
    cfg: dict[str, Any], settings: Settings
) -> dict[str, Any]:
    creds_ok = bool(
        settings.exotel_account_sid.strip()
        and settings.exotel_api_key.strip()
        and settings.exotel_api_token.strip()
    )
    caller_id_ok = bool(cfg.get("caller_id_number"))
    webhook_ok = bool(
        settings.exotel_webhook_hmac_secret.strip()
        or settings.exotel_webhook_token.strip()
        or settings.exotel_webhook_allowed_cidrs
    )
    webhook_url_ok = (
        settings.telephony_public_base_url.strip().lower().startswith("https://")
    )
    kyc_ok = bool(cfg.get("kyc_verified") or settings.exotel_kyc_verified)

    if not cfg.get("recording_enabled"):
        disclosure_ok = True
    elif cfg.get("recording_notice_mode") == "EXOTEL_FLOW_GREETING":
        disclosure_ok = bool(
            settings.exotel_flow_url.strip()
            or (settings.exotel_account_sid.strip() and (cfg.get("flow_app_id") or "").strip())
        )
    elif cfg.get("recording_notice_mode") == "EXOTEL_WAIT_URL":
        disclosure_ok = bool(settings.exotel_wait_url.strip())
    else:
        disclosure_ok = False

    reasons: list[str] = []
    if not creds_ok:
        reasons.append(
            "Exotel Account SID, API Key, and API Token must be configured in backend environment variables."
        )
    if not caller_id_ok:
        reasons.append("A verified Exotel ExoPhone virtual number (CallerId) is required.")
    if not webhook_ok:
        reasons.append(
            "Webhook security (EXOTEL_WEBHOOK_TOKEN, HMAC secret, or allowlisted CIDRs) is not configured."
        )
    if not kyc_ok:
        reasons.append("Exotel entity KYC verification must be confirmed before live production calling.")
    if cfg.get("recording_enabled") and not disclosure_ok:
        reasons.append(
            "Real recorded Exotel calls require EXOTEL_FLOW_GREETING (App Bazaar flow ID/URL) or "
            "EXOTEL_WAIT_URL. Salesperson in-app acknowledgement alone is not proof of customer notification."
        )

    ready = creds_ok and caller_id_ok and webhook_ok and kyc_ok and disclosure_ok
    return {
        "creds_ok": creds_ok,
        "caller_id_ok": caller_id_ok,
        "webhook_ok": webhook_ok,
        "webhook_url_ok": webhook_url_ok,
        "disclosure_ok": disclosure_ok,
        "kyc_ok": kyc_ok,
        "ready": ready,
        "reasons": reasons,
    }


def _compute_employee_phone_readiness(
    db: Session, *, company_id: uuid.UUID
) -> list[EmployeePhoneReadinessItem]:
    users = db.scalars(
        select(User)
        .options(joinedload(User.role), joinedload(User.profile))
        .join(Role, Role.id == User.role_id)
        .where(
            User.company_id == company_id,
            User.is_active.is_(True),
            User.status == "ACTIVE",
        )
        .order_by(User.created_at.asc())
    ).all()
    items: list[EmployeePhoneReadinessItem] = []
    for u in users:
        raw_phone = u.profile.phone if u.profile else None
        full_name = (u.profile.full_name if u.profile else None) or u.email
        valid = False
        reason: str | None = None
        if not raw_phone or not raw_phone.strip():
            reason = "No mobile phone registered on employee profile."
        else:
            try:
                normalize_phone_e164(raw_phone, field_label="Employee mobile")
                valid = True
            except HTTPException as exc:
                reason = str(exc.detail)
        items.append(
            EmployeePhoneReadinessItem(
                user_id=u.id,
                full_name=full_name,
                email=u.email,
                role=u.role.name,
                phone=raw_phone,
                valid=valid,
                reason=reason,
            )
        )
    return items


def get_telephony_config_response(
    db: Session, *, company_id: uuid.UUID, settings: Settings
) -> TelephonyConfigResponse:
    row, cfg = _resolve_company_config(db, company_id=company_id, settings=settings)
    readiness = _evaluate_exotel_readiness(cfg, settings)
    limitations = [
        "Direct Exotel Calls/connect bridges two PSTN numbers; simultaneous dual-party IVR disclosure before bridging requires configuring an Exotel App Bazaar Flow greeting (EXOTEL_FLOW_GREETING) or WaitUrl prompt.",
        "Exotel Trial accounts restrict outbound calls to up to 10 verified phone numbers; production calling requires Indian business KYC and a provisioned ExoPhone virtual number.",
        "Recording URL retrieval requires Exotel Basic Auth / IP allowlisting or short-lived PreSignedRecordingUrl and is proxied exclusively through authenticated backend APIs.",
        "Authorized Device SIM mode requires one-time administrator provisioning of Shizuku + Android recording permissions on company Android phones and fails closed after device reboots until Shizuku is re-started.",
    ]
    return TelephonyConfigResponse(
        company_id=company_id,
        provider_name=cfg["provider_name"],
        is_enabled=cfg["is_enabled"],
        is_simulation_mode=cfg["provider_name"] == "MOCK",
        device_sim_recording_mode=cfg["provider_name"] == "AUTHORIZED_DEVICE_SIM",
        kyc_verified=readiness["kyc_ok"],
        caller_id_number=cfg["caller_id_number"],
        account_sid_ref=cfg["account_sid_ref"],
        exotel_subdomain=cfg["exotel_subdomain"],
        flow_app_id=cfg["flow_app_id"],
        recording_enabled=cfg["recording_enabled"],
        recording_channels=cfg["recording_channels"],
        recording_notice_mode=cfg["recording_notice_mode"],
        recording_notice_text=cfg["recording_notice_text"],
        retention_days=cfg["retention_days"],
        exotel_credentials_configured=readiness["creds_ok"],
        exotel_caller_id_configured=readiness["caller_id_ok"],
        webhook_security_configured=readiness["webhook_ok"],
        public_webhook_url_configured=readiness["webhook_url_ok"],
        provider_disclosure_configured=readiness["disclosure_ok"],
        exotel_ready_for_production=readiness["ready"],
        blocking_reasons=readiness["reasons"],
        provider_notice_limitations=limitations,
        employee_phone_readiness=_compute_employee_phone_readiness(
            db, company_id=company_id
        ),
        updated_at=row.updated_at if row else None,
    )


def upsert_telephony_config(
    db: Session,
    *,
    admin_user: User,
    payload: TelephonyConfigUpdateRequest,
    settings: Settings,
    ip_address: str,
    user_agent: str | None,
) -> TelephonyConfigResponse:
    subdomain = (payload.exotel_subdomain or settings.exotel_subdomain or "api.in.exotel.com").strip().lower()
    if subdomain not in ("api.in.exotel.com", "api.exotel.com"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Exotel subdomain must be api.in.exotel.com (Mumbai) or api.exotel.com (Singapore).",
        )

    caller_id_clean: str | None = None
    if payload.caller_id_number and payload.caller_id_number.strip():
        caller_id_clean = normalize_phone_e164(
            payload.caller_id_number, field_label="ExoPhone CallerId"
        )

    candidate_cfg = {
        "provider_name": payload.provider_name,
        "is_enabled": payload.is_enabled,
        "kyc_verified": payload.kyc_verified,
        "caller_id_number": caller_id_clean or settings.exotel_caller_id.strip() or None,
        "flow_app_id": payload.flow_app_id.strip() if payload.flow_app_id else None,
        "recording_enabled": payload.recording_enabled,
        "recording_notice_mode": payload.recording_notice_mode,
    }
    if payload.provider_name == "EXOTEL" and payload.is_enabled:
        readiness = _evaluate_exotel_readiness(candidate_cfg, settings)
        if not readiness["ready"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot enable production Exotel calling yet: " + " ".join(readiness["reasons"]),
            )

    row = repository.get_provider_config(db, company_id=admin_user.company_id)
    if row is None:
        row = TelephonyProviderConfig(company_id=admin_user.company_id)
        db.add(row)

    row.provider_name = payload.provider_name
    row.is_enabled = payload.is_enabled
    row.kyc_verified = payload.kyc_verified
    row.caller_id_number = caller_id_clean
    row.account_sid_ref = payload.account_sid_ref.strip() if payload.account_sid_ref else None
    row.exotel_subdomain = subdomain
    row.flow_app_id = payload.flow_app_id.strip() if payload.flow_app_id else None
    row.recording_enabled = True
    row.recording_channels = payload.recording_channels
    row.recording_notice_mode = payload.recording_notice_mode
    row.recording_notice_text = payload.recording_notice_text.strip()
    row.retention_days = payload.retention_days
    row.updated_by_user_id = admin_user.id

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="TELEPHONY_CONFIG_UPDATED",
        resource_type="telephony_provider_config",
        resource_id=str(admin_user.company_id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={
            "provider_name": row.provider_name,
            "is_enabled": row.is_enabled,
            "kyc_verified": row.kyc_verified,
            "recording_enabled": row.recording_enabled,
            "recording_channels": row.recording_channels,
            "recording_notice_mode": row.recording_notice_mode,
        },
    )
    db.commit()
    return get_telephony_config_response(
        db, company_id=admin_user.company_id, settings=settings
    )


def evaluate_calling_eligibility(
    db: Session,
    *,
    current_user: User,
    request: Request,
    settings: Settings,
    customer_id: uuid.UUID | None = None,
) -> CallingEligibilityResponse:
    _, cfg = _resolve_company_config(
        db, company_id=current_user.company_id, settings=settings
    )
    ip_res = resolve_verified_client_ip(request, settings)
    matched_net = _match_office_network(
        db, company_id=current_user.company_id, ip_res=ip_res
    )
    reasons: list[str] = []

    if not cfg["is_enabled"]:
        reasons.append("Business calling is disabled by your company administrator.")

    if ip_res.reason:
        reasons.append(ip_res.reason)

    if matched_net is None:
        reasons.append(
            "Current request IP is not within any active authorized office network CIDR."
        )

    emp_phone_ok = False
    try:
        emp_phone_raw = current_user.profile.phone if current_user.profile else None
        if emp_phone_raw:
            normalize_phone_e164(emp_phone_raw, field_label="Employee mobile")
            emp_phone_ok = True
        else:
            reasons.append("Employee profile has no registered mobile phone number.")
    except HTTPException as exc:
        reasons.append(str(exc.detail))

    customer_checked = customer_id is not None
    customer_eligible: bool | None = None
    if customer_id is not None:
        is_admin = current_user.role.name == "ADMIN"
        customer = get_customer_for_user(
            db,
            company_id=current_user.company_id,
            customer_id=customer_id,
            is_admin=is_admin,
            user_id=current_user.id,
        )
        if customer is None:
            customer_eligible = False
            reasons.append(
                "Customer not found in your company or is not assigned to you."
            )
        elif not customer.contact_consent:
            customer_eligible = False
            reasons.append("Customer has opted out of phone contact consent.")
        else:
            try:
                normalize_phone_e164(customer.primary_phone, field_label="Customer primary")
                customer_eligible = True
            except HTTPException as exc:
                customer_eligible = False
                reasons.append(str(exc.detail))

    is_eligible = (
        bool(cfg["is_enabled"])
        and matched_net is not None
        and emp_phone_ok
        and (customer_eligible is not False)
    )
    is_device_sim = cfg["provider_name"] == "AUTHORIZED_DEVICE_SIM"
    scope_note = (
        "Authorized Device SIM calling verifies office Wi-Fi at initiation, requires an active "
        "on-device Shizuku recorder, records only this authorized business call, and automatically "
        "queues the recording to BuildGuard AI."
        if is_device_sim
        else (
            "Office network authorization is enforced at call initiation. An established PSTN "
            "bridged call may remain active on the cellular network if Wi-Fi disconnects. "
            "Standard CRM actions continue to work over mobile data."
        )
    )
    return CallingEligibilityResponse(
        eligible=is_eligible,
        network_authorized=matched_net is not None,
        verified_client_ip=ip_res.client_ip,
        matched_network_id=matched_net.id if matched_net else None,
        matched_network_label=matched_net.label if matched_net else None,
        forwarded_header_ignored=ip_res.forwarded_header_ignored,
        employee_phone_configured=emp_phone_ok,
        customer_checked=customer_checked,
        customer_eligible=customer_eligible,
        provider_name=cfg["provider_name"],
        is_simulation_mode=cfg["provider_name"] == "MOCK",
        device_sim_recording_mode=is_device_sim,
        allows_in_app_sim_calling=bool(cfg["is_enabled"]) and is_device_sim,
        calling_enabled=bool(cfg["is_enabled"]),
        recording_notice_required=bool(cfg["recording_enabled"]),
        recording_notice_text=cfg["recording_notice_text"],
        consent_notice_mode=cfg["recording_notice_mode"],
        network_scope_note=scope_note,
        reasons=reasons,
    )


def _resolve_consent_notice_and_flow(
    cfg: dict[str, Any], settings: Settings
) -> tuple[str, str | None, str | None]:
    """Determine honest provider disclosure capability without fabricating guarantees."""
    if not cfg["recording_enabled"]:
        return "NOT_APPLICABLE", None, None

    mode = cfg["recording_notice_mode"]
    provider = cfg["provider_name"]
    if provider == "EXOTEL" and mode == "EXOTEL_FLOW_GREETING":
        sid = settings.exotel_account_sid.strip()
        flow_id = (cfg.get("flow_app_id") or "").strip()
        explicit_flow_url = settings.exotel_flow_url.strip()
        flow_url = explicit_flow_url or (
            f"http://my.exotel.com/{sid}/exoml/start_voice/{flow_id}"
            if sid and flow_id
            else ""
        )
        if flow_url:
            return "PROVIDER_PROMPT_CONFIGURED", None, flow_url
        return "PROVIDER_PROMPT_UNVERIFIED", None, None

    if provider == "EXOTEL" and mode == "EXOTEL_WAIT_URL":
        wait_url = settings.exotel_wait_url.strip()
        if wait_url:
            return "PROVIDER_PROMPT_CONFIGURED", wait_url, None
        return "PROVIDER_PROMPT_UNVERIFIED", None, None

    return "IN_APP_ACKNOWLEDGED", None, None


def _build_status_callback_url(settings: Settings) -> str | None:
    base = settings.telephony_public_base_url.strip().rstrip("/")
    if not base:
        return None
    url = f"{base}{settings.api_v1_prefix}/calling/webhooks/exotel"
    token = settings.exotel_webhook_token.strip()
    if token:
        url = f"{url}?token={token}"
    return url


def initiate_business_call(
    db: Session,
    *,
    current_user: User,
    payload: BusinessCallInitiateRequest,
    request: Request,
    settings: Settings,
    http_client: httpx.Client | None = None,
) -> BusinessCallResponse:
    is_admin = current_user.role.name == "ADMIN"
    ip_res = resolve_verified_client_ip(request, settings)
    user_agent = request.headers.get("user-agent")

    # 1. Check idempotency key FIRST before triggering side effects
    if payload.idempotency_key:
        existing = repository.find_by_idempotency_key(
            db,
            company_id=current_user.company_id,
            idempotency_key=payload.idempotency_key.strip(),
        )
        if existing is not None:
            emp_map, cust_map = repository.resolve_name_maps(
                db, company_id=current_user.company_id, calls=[existing]
            )
            return _to_call_response(
                existing,
                employee_name=emp_map.get(existing.employee_id),
                customer_name=cust_map.get(existing.customer_id),
                deduplicated=True,
            )

    # 2. Sliding-window per-employee call initiation rate limit
    rate_key = f"call_init:{current_user.company_id}:{current_user.id}"
    blocked, retry_after = call_rate_limiter.check_blocked(
        rate_key,
        max_attempts=settings.call_initiation_rate_limit_attempts,
        window_seconds=settings.call_initiation_rate_limit_window_seconds,
    )
    if blocked:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many call initiation requests. Retry in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )

    # 3. Verify company telephony policy is enabled
    _, cfg = _resolve_company_config(
        db, company_id=current_user.company_id, settings=settings
    )
    if not cfg["is_enabled"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Business calling is disabled for your organization.",
        )

    # 4. Atomic office network verification (rejects spoofed forwarded IPs)
    matched_net = _match_office_network(
        db, company_id=current_user.company_id, ip_res=ip_res
    )
    if matched_net is None:
        record_audit_log(
            db,
            company_id=current_user.company_id,
            actor_user_id=current_user.id,
            actor_role=current_user.role.name,
            action="CALL_BLOCKED_UNAUTHORIZED_NETWORK",
            resource_type="business_call",
            resource_id=str(payload.customer_id),
            ip_address=ip_res.client_ip or ip_res.peer_ip,
            user_agent=user_agent,
            details={
                "peer_ip": ip_res.peer_ip,
                "forwarded_header_ignored": ip_res.forwarded_header_ignored,
                "reason": ip_res.reason or "IP not in authorized office network CIDRs",
            },
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "OFFICE_NETWORK_REQUIRED",
                "message": (
                    "Business calling is allowed only from an authorized office network. "
                    "Standard CRM operations remain available over mobile data."
                ),
                "detected_ip": ip_res.client_ip,
                "forwarded_header_ignored": ip_res.forwarded_header_ignored,
            },
        )

    # 5. Customer & salesperson assignment verification
    customer = get_customer_for_user(
        db,
        company_id=current_user.company_id,
        customer_id=payload.customer_id,
        is_admin=is_admin,
        user_id=current_user.id,
    )
    if customer is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Customer not found in your company or not assigned to you.",
        )
    if not customer.contact_consent:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Customer contact consent is disabled for phone calls.",
        )

    if payload.lead_id is not None:
        lead = repository.get_lead_for_call(
            db,
            company_id=current_user.company_id,
            lead_id=payload.lead_id,
            customer_id=customer.id,
            user_id=current_user.id,
            is_admin=is_admin,
        )
        if lead is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Lead not found for this customer and salesperson.",
            )

    # 6. Validate salesperson & customer E.164 numbers
    emp_phone = normalize_phone_e164(
        current_user.profile.phone if current_user.profile else None,
        field_label="Employee mobile",
    )
    cust_phone = normalize_phone_e164(
        customer.primary_phone, field_label="Customer primary"
    )

    # 7. Require explicit salesperson recording notice acknowledgement & production disclosure readiness
    if cfg["recording_enabled"] and not payload.recording_notice_acknowledged:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "Salesperson must acknowledge the business call recording notice before "
                "initiating a recorded call."
            ),
        )

    consent_status, wait_url, flow_url = _resolve_consent_notice_and_flow(cfg, settings)
    if cfg["provider_name"] == "EXOTEL":
        readiness = _evaluate_exotel_readiness(cfg, settings)
        if not readiness["ready"] or (
            cfg["recording_enabled"] and consent_status != "PROVIDER_PROMPT_CONFIGURED"
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Production Exotel calling requires verified KYC, credentials, and "
                    "provider-level recording disclosure flow configuration. Salesperson "
                    "acknowledgement alone is not proof of customer notification."
                ),
            )
    elif cfg["provider_name"] == "AUTHORIZED_DEVICE_SIM":
        if payload.recorder_ready is not True:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Authorized device call recording is not ready on this phone "
                    f"({payload.device_recorder_status or 'RECORDER_SETUP_REQUIRED'}). "
                    "Ask your administrator to verify Shizuku and recording permissions before calling."
                ),
            )

    # 8. Rapid active-call duplicate guard (when no idempotency_key was reused)
    active_dup = repository.find_recent_active_duplicate(
        db,
        company_id=current_user.company_id,
        employee_id=current_user.id,
        customer_id=customer.id,
        cooldown_seconds=15,
    )
    if active_dup is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"An active business call ({active_dup.id}) is already in progress for this customer.",
        )

    call_rate_limiter.record_hit(
        rate_key, window_seconds=settings.call_initiation_rate_limit_window_seconds
    )

    now = utc_now()
    call_id = uuid.uuid4()
    provider_name = cfg["provider_name"]

    call = BusinessCall(
        id=call_id,
        company_id=current_user.company_id,
        employee_id=current_user.id,
        customer_id=customer.id,
        lead_id=payload.lead_id,
        property_unit_id=payload.property_unit_id,
        idempotency_key=payload.idempotency_key.strip() if payload.idempotency_key else None,
        provider_name=provider_name,
        is_simulated=(provider_name == "MOCK"),
        from_number=emp_phone,
        to_number=cust_phone,
        caller_id_number=cfg["caller_id_number"],
        direction="OUTBOUND_SIM" if provider_name == "AUTHORIZED_DEVICE_SIM" else "OUTBOUND_BRIDGE",
        status="INITIATED",
        recording_status="PENDING" if cfg["recording_enabled"] else "NONE",
        consent_notice_status=consent_status,
        consent_notice_text=cfg["recording_notice_text"] if cfg["recording_enabled"] else None,
        salesperson_notice_acknowledged_at=(
            now if payload.recording_notice_acknowledged else None
        ),
        verified_network_id=matched_net.id,
        verified_client_ip=ip_res.client_ip,
        network_verification_status=ip_res.verification_source,
        initiated_at=now,
    )
    db.add(call)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        if payload.idempotency_key:
            dup = repository.find_by_idempotency_key(
                db,
                company_id=current_user.company_id,
                idempotency_key=payload.idempotency_key.strip(),
            )
            if dup is not None:
                emp_map, cust_map = repository.resolve_name_maps(
                    db, company_id=current_user.company_id, calls=[dup]
                )
                return _to_call_response(
                    dup,
                    employee_name=emp_map.get(dup.employee_id),
                    customer_name=cust_map.get(dup.customer_id),
                    deduplicated=True,
                )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate call initiation rejected.",
        ) from exc

    provider = get_telephony_provider(
        provider_name,
        settings,
        exotel_subdomain=cfg["exotel_subdomain"],
        http_client=http_client,
    )

    try:
        provider_res = provider.initiate_call(
            ProviderInitiateRequest(
                internal_call_id=call.id,
                from_number=emp_phone,
                to_number=cust_phone,
                caller_id=cfg["caller_id_number"],
                record=bool(cfg["recording_enabled"]),
                recording_channels=cfg["recording_channels"],
                status_callback_url=_build_status_callback_url(settings),
                wait_url=wait_url,
                flow_url=flow_url,
            )
        )
    except TelephonyProviderError as exc:
        call.status = "FAILED"
        call.recording_status = "NONE"
        call.failure_reason = exc.message[:500]
        call.ended_at = utc_now()
        db.add(
            CallStatusEvent(
                company_id=call.company_id,
                business_call_id=call.id,
                provider_name=provider_name,
                event_key=f"init_err_{call.id}",
                event_source="INITIATE_RESPONSE",
                normalized_status="FAILED",
                raw_status=exc.provider_code or "PROVIDER_ERROR",
                event_timestamp=utc_now(),
                sequence_applied=True,
                payload_json={"error": exc.message[:400], "retryable": exc.retryable},
            )
        )
        record_audit_log(
            db,
            company_id=current_user.company_id,
            actor_user_id=current_user.id,
            actor_role=current_user.role.name,
            action="CALL_INITIATION_FAILED",
            resource_type="business_call",
            resource_id=str(call.id),
            ip_address=ip_res.client_ip or ip_res.peer_ip,
            user_agent=user_agent,
            details={"provider": provider_name, "error": exc.message[:300]},
        )
        db.commit()
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    call.provider_call_sid = provider_res.provider_call_sid
    call.is_simulated = provider_res.is_simulated
    call.status = provider_res.normalized_status
    call.provider_status_raw = provider_res.raw_status
    call.caller_id_number = provider_res.caller_id_used

    db.add(
        CallStatusEvent(
            company_id=call.company_id,
            business_call_id=call.id,
            provider_name=provider_res.provider_name,
            provider_call_sid=provider_res.provider_call_sid,
            event_key=f"init_{provider_res.provider_call_sid}",
            event_source=(
                "MOCK_SIMULATION" if provider_res.is_simulated else "INITIATE_RESPONSE"
            ),
            normalized_status=provider_res.normalized_status,
            raw_status=provider_res.raw_status,
            event_timestamp=now,
            sequence_applied=True,
            payload_json=provider_res.raw_payload,
        )
    )

    if cfg["recording_enabled"]:
        db.add(
            CallRecording(
                company_id=call.company_id,
                business_call_id=call.id,
                storage_backend=settings.storage_backend,
                recording_channels=cfg["recording_channels"],
                status="PENDING",
                transcription_status="PENDING_PHASE_6",
                ai_analysis_status="PENDING_PHASE_6",
            )
        )

    if payload.lead_id is not None:
        db.add(
            LeadActivity(
                company_id=current_user.company_id,
                lead_id=payload.lead_id,
                actor_user_id=current_user.id,
                activity_type="CALL_INITIATED",
                note=(
                    f"{'Simulated ' if call.is_simulated else 'Authorized device SIM ' if call.provider_name == 'AUTHORIZED_DEVICE_SIM' else ''}business call initiated "
                    f"(Call ID: {call.id})"
                ),
            )
        )

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="CALL_INITIATED",
        resource_type="business_call",
        resource_id=str(call.id),
        ip_address=ip_res.client_ip or ip_res.peer_ip,
        user_agent=user_agent,
        details={
            "provider_name": call.provider_name,
            "is_simulated": call.is_simulated,
            "verified_network_id": str(matched_net.id),
            "customer_id": str(customer.id),
            "consent_notice_status": call.consent_notice_status,
        },
    )
    db.commit()

    refreshed = repository.get_call_by_id(
        db, company_id=current_user.company_id, call_id=call.id
    )
    assert refreshed is not None
    emp_map, cust_map = repository.resolve_name_maps(
        db, company_id=current_user.company_id, calls=[refreshed]
    )
    return _to_call_response(
        refreshed,
        employee_name=emp_map.get(refreshed.employee_id),
        customer_name=cust_map.get(refreshed.customer_id),
    )


def _ingest_recording_from_url(
    db: Session,
    *,
    call: BusinessCall,
    recording_url: str,
    provider: TelephonyProvider,
    settings: Settings,
) -> CallRecording:
    _, cfg = _resolve_company_config(
        db, company_id=call.company_id, settings=settings
    )
    rec = call.recording
    if rec is None:
        rec = CallRecording(
            company_id=call.company_id,
            business_call_id=call.id,
            storage_backend=settings.storage_backend,
            recording_channels=cfg["recording_channels"],
            status="PENDING",
            transcription_status="PENDING_PHASE_6",
            ai_analysis_status="PENDING_PHASE_6",
        )
        db.add(rec)
        db.flush()

    if rec.status == "AVAILABLE" and rec.object_key:
        call.recording_status = "STORED"
        return rec
    if rec.status == "DELETED":
        call.recording_status = "DELETED"
        return rec

    rec.provider_recording_url_redacted = redact_url(recording_url)
    call.recording_status = "DOWNLOADING"
    storage = get_storage_backend(settings)
    max_attempts = max(settings.recording_download_max_retries, 1)
    last_error_msg: str | None = None

    for _ in range(max_attempts):
        rec.download_attempts += 1
        try:
            downloaded = provider.download_recording(
                recording_url, max_size_bytes=settings.recording_max_size_bytes
            )
            if downloaded.size_bytes <= 0 or (
                downloaded.extension == "wav" and downloaded.size_bytes <= 44
            ):
                raise TelephonyProviderError(
                    "Retrieved recording audio file contains no valid audio samples.",
                    status_code=502,
                    retryable=True,
                )
            object_key = storage.save_bytes(
                company_id=call.company_id,
                category="call_recordings",
                extension=downloaded.extension,
                content=downloaded.content,
            )
            rec.storage_backend = storage.backend_name
            rec.object_key = object_key
            rec.mime_type = downloaded.mime_type
            rec.size_bytes = downloaded.size_bytes
            rec.sha256_checksum = downloaded.sha256_checksum
            rec.duration_seconds = (
                call.conversation_duration_seconds or call.duration_seconds
            )
            rec.status = "AVAILABLE"
            rec.last_error = None
            rec.retention_expires_at = utc_now() + timedelta(
                days=cfg["retention_days"]
            )
            rec.transcription_status = "PENDING_PHASE_6"
            rec.ai_analysis_status = "PENDING_PHASE_6"
            call.recording_status = "STORED"

            record_audit_log(
                db,
                company_id=call.company_id,
                actor_role="SYSTEM",
                action="RECORDING_STORED",
                resource_type="call_recording",
                resource_id=str(rec.id),
                details={
                    "business_call_id": str(call.id),
                    "storage_backend": rec.storage_backend,
                    "size_bytes": rec.size_bytes,
                    "sha256_checksum": rec.sha256_checksum,
                    "is_simulated": call.is_simulated,
                },
            )
            return rec
        except TelephonyProviderError as exc:
            last_error_msg = exc.message
            if not exc.retryable:
                break
        except HTTPException as exc:
            last_error_msg = str(exc.detail)
            break
        except Exception as exc:
            last_error_msg = f"Storage failure saving recording: {exc}"

    rec.status = "FAILED_DOWNLOAD"
    rec.last_error = (last_error_msg or "Recording download failed.")[:500]
    call.recording_status = "FAILED_DOWNLOAD"
    record_audit_log(
        db,
        company_id=call.company_id,
        actor_role="SYSTEM",
        action="RECORDING_DOWNLOAD_FAILED",
        resource_type="call_recording",
        resource_id=str(rec.id),
        details={
            "business_call_id": str(call.id),
            "attempts": rec.download_attempts,
            "error": rec.last_error,
        },
    )
    return rec


def _apply_call_state_update(
    db: Session,
    *,
    call: BusinessCall,
    event_key: str,
    event_source: str,
    normalized_status: str,
    raw_status: str,
    duration_seconds: int | None,
    conversation_duration_seconds: int | None,
    recording_url: str | None,
    sanitized_payload: dict[str, Any] | None,
    provider: TelephonyProvider,
    settings: Settings,
) -> tuple[bool, bool]:
    """Apply monotonic status transition cleanly. Return (duplicate_ignored, sequence_applied)."""
    existing_event = repository.get_status_event_by_key(
        db, business_call_id=call.id, event_key=event_key
    )
    if existing_event is not None:
        return True, False

    current_rank = STATUS_ORDER_RANK.get(call.status, 0)
    incoming_rank = STATUS_ORDER_RANK.get(normalized_status, 0)
    now = utc_now()

    sequence_applied = False
    if call.status in TERMINAL_CALL_STATUSES:
        sequence_applied = normalized_status == call.status
    elif incoming_rank >= current_rank:
        sequence_applied = True
        call.status = normalized_status
        call.provider_status_raw = raw_status
        if normalized_status == "IN_PROGRESS" and call.answered_at is None:
            call.answered_at = now
        if normalized_status in TERMINAL_CALL_STATUSES and call.ended_at is None:
            call.ended_at = now

    if duration_seconds is not None and (
        call.duration_seconds is None or duration_seconds > call.duration_seconds
    ):
        call.duration_seconds = duration_seconds
    if conversation_duration_seconds is not None and (
        call.conversation_duration_seconds is None
        or conversation_duration_seconds > call.conversation_duration_seconds
    ):
        call.conversation_duration_seconds = conversation_duration_seconds

    event = CallStatusEvent(
        company_id=call.company_id,
        business_call_id=call.id,
        provider_name=call.provider_name,
        provider_call_sid=call.provider_call_sid,
        event_key=event_key,
        event_source=event_source,
        normalized_status=normalized_status,
        raw_status=raw_status,
        event_timestamp=now,
        sequence_applied=sequence_applied,
        payload_json=sanitized_payload,
    )
    db.add(event)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return True, False

    if recording_url and call.recording_status != "NONE":
        _ingest_recording_from_url(
            db,
            call=call,
            recording_url=recording_url,
            provider=provider,
            settings=settings,
        )

    return False, sequence_applied


def process_exotel_webhook(
    db: Session,
    *,
    raw_body: bytes,
    payload: dict[str, Any],
    request: Request,
    settings: Settings,
    http_client: httpx.Client | None = None,
    allow_insecure_test_hosts: bool = False,
) -> WebhookProcessResponse:
    ip_res = resolve_verified_client_ip(request, settings)
    provider = get_telephony_provider(
        "EXOTEL",
        settings,
        http_client=http_client,
        allow_insecure_test_hosts=allow_insecure_test_hosts,
    )
    event: ProviderWebhookEvent = provider.verify_and_parse_webhook(
        raw_body=raw_body,
        payload=payload,
        headers=dict(request.headers),
        query_params=dict(request.query_params),
        verified_peer_ip=ip_res.client_ip,
    )

    call = repository.find_call_for_webhook(
        db,
        provider_name="EXOTEL",
        provider_call_sid=event.provider_call_sid,
        custom_call_id=event.custom_call_id,
    )
    if call is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Matching business call record was not found for webhook event.",
        )

    if call.provider_call_sid is None and event.provider_call_sid:
        call.provider_call_sid = event.provider_call_sid

    dup_ignored, seq_applied = _apply_call_state_update(
        db,
        call=call,
        event_key=event.event_key,
        event_source="WEBHOOK",
        normalized_status=event.normalized_status,
        raw_status=event.raw_status,
        duration_seconds=event.duration_seconds,
        conversation_duration_seconds=event.conversation_duration_seconds,
        recording_url=event.recording_url,
        sanitized_payload=event.sanitized_payload,
        provider=provider,
        settings=settings,
    )
    if not dup_ignored:
        record_audit_log(
            db,
            company_id=call.company_id,
            actor_role="WEBHOOK",
            action="CALL_WEBHOOK_PROCESSED",
            resource_type="business_call",
            resource_id=str(call.id),
            ip_address=ip_res.client_ip or ip_res.peer_ip,
            details={
                "event_type": event.event_type,
                "normalized_status": event.normalized_status,
                "sequence_applied": seq_applied,
                "recording_status": call.recording_status,
            },
        )
        db.commit()

    return WebhookProcessResponse(
        status="ok",
        call_id=call.id,
        normalized_status=call.status,
        duplicate_ignored=dup_ignored,
        sequence_applied=seq_applied,
        recording_status=call.recording_status,
    )


def sync_call_from_provider(
    db: Session,
    *,
    current_user: User,
    call_id: uuid.UUID,
    settings: Settings,
    http_client: httpx.Client | None = None,
    allow_insecure_test_hosts: bool = False,
) -> BusinessCallResponse:
    call = get_authorized_call_entity(
        db, current_user=current_user, call_id=call_id
    )
    if call.provider_name == "AUTHORIZED_DEVICE_SIM":
        emp_map, cust_map = repository.resolve_name_maps(
            db, company_id=current_user.company_id, calls=[call]
        )
        return _to_call_response(
            call,
            employee_name=emp_map.get(call.employee_id),
            customer_name=cust_map.get(call.customer_id),
        )
    if not call.provider_call_sid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Call has no provider CallSid to synchronize.",
        )

    _, cfg = _resolve_company_config(
        db, company_id=call.company_id, settings=settings
    )
    provider = get_telephony_provider(
        call.provider_name,
        settings,
        exotel_subdomain=cfg["exotel_subdomain"],
        http_client=http_client,
        allow_insecure_test_hosts=allow_insecure_test_hosts,
    )
    try:
        res = provider.get_call_status(call.provider_call_sid)
    except TelephonyProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    digest_src = (
        f"sync|{call.provider_call_sid}|{res.normalized_status}|"
        f"{redact_url(res.recording_url) or ''}|{res.duration_seconds or ''}"
    )
    event_key = f"sync_{hashlib.sha256(digest_src.encode('utf-8')).hexdigest()[:28]}"

    _apply_call_state_update(
        db,
        call=call,
        event_key=event_key,
        event_source=("MOCK_SIMULATION" if call.is_simulated else "PROVIDER_SYNC"),
        normalized_status=res.normalized_status,
        raw_status=res.raw_status,
        duration_seconds=res.duration_seconds,
        conversation_duration_seconds=res.conversation_duration_seconds,
        recording_url=res.recording_url,
        sanitized_payload=res.raw_payload,
        provider=provider,
        settings=settings,
    )
    db.commit()

    refreshed = repository.get_call_by_id(
        db, company_id=current_user.company_id, call_id=call.id
    )
    assert refreshed is not None
    emp_map, cust_map = repository.resolve_name_maps(
        db, company_id=current_user.company_id, calls=[refreshed]
    )
    return _to_call_response(
        refreshed,
        employee_name=emp_map.get(refreshed.employee_id),
        customer_name=cust_map.get(refreshed.customer_id),
    )


def get_authorized_call_entity(
    db: Session, *, current_user: User, call_id: uuid.UUID
) -> BusinessCall:
    call = repository.get_call_by_id(
        db, company_id=current_user.company_id, call_id=call_id
    )
    if call is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Business call not found.",
        )
    if (
        current_user.role.name != "ADMIN"
        and call.employee_id != current_user.id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may only view your own business call records.",
        )
    return call


def get_call_detail_response(
    db: Session, *, current_user: User, call_id: uuid.UUID
) -> BusinessCallResponse:
    call = get_authorized_call_entity(
        db, current_user=current_user, call_id=call_id
    )
    emp_map, cust_map = repository.resolve_name_maps(
        db, company_id=current_user.company_id, calls=[call]
    )
    ai_links = (
        _resolve_ai_links_for_calls(
            db, company_id=current_user.company_id, calls=[call]
        )
        if current_user.role.name == "ADMIN"
        else {}
    )
    ai_id, ai_st = ai_links.get(call.id, (None, None))
    return _to_call_response(
        call,
        employee_name=emp_map.get(call.employee_id),
        customer_name=cust_map.get(call.customer_id),
        ai_recording_id=ai_id,
        ai_business_status=ai_st,
    )


def list_calls_paginated(
    db: Session,
    *,
    company_id: uuid.UUID,
    employee_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    recording_status: str | None = None,
    is_simulated: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[BusinessCallResponse], int]:
    rows, total = repository.list_business_calls(
        db,
        company_id=company_id,
        employee_id=employee_id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        search=search,
        page=page,
        page_size=page_size,
    )
    emp_map, cust_map = repository.resolve_name_maps(
        db, company_id=company_id, calls=rows
    )
    ai_links = _resolve_ai_links_for_calls(db, company_id=company_id, calls=rows)
    items = [
        _to_call_response(
            row,
            employee_name=emp_map.get(row.employee_id),
            customer_name=cust_map.get(row.customer_id),
            include_events=False,
            ai_recording_id=ai_links.get(row.id, (None, None))[0],
            ai_business_status=ai_links.get(row.id, (None, None))[1],
        )
        for row in rows
    ]
    return items, total


def get_calling_summary(
    db: Session,
    *,
    company_id: uuid.UUID,
    employee_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    recording_status: str | None = None,
    is_simulated: bool | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    search: str | None = None,
) -> CallingSummaryResponse:
    totals, breakdown = repository.get_calling_summary(
        db,
        company_id=company_id,
        employee_id=employee_id,
        customer_id=customer_id,
        status_filter=status_filter,
        recording_status=recording_status,
        is_simulated=is_simulated,
        date_from=date_from,
        date_to=date_to,
        search=search,
    )
    return CallingSummaryResponse(
        total_calls=totals["total_calls"],
        connected_calls=totals["connected_calls"],
        failed_and_unanswered_calls=totals["failed_and_unanswered_calls"],
        total_conversation_duration_seconds=totals[
            "total_conversation_duration_seconds"
        ],
        total_duration_seconds=totals["total_duration_seconds"],
        available_recordings=totals["available_recordings"],
        failed_recording_downloads=totals["failed_recording_downloads"],
        simulated_calls=totals["simulated_calls"],
        real_calls=totals["real_calls"],
        employee_breakdown=[
            EmployeeCallingSummaryItem(**row) for row in breakdown
        ],
    )


def get_recording_metadata_for_admin(
    db: Session, *, admin_user: User, call_id: uuid.UUID
) -> CallRecordingSummaryResponse:
    call = repository.get_call_by_id(
        db, company_id=admin_user.company_id, call_id=call_id
    )
    if call is None or call.recording is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call recording metadata not found.",
        )
    return CallRecordingSummaryResponse.model_validate(call.recording)


def load_recording_bytes_for_admin(
    db: Session,
    *,
    admin_user: User,
    call_id: uuid.UUID,
    settings: Settings,
    ip_address: str,
    user_agent: str | None,
) -> tuple[CallRecording, bytes]:
    call = repository.get_call_by_id(
        db, company_id=admin_user.company_id, call_id=call_id
    )
    if call is None or call.recording is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call recording not found.",
        )
    rec = call.recording
    if rec.status == "DELETED":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Call recording was removed per retention or compliance policy.",
        )
    if rec.status != "AVAILABLE" or not rec.object_key:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Call recording is not ready for playback (status={rec.status}).",
        )

    storage = get_storage_backend(settings)
    try:
        content = storage.read_bytes(rec.object_key)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Recording audio file is missing from storage.",
        ) from exc

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="RECORDING_ACCESSED",
        resource_type="call_recording",
        resource_id=str(rec.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"business_call_id": str(call.id), "size_bytes": len(content)},
    )
    db.commit()
    return rec, content


def retry_recording_download_for_admin(
    db: Session,
    *,
    admin_user: User,
    call_id: uuid.UUID,
    settings: Settings,
    http_client: httpx.Client | None = None,
    allow_insecure_test_hosts: bool = False,
) -> CallRecordingSummaryResponse:
    return CallRecordingSummaryResponse.model_validate(
        _retry_via_sync(
            db,
            admin_user=admin_user,
            call_id=call_id,
            settings=settings,
            http_client=http_client,
            allow_insecure_test_hosts=allow_insecure_test_hosts,
        )
    )


def _retry_via_sync(
    db: Session,
    *,
    admin_user: User,
    call_id: uuid.UUID,
    settings: Settings,
    http_client: httpx.Client | None = None,
    allow_insecure_test_hosts: bool = False,
) -> CallRecording:
    call = repository.get_call_by_id(
        db, company_id=admin_user.company_id, call_id=call_id
    )
    if call is None or call.recording is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call recording not found.",
        )
    if call.recording.status == "DELETED":
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Deleted recordings cannot be re-downloaded.",
        )
    if call.recording.status == "AVAILABLE":
        return call.recording
    if not call.provider_call_sid:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Call has no provider CallSid to retrieve recording from.",
        )

    _, cfg = _resolve_company_config(
        db, company_id=call.company_id, settings=settings
    )
    provider = get_telephony_provider(
        call.provider_name,
        settings,
        exotel_subdomain=cfg["exotel_subdomain"],
        http_client=http_client,
        allow_insecure_test_hosts=allow_insecure_test_hosts,
    )
    try:
        details = provider.get_call_status(call.provider_call_sid)
    except TelephonyProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc

    if not details.recording_url:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Provider does not report a RecordingUrl for this call yet.",
        )

    rec = _ingest_recording_from_url(
        db,
        call=call,
        recording_url=details.recording_url,
        provider=provider,
        settings=settings,
    )
    db.commit()
    db.refresh(rec)
    return rec


def delete_recording_by_admin(
    db: Session,
    *,
    admin_user: User,
    call_id: uuid.UUID,
    reason: str,
    settings: Settings,
    ip_address: str,
    user_agent: str | None,
) -> CallRecordingSummaryResponse:
    call = repository.get_call_by_id(
        db, company_id=admin_user.company_id, call_id=call_id
    )
    if call is None or call.recording is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Call recording not found.",
        )
    rec = call.recording
    if rec.object_key:
        storage = get_storage_backend(settings)
        storage.delete_object(rec.object_key)
    rec.object_key = None
    rec.status = "DELETED"
    rec.deleted_at = utc_now()
    rec.deleted_by_user_id = admin_user.id
    rec.deletion_reason = reason.strip()
    rec.transcription_status = "NOT_APPLICABLE"
    rec.ai_analysis_status = "NOT_APPLICABLE"
    call.recording_status = "DELETED"
    linked_ai = db.scalars(
        select(AudioRecording).where(
            AudioRecording.call_recording_id == rec.id,
            AudioRecording.company_id == admin_user.company_id,
        )
    ).all()
    for a_rec in linked_ai:
        a_rec.object_key = None
        a_rec.status = "DELETED"
        a_rec.deleted_at = rec.deleted_at
        a_rec.deleted_by_user_id = admin_user.id
        a_rec.deletion_reason = rec.deletion_reason

    record_audit_log(
        db,
        company_id=admin_user.company_id,
        actor_user_id=admin_user.id,
        actor_role=admin_user.role.name,
        action="RECORDING_DELETED",
        resource_type="call_recording",
        resource_id=str(rec.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"business_call_id": str(call.id), "reason": rec.deletion_reason},
    )
    db.commit()
    db.refresh(rec)
    return CallRecordingSummaryResponse.model_validate(rec)


def purge_expired_recordings(
    db: Session,
    *,
    admin_user: User,
    settings: Settings,
    ip_address: str,
    user_agent: str | None,
) -> tuple[int, datetime]:
    now = utc_now()
    expired = repository.list_expired_recordings(
        db, company_id=admin_user.company_id, now=now
    )
    storage = get_storage_backend(settings)
    purged = 0
    for rec in expired:
        if rec.object_key:
            storage.delete_object(rec.object_key)
        rec.object_key = None
        rec.status = "DELETED"
        rec.deleted_at = now
        rec.deleted_by_user_id = admin_user.id
        rec.deletion_reason = "Retention policy expired"
        rec.transcription_status = "NOT_APPLICABLE"
        rec.ai_analysis_status = "NOT_APPLICABLE"
        if rec.business_call is not None:
            rec.business_call.recording_status = "DELETED"
        linked_ai = db.scalars(
            select(AudioRecording).where(
                AudioRecording.call_recording_id == rec.id,
                AudioRecording.company_id == admin_user.company_id,
            )
        ).all()
        for a_rec in linked_ai:
            a_rec.object_key = None
            a_rec.status = "DELETED"
            a_rec.deleted_at = now
            a_rec.deleted_by_user_id = admin_user.id
            a_rec.deletion_reason = "Retention policy expired"
        purged += 1

    if purged > 0:
        record_audit_log(
            db,
            company_id=admin_user.company_id,
            actor_user_id=admin_user.id,
            actor_role=admin_user.role.name,
            action="RECORDINGS_RETENTION_PURGED",
            resource_type="call_recording",
            details={"purged_count": purged, "checked_before": now.isoformat()},
            ip_address=ip_address,
            user_agent=user_agent,
        )
        db.commit()
    return purged, now


def update_device_call_state(
    db: Session,
    *,
    current_user: User,
    call_id: uuid.UUID,
    payload: DeviceCallStateUpdateRequest,
    settings: Settings,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> BusinessCallResponse:
    """Update lifecycle state of an authorized native SIM BusinessCall reported by the employee app."""
    call = get_authorized_call_entity(db, current_user=current_user, call_id=call_id)
    if call.is_simulated or call.provider_name != "AUTHORIZED_DEVICE_SIM":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Device call lifecycle updates are only accepted for AUTHORIZED_DEVICE_SIM calls.",
        )

    status_map = {
        "RINGING": ("RINGING", "DEVICE_SIM_RINGING"),
        "IN_PROGRESS": ("IN_PROGRESS", "DEVICE_SIM_IN_PROGRESS"),
        "COMPLETED": ("COMPLETED", "DEVICE_SIM_COMPLETED"),
        "BUSY": ("BUSY", "DEVICE_SIM_BUSY"),
        "NO_ANSWER": ("NO_ANSWER", "DEVICE_SIM_NO_ANSWER"),
        "CANCELED": ("CANCELED", "DEVICE_SIM_CANCELED"),
        "FAILED": ("FAILED", "DEVICE_SIM_FAILED"),
    }
    normalized_status, raw_status = status_map[payload.status]
    if payload.failure_reason and normalized_status in ("FAILED", "CANCELED", "NO_ANSWER", "BUSY"):
        call.failure_reason = payload.failure_reason.strip()[:500]

    digest_src = (
        f"device_state|{call.id}|{normalized_status}|{payload.duration_seconds or ''}|"
        f"{payload.client_event_key or ''}|{payload.failure_reason or ''}"
    )
    event_key = (
        payload.client_event_key.strip()[:120]
        if payload.client_event_key
        else f"dev_{hashlib.sha256(digest_src.encode('utf-8')).hexdigest()[:28]}"
    )
    provider = get_telephony_provider(call.provider_name, settings)

    _apply_call_state_update(
        db,
        call=call,
        event_key=event_key,
        event_source="DEVICE_CLIENT_REPORT",
        normalized_status=normalized_status,
        raw_status=raw_status,
        duration_seconds=payload.duration_seconds,
        conversation_duration_seconds=(
            payload.conversation_duration_seconds
            if payload.conversation_duration_seconds is not None
            else payload.duration_seconds
        ),
        recording_url=None,
        sanitized_payload={
            "status": payload.status,
            "duration_seconds": payload.duration_seconds,
            "failure_reason": payload.failure_reason,
            "device_info": payload.device_info,
        },
        provider=provider,
        settings=settings,
    )

    if normalized_status in ("FAILED", "CANCELED", "NO_ANSWER", "BUSY") and call.recording_status == "PENDING":
        if call.recording is not None and call.recording.status == "PENDING":
            call.recording.last_error = "Call ended before audio capture."
            call.recording_status = "NONE"

    record_audit_log(
        db,
        company_id=current_user.company_id,
        actor_user_id=current_user.id,
        actor_role=current_user.role.name,
        action="DEVICE_CALL_STATE_UPDATED",
        resource_type="business_call",
        resource_id=str(call.id),
        ip_address=ip_address,
        user_agent=user_agent,
        details={"device_status": payload.status, "normalized_status": normalized_status},
    )
    db.commit()

    refreshed = repository.get_call_by_id(
        db, company_id=current_user.company_id, call_id=call.id
    )
    assert refreshed is not None
    emp_map, cust_map = repository.resolve_name_maps(
        db, company_id=current_user.company_id, calls=[refreshed]
    )
    return _to_call_response(
        refreshed,
        employee_name=emp_map.get(refreshed.employee_id),
        customer_name=cust_map.get(refreshed.customer_id),
    )


def upload_authorized_device_recording(
    db: Session,
    *,
    current_user: User,
    call_id: uuid.UUID,
    settings: Settings,
    file_bytes: bytes,
    original_filename: str | None,
    declared_mime: str | None,
    consent_confirmed: bool,
    expected_sha256: str | None = None,
    recorded_at: datetime | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> DeviceRecordingUploadResponse:
    """Validate and securely ingest an authorized device SIM recording, then queue Phase 6.5 AI."""
    call = get_authorized_call_entity(db, current_user=current_user, call_id=call_id)
    if call.is_simulated or call.provider_name != "AUTHORIZED_DEVICE_SIM":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Device recording uploads are restricted to real AUTHORIZED_DEVICE_SIM business calls.",
        )

    if not consent_confirmed or call.salesperson_notice_acknowledged_at is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Recording consent confirmation and pre-call notice acknowledgement are required.",
        )

    max_size_bytes = min(
        max(1, settings.recording_max_size_bytes),
        max(1, settings.max_audio_upload_mb) * 1024 * 1024,
    )
    max_duration_seconds = float(max(1, settings.max_audio_duration_minutes) * 60)
    probed = probe_and_validate_audio(
        content=file_bytes,
        original_filename=original_filename,
        declared_mime=declared_mime,
        max_size_bytes=max_size_bytes,
        max_duration_seconds=max_duration_seconds,
    )

    if expected_sha256 and expected_sha256.strip().lower() != probed.sha256_checksum.lower():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Uploaded recording integrity check failed (SHA-256 mismatch).",
        )

    existing_rec = call.recording
    if existing_rec is not None:
        if existing_rec.status == "DELETED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This business call recording was deleted by an administrator.",
            )
        if existing_rec.status == "AVAILABLE" and existing_rec.object_key:
            if existing_rec.sha256_checksum == probed.sha256_checksum:
                existing_ai = db.scalar(
                    select(AudioRecording).where(
                        AudioRecording.call_recording_id == existing_rec.id,
                        AudioRecording.company_id == call.company_id,
                    )
                )
                return DeviceRecordingUploadResponse(
                    call_id=call.id,
                    recording_id=existing_rec.id,
                    audio_recording_id=existing_ai.id if existing_ai else None,
                    pipeline_run_id=None,
                    recording_status=call.recording_status,
                    pipeline_status="DEDUPLICATED",
                    deduplicated=True,
                    sha256_checksum=probed.sha256_checksum,
                    duration_seconds=probed.duration_seconds,
                    size_bytes=probed.size_bytes,
                    message="Recording already verified and stored.",
                )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A different recording has already been submitted for this business call.",
            )

    _, cfg = _resolve_company_config(db, company_id=call.company_id, settings=settings)
    storage = get_storage_backend(settings)
    object_key = storage.save_bytes(
        company_id=call.company_id,
        category="call_recordings",
        extension=probed.extension,
        content=file_bytes,
    )

    now = utc_now()
    retention_days = max(1, int(cfg.get("retention_days") or settings.recording_retention_days))
    retention_expires = now + timedelta(days=retention_days)
    duration_int = max(1, round(probed.duration_seconds))

    try:
        rec = existing_rec
        if rec is None:
            rec = CallRecording(
                company_id=call.company_id,
                business_call_id=call.id,
                storage_backend=storage.backend_name,
                recording_channels="dual" if (probed.channels or 1) >= 2 else "single",
            )
            db.add(rec)

        rec.storage_backend = storage.backend_name
        rec.object_key = object_key
        rec.mime_type = probed.mime_type
        rec.size_bytes = probed.size_bytes
        rec.sha256_checksum = probed.sha256_checksum
        rec.duration_seconds = duration_int
        rec.recording_channels = "dual" if (probed.channels or 1) >= 2 else "single"
        rec.status = "AVAILABLE"
        rec.last_error = None
        rec.retention_expires_at = retention_expires
        rec.transcription_status = "QUEUED" if settings.ai_pipeline_enabled else "PENDING_PHASE_6"
        rec.ai_analysis_status = "QUEUED" if settings.ai_pipeline_enabled else "PENDING_PHASE_6"
        db.flush()

        call.recording_status = "STORED"
        if call.status not in TERMINAL_CALL_STATUSES:
            call.status = "COMPLETED"
            call.provider_status_raw = "DEVICE_SIM_RECORDING_UPLOADED"
            if call.ended_at is None:
                call.ended_at = now
        if call.duration_seconds is None or duration_int > call.duration_seconds:
            call.duration_seconds = duration_int
        if call.conversation_duration_seconds is None or duration_int > call.conversation_duration_seconds:
            call.conversation_duration_seconds = duration_int

        emp_map, cust_map = repository.resolve_name_maps(
            db, company_id=call.company_id, calls=[call]
        )
        cust_label = cust_map.get(call.customer_id) or mask_phone_number(call.to_number)
        emp_label = emp_map.get(call.employee_id)
        title_parts = [f"SIM Call - {cust_label}"]
        if emp_label:
            title_parts.append(emp_label)

        audio_rec = AudioRecording(
            company_id=call.company_id,
            uploaded_by_user_id=current_user.id,
            customer_id=call.customer_id,
            employee_id=call.employee_id,
            business_call_id=call.id,
            call_recording_id=rec.id,
            title=" | ".join(title_parts)[:200],
            source_type="AUTHORIZED_DEVICE_RECORDING",
            notes=f"Authorized device SIM recording captured during business call {call.id}.",
            recorded_at=recorded_at or call.initiated_at,
            consent_confirmed=True,
            consent_confirmed_by_user_id=current_user.id,
            consent_confirmed_at=now,
            original_filename=sanitize_display_filename(original_filename),
            storage_backend=storage.backend_name,
            object_key=object_key,
            mime_type=probed.mime_type,
            size_bytes=probed.size_bytes,
            sha256_checksum=probed.sha256_checksum,
            duration_seconds=probed.duration_seconds,
            sample_rate=probed.sample_rate,
            channels=probed.channels,
            status="AVAILABLE",
            retention_expires_at=retention_expires,
        )
        db.add(audio_rec)
        db.flush()

        record_audit_log(
            db,
            company_id=call.company_id,
            actor_user_id=current_user.id,
            actor_role=current_user.role.name,
            action="DEVICE_CALL_RECORDING_UPLOADED",
            resource_type="call_recording",
            resource_id=str(rec.id),
            ip_address=ip_address,
            user_agent=user_agent,
            details={
                "business_call_id": str(call.id),
                "audio_recording_id": str(audio_rec.id),
                "size_bytes": probed.size_bytes,
                "duration_seconds": probed.duration_seconds,
                "sha256_checksum": probed.sha256_checksum,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        try:
            storage.delete_object(object_key)
        except Exception:
            pass
        raise

    pipeline_run_id: uuid.UUID | None = None
    pipeline_status = "PENDING"
    if settings.ai_pipeline_enabled:
        try:
            from app.modules.transcription.pipeline_service import (
                start_complete_pipeline_for_recording,
            )

            run_resp = start_complete_pipeline_for_recording(
                db,
                admin_user=None,
                company_id=call.company_id,
                recording_id=audio_rec.id,
                requested_language="auto",
                force_recompute=False,
                trigger_source="INGESTION_WEBHOOK",
                settings=settings,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            pipeline_run_id = run_resp.id
            pipeline_status = run_resp.overall_status
        except HTTPException as exc:
            # Upload & storage are durably committed; administrator or scheduler can retry pipeline if busy/disabled.
            pipeline_status = f"QUEUED_PENDING_RETRY ({exc.status_code})"

    return DeviceRecordingUploadResponse(
        call_id=call.id,
        recording_id=rec.id,
        audio_recording_id=audio_rec.id,
        pipeline_run_id=pipeline_run_id,
        recording_status=call.recording_status,
        pipeline_status=pipeline_status,
        deduplicated=False,
        sha256_checksum=probed.sha256_checksum,
        duration_seconds=probed.duration_seconds,
        size_bytes=probed.size_bytes,
        message="Recording stored and queued for AI analysis.",
    )
