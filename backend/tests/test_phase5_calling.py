"""Comprehensive Phase 5 Step 1 integration tests for business calling & recordings."""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.api.v1.endpoints.calling import (
    get_allow_insecure_test_recording_hosts,
    get_telephony_http_client,
)
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.session import get_db
from app.main import app
from app.modules.audit.models import AuditLog
from app.modules.calling.models import BusinessCall, CallRecording, CallStatusEvent
from app.modules.calling.provider import build_silent_wav_bytes
from app.modules.crm.models import Customer, Lead
from app.modules.identity.models import Company, EmployeeProfile, User
from app.modules.identity.service import ensure_role


def _seed_calling_tenant(
    db: Session,
    *,
    company_name: str,
    company_slug: str,
    admin_email: str,
    sales_email: str,
    sales_phone: str | None = "+919820011111",
    customer_phone: str = "+919820022222",
    customer_consent: bool = True,
) -> dict[str, Any]:
    comp = Company(name=company_name, slug=company_slug, status="ACTIVE")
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
    other_sales = User(
        company_id=comp.id,
        role_id=sales_role.id,
        email=f"other.{sales_email}",
        password_hash=hash_password("SalesPassword123!"),
        status="ACTIVE",
        is_active=True,
        token_version=1,
    )
    db.add_all([admin, sales, other_sales])
    db.flush()

    db.add_all(
        [
            EmployeeProfile(
                company_id=comp.id,
                user_id=admin.id,
                full_name="Tenant Admin",
                phone="+919820000001",
                designation="Director",
            ),
            EmployeeProfile(
                company_id=comp.id,
                user_id=sales.id,
                full_name="Assigned Executive",
                phone=sales_phone,
                designation="Senior Sales Executive",
            ),
            EmployeeProfile(
                company_id=comp.id,
                user_id=other_sales.id,
                full_name="Other Executive",
                phone="+919820099999",
                designation="Sales Executive",
            ),
        ]
    )

    cust = Customer(
        company_id=comp.id,
        full_name="Rohan Kapoor",
        primary_phone=customer_phone,
        contact_consent=customer_consent,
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
        "other_sales": other_sales,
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


def _make_ip_client(
    db_session_factory: sessionmaker[Session],
    *,
    peer_ip: str,
    tmp_path: Path,
    extra_settings: dict[str, Any] | None = None,
    http_client: httpx.Client | None = None,
    allow_insecure_hosts: bool = False,
) -> TestClient:
    base = get_settings()
    overrides: dict[str, Any] = {
        **base.model_dump(),
        "local_storage_dir": str(tmp_path / "uploads"),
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
    app.dependency_overrides[get_telephony_http_client] = lambda: http_client
    app.dependency_overrides[get_allow_insecure_test_recording_hosts] = (
        lambda: allow_insecure_hosts
    )
    return TestClient(app, client=(peer_ip, 51234))


def test_office_network_enforcement_anti_spoofing_and_crm_on_mobile_data(
    db_session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path
) -> None:
    seed = _seed_calling_tenant(
        db_session,
        company_name="Crest Realty",
        company_slug="crest-realty",
        admin_email="admin@crest.in",
        sales_email="sales@crest.in",
    )

    try:
        office_ip = "203.0.113.25"
        outside_ip = "198.51.100.77"
        trusted_proxy_ip = "10.10.0.5"

        with _make_ip_client(
            db_session_factory, peer_ip=office_ip, tmp_path=tmp_path
        ) as office_client:
            admin_h = _login_headers(office_client, "admin@crest.in", "AdminPassword123!")
            sales_h = _login_headers(office_client, "sales@crest.in", "SalesPassword123!")

            # Overly broad wildcard 0.0.0.0/0 must be rejected
            bad_net = office_client.post(
                "/api/v1/calling/networks",
                json={"label": "Wildcard", "cidr": "0.0.0.0/0"},
                headers=admin_h,
            )
            assert bad_net.status_code == 422

            # Salesperson cannot manage office networks
            assert (
                office_client.post(
                    "/api/v1/calling/networks",
                    json={"label": "Branch", "cidr": "203.0.113.0/24"},
                    headers=sales_h,
                ).status_code
                == 403
            )

            # Admin registers company office CIDR
            created_net = office_client.post(
                "/api/v1/calling/networks",
                json={
                    "label": "Baner Head Office Fiber",
                    "cidr": "203.0.113.0/24",
                    "network_type": "OFFICE_CIDR",
                },
                headers=admin_h,
            )
            assert created_net.status_code == 201, created_net.text
            assert created_net.json()["cidr"] == "203.0.113.0/24"

            # Check eligibility from authorized office IP
            elig_ok = office_client.get(
                f"/api/v1/calling/eligibility?customer_id={seed['customer'].id}",
                headers=sales_h,
            )
            assert elig_ok.status_code == 200
            eb = elig_ok.json()
            assert eb["eligible"] is True
            assert eb["network_authorized"] is True
            assert eb["verified_client_ip"] == office_ip
            assert eb["matched_network_label"] == "Baner Head Office Fiber"
            assert eb["is_simulation_mode"] is True

        # Outside office IP spoofing X-Forwarded-For / X-Wifi-SSID must be rejected
        with _make_ip_client(
            db_session_factory, peer_ip=outside_ip, tmp_path=tmp_path
        ) as outside_client:
            sales_h = _login_headers(outside_client, "sales@crest.in", "SalesPassword123!")
            spoof_headers = {
                **sales_h,
                "X-Forwarded-For": office_ip,
                "X-Real-IP": office_ip,
                "X-Wifi-SSID": "BanerOffice_5G",
            }

            elig_no = outside_client.get(
                f"/api/v1/calling/eligibility?customer_id={seed['customer'].id}",
                headers=spoof_headers,
            )
            assert elig_no.status_code == 200
            assert elig_no.json()["eligible"] is False
            assert elig_no.json()["forwarded_header_ignored"] is True
            assert elig_no.json()["verified_client_ip"] == outside_ip

            blocked_call = outside_client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "lead_id": str(seed["lead"].id),
                    "recording_notice_acknowledged": True,
                },
                headers=spoof_headers,
            )
            assert blocked_call.status_code == 403
            assert blocked_call.json()["detail"]["code"] == "OFFICE_NETWORK_REQUIRED"

            # Ordinary CRM endpoints STILL work on mobile data outside office network
            assert outside_client.get("/api/v1/leads", headers=sales_h).status_code == 200
            assert outside_client.get("/api/v1/customers", headers=sales_h).status_code == 200

        # Trusted reverse proxy extracts right-most non-trusted IP cleanly & blocks left-side spoofing
        with _make_ip_client(
            db_session_factory,
            peer_ip=trusted_proxy_ip,
            tmp_path=tmp_path,
            extra_settings={"trusted_proxy_cidrs": ["10.10.0.0/24"]},
        ) as proxy_client:
            sales_h = _login_headers(proxy_client, "sales@crest.in", "SalesPassword123!")

            # Left IP spoofed by client as office_ip, true remote peer seen by proxy is outside_ip -> BLOCKED
            spoof_via_proxy = proxy_client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "recording_notice_acknowledged": True,
                },
                headers={**sales_h, "X-Forwarded-For": f"{office_ip}, {outside_ip}"},
            )
            assert spoof_via_proxy.status_code == 403

            # Genuine remote peer via trusted proxy is office_ip -> ALLOWED (mock labeled simulated)
            valid_via_proxy = proxy_client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "lead_id": str(seed["lead"].id),
                    "recording_notice_acknowledged": True,
                },
                headers={**sales_h, "X-Forwarded-For": office_ip},
            )
            assert valid_via_proxy.status_code == 201, valid_via_proxy.text
            call_body = valid_via_proxy.json()
            assert call_body["is_simulated"] is True
            assert "Simulated" in (call_body["simulation_disclaimer"] or "")
            assert call_body["network_verification_status"] == "VERIFIED_PROXY_IP"
            assert call_body["verified_client_ip"] == office_ip
    finally:
        app.dependency_overrides.clear()


def test_exotel_click_to_call_webhooks_out_of_order_recording_and_admin_access(
    db_session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path
) -> None:
    seed_a = _seed_calling_tenant(
        db_session,
        company_name="Skyline Builders",
        company_slug="skyline-builders",
        admin_email="admin@skyline.in",
        sales_email="sales@skyline.in",
    )
    seed_b = _seed_calling_tenant(
        db_session,
        company_name="Horizon Homes",
        company_slug="horizon-homes",
        admin_email="admin@horizon.in",
        sales_email="sales@horizon.in",
    )

    exotel_calls_log: list[dict[str, Any]] = []
    wav_bytes = build_silent_wav_bytes()
    download_attempt_counter = {"count": 0, "fail_until": 1}

    def _exotel_transport(request: httpx.Request) -> httpx.Response:
        url_str = str(request.url)
        if request.method == "POST" and "/Calls/connect.json" in url_str:
            exotel_calls_log.append(
                {"url": url_str, "auth": request.headers.get("authorization"), "body": request.content.decode()}
            )
            return httpx.Response(
                200,
                json={
                    "RestException": None,
                    "Call": {
                        "Sid": "exo_sid_001",
                        "Status": "queued",
                        "From": "+919820011111",
                        "To": "+919820022222",
                    },
                },
            )
        if request.method == "GET" and "/Calls/exo_sid_001.json" in url_str:
            return httpx.Response(
                200,
                json={
                    "Call": {
                        "Sid": "exo_sid_001",
                        "Status": "completed",
                        "Duration": "45",
                        "ConversationDuration": "32",
                        "RecordingUrl": "https://recordings.in.exotel.com/test/exo_sid_001.wav",
                    }
                },
            )
        if request.method == "GET" and "recordings.in.exotel.com" in url_str:
            download_attempt_counter["count"] += 1
            # Fail once cleanly to verify retryable download & recovery
            if download_attempt_counter["count"] <= download_attempt_counter["fail_until"]:
                return httpx.Response(503, text="Upstream busy")
            assert request.headers.get("authorization", "").startswith("Basic ")
            return httpx.Response(
                200,
                content=wav_bytes,
                headers={"Content-Type": "audio/wav"},
            )
        return httpx.Response(404, json={"message": "Not mocked"})

    mock_http = httpx.Client(transport=httpx.MockTransport(_exotel_transport))
    webhook_token = "exo-hook-secret-123"
    hmac_secret = "exo-hmac-secret-456"

    exotel_settings = {
        "telephony_provider": "exotel",
        "telephony_public_base_url": "https://api.buildguard.example",
        "exotel_account_sid": "skyline_sid",
        "exotel_api_key": "exotel_test_key_never_expose",
        "exotel_api_token": "exotel_test_tok_never_expose",
        "exotel_caller_id": "+918045678900",
        "exotel_flow_url": "http://my.exotel.com/skyline_sid/exoml/start_voice/101",
        "exotel_kyc_verified": True,
        "exotel_webhook_token": webhook_token,
        "exotel_webhook_hmac_secret": hmac_secret,
        "recording_download_max_retries": 3,
    }

    try:
        with _make_ip_client(
            db_session_factory,
            peer_ip="203.0.113.10",
            tmp_path=tmp_path,
            extra_settings=exotel_settings,
            http_client=mock_http,
        ) as client:
            admin_a = _login_headers(client, "admin@skyline.in", "AdminPassword123!")
            sales_a = _login_headers(client, "sales@skyline.in", "SalesPassword123!")
            other_sales_a = _login_headers(client, "other.sales@skyline.in", "SalesPassword123!")
            admin_b = _login_headers(client, "admin@horizon.in", "AdminPassword123!")

            # Configure office IP & verify config never exposes secrets
            assert (
                client.post(
                    "/api/v1/calling/networks",
                    json={"label": "HQ", "cidr": "203.0.113.10/32"},
                    headers=admin_a,
                ).status_code
                == 201
            )
            cfg_resp = client.get("/api/v1/calling/config", headers=admin_a)
            assert cfg_resp.status_code == 200
            cfg_text = cfg_resp.text
            assert "exotel_test_key_never_expose" not in cfg_text
            assert "exotel_test_tok_never_expose" not in cfg_text
            assert cfg_resp.json()["exotel_credentials_configured"] is True
            assert cfg_resp.json()["is_simulation_mode"] is False

            # Unassigned salesperson in same company must be blocked from calling customer
            unassigned_call = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed_a["customer"].id),
                    "recording_notice_acknowledged": True,
                },
                headers=other_sales_a,
            )
            assert unassigned_call.status_code == 404

            # Calling without notice acknowledgement rejected
            no_ack = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed_a["customer"].id),
                    "recording_notice_acknowledged": False,
                },
                headers=sales_a,
            )
            assert no_ack.status_code == 400

            # Initiate call with idempotency key
            idem_payload = {
                "customer_id": str(seed_a["customer"].id),
                "lead_id": str(seed_a["lead"].id),
                "idempotency_key": "call-btn-click-001",
                "recording_notice_acknowledged": True,
            }
            call_resp = client.post(
                "/api/v1/calling/calls", json=idem_payload, headers=sales_a
            )
            assert call_resp.status_code == 201, call_resp.text
            call_data = call_resp.json()
            call_id = call_data["id"]
            assert call_data["is_simulated"] is False
            assert call_data["provider_name"] == "EXOTEL"
            assert call_data["provider_call_sid"] == "exo_sid_001"
            assert call_data["status"] == "QUEUED"
            assert call_data["deduplicated"] is False
            assert len(exotel_calls_log) == 1
            assert "CallerId=%2B918045678900" in exotel_calls_log[0]["body"]
            assert "RecordingChannels=dual" in exotel_calls_log[0]["body"]

            # Duplicate request with same idempotency_key returns existing call without calling Exotel again
            dup_idem = client.post(
                "/api/v1/calling/calls", json=idem_payload, headers=sales_a
            )
            assert dup_idem.status_code == 201
            assert dup_idem.json()["id"] == call_id
            assert dup_idem.json()["deduplicated"] is True
            assert len(exotel_calls_log) == 1

            # Duplicate active call WITHOUT same idempotency key is rejected (409)
            active_dup = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed_a["customer"].id),
                    "idempotency_key": "different-key-002",
                    "recording_notice_acknowledged": True,
                },
                headers=sales_a,
            )
            assert active_dup.status_code == 409

            # Test invalid webhook authentication rejection
            hook_body = json.dumps(
                {
                    "CallSid": "exo_sid_001",
                    "CustomField": call_id,
                    "Status": "completed",
                    "EventType": "terminal",
                    "Duration": 45,
                    "ConversationDuration": 32,
                    "RecordingUrl": "https://recordings.in.exotel.com/test/exo_sid_001.wav",
                    "StartTime": "2026-12-06 18:00:00",
                    "EndTime": "2026-12-06 18:00:45",
                }
            ).encode("utf-8")

            bad_hook = client.post(
                f"/api/v1/calling/webhooks/exotel?token={webhook_token}",
                content=hook_body,
                headers={"Content-Type": "application/json", "X-Exotel-Signature": "sha256=wrong"},
            )
            assert bad_hook.status_code == 401

            # Valid signed webhook advances call to COMPLETED and downloads recording cleanly (after transient 503 retry!)
            sig_hex = hmac.new(hmac_secret.encode("utf-8"), hook_body, hashlib.sha256).hexdigest()
            ok_hook = client.post(
                f"/api/v1/calling/webhooks/exotel?token={webhook_token}",
                content=hook_body,
                headers={"Content-Type": "application/json", "X-Exotel-Signature": f"sha256={sig_hex}"},
            )
            assert ok_hook.status_code == 200, ok_hook.text
            assert ok_hook.json()["normalized_status"] == "COMPLETED"
            assert ok_hook.json()["recording_status"] == "STORED"
            assert ok_hook.json()["duplicate_ignored"] is False
            assert download_attempt_counter["count"] == 2

            # Duplicate webhook delivery is idempotently ignored
            dup_hook = client.post(
                f"/api/v1/calling/webhooks/exotel?token={webhook_token}",
                content=hook_body,
                headers={"Content-Type": "application/json", "X-Exotel-Signature": f"sha256={sig_hex}"},
            )
            assert dup_hook.status_code == 200
            assert dup_hook.json()["duplicate_ignored"] is True

            # Out-of-order stale 'ringing' webhook must NOT regress COMPLETED status
            stale_body = json.dumps(
                {
                    "CallSid": "exo_sid_001",
                    "Status": "ringing",
                    "EventType": "ringing",
                    "StartTime": "2026-12-06 17:59:50",
                }
            ).encode("utf-8")
            stale_sig = hmac.new(hmac_secret.encode("utf-8"), stale_body, hashlib.sha256).hexdigest()
            stale_hook = client.post(
                f"/api/v1/calling/webhooks/exotel?token={webhook_token}",
                content=stale_body,
                headers={"Content-Type": "application/json", "X-Exotel-Signature": f"sha256={stale_sig}"},
            )
            assert stale_hook.status_code == 200
            assert stale_hook.json()["sequence_applied"] is False
            assert stale_hook.json()["normalized_status"] == "COMPLETED"

            # Salesperson can read own call history, CANNOT access recording metadata/stream or other company
            assert len(client.get("/api/v1/calling/calls/my", headers=sales_a).json()["items"]) == 1
            assert client.get(f"/api/v1/calling/calls/{call_id}", headers=other_sales_a).status_code == 403
            assert client.get(f"/api/v1/calling/calls/{call_id}/recording", headers=sales_a).status_code == 403
            assert client.get(f"/api/v1/calling/calls/{call_id}/recording/stream", headers=sales_a).status_code == 403

            # Cross-company admin B blocked from reading call or recording
            assert client.get(f"/api/v1/calling/calls/{call_id}", headers=admin_b).status_code == 404
            assert client.get(f"/api/v1/calling/calls/{call_id}/recording/stream", headers=admin_b).status_code == 404

            # Company A Admin CAN view metadata (with Phase 6 prep status) and stream full + Range bytes
            rec_meta = client.get(f"/api/v1/calling/calls/{call_id}/recording", headers=admin_a)
            assert rec_meta.status_code == 200
            rm = rec_meta.json()
            assert rm["status"] == "AVAILABLE"
            assert rm["transcription_status"] == "PENDING_PHASE_6"
            assert rm["ai_analysis_status"] == "PENDING_PHASE_6"
            assert rm["sha256_checksum"] == hashlib.sha256(wav_bytes).hexdigest()

            full_stream = client.get(f"/api/v1/calling/calls/{call_id}/recording/stream", headers=admin_a)
            assert full_stream.status_code == 200
            assert full_stream.content == wav_bytes
            assert full_stream.headers["accept-ranges"] == "bytes"

            partial_stream = client.get(
                f"/api/v1/calling/calls/{call_id}/recording/stream",
                headers={**admin_a, "Range": "bytes=0-15"},
            )
            assert partial_stream.status_code == 206
            assert partial_stream.content == wav_bytes[:16]

            # Retention deletion deletes file & rejects later playback (410 Gone)
            del_resp = client.request(
                "DELETE",
                f"/api/v1/calling/calls/{call_id}/recording",
                json={"reason": "Test compliance cleanup"},
                headers=admin_a,
            )
            assert del_resp.status_code == 200
            assert del_resp.json()["status"] == "DELETED"
            assert client.get(f"/api/v1/calling/calls/{call_id}/recording/stream", headers=admin_a).status_code == 410
    finally:
        mock_http.close()
        app.dependency_overrides.clear()


def test_provider_failure_recording_download_failure_retry_and_disabled_employee(
    db_session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path
) -> None:
    seed = _seed_calling_tenant(
        db_session,
        company_name="Pinnacle Estates",
        company_slug="pinnacle-estates",
        admin_email="admin@pinnacle.in",
        sales_email="sales@pinnacle.in",
    )

    state = {"mode": "fail_init", "recording_ok": False}
    wav_bytes = build_silent_wav_bytes()

    def _flaky_transport(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/Calls/connect.json" in url:
            if state["mode"] == "fail_init":
                return httpx.Response(
                    500,
                    json={"RestException": {"Status": 500, "Message": "Carrier trunk error"}},
                )
            return httpx.Response(
                200,
                json={"Call": {"Sid": "exo_retry_002", "Status": "queued"}},
            )
        if "/Calls/exo_retry_002.json" in url:
            return httpx.Response(
                200,
                json={
                    "Call": {
                        "Sid": "exo_retry_002",
                        "Status": "completed",
                        "Duration": 30,
                        "RecordingUrl": "https://recordings.in.exotel.com/test/exo_retry_002.wav",
                    }
                },
            )
        if "recordings.in.exotel.com" in url:
            if not state["recording_ok"]:
                return httpx.Response(502, text="Storage timeout")
            return httpx.Response(200, content=wav_bytes, headers={"Content-Type": "audio/wav"})
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(_flaky_transport))
    settings_override = {
        "telephony_provider": "exotel",
        "exotel_account_sid": "pin_sid",
        "exotel_api_key": "pin_key",
        "exotel_api_token": "pin_tok",
        "exotel_caller_id": "+918045678901",
        "exotel_flow_url": "http://my.exotel.com/pin_sid/exoml/start_voice/102",
        "exotel_kyc_verified": True,
        "exotel_webhook_token": "hook-tok",
        "recording_download_max_retries": 2,
    }

    try:
        with _make_ip_client(
            db_session_factory,
            peer_ip="203.0.113.50",
            tmp_path=tmp_path,
            extra_settings=settings_override,
            http_client=mock_http,
        ) as client:
            admin_h = _login_headers(client, "admin@pinnacle.in", "AdminPassword123!")
            sales_h = _login_headers(client, "sales@pinnacle.in", "SalesPassword123!")
            assert (
                client.post(
                    "/api/v1/calling/networks",
                    json={"label": "HQ", "cidr": "203.0.113.50/32"},
                    headers=admin_h,
                ).status_code
                == 201
            )

            # 1. Provider API failure records clean FAILED BusinessCall without leaking secrets
            failed_call = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "recording_notice_acknowledged": True,
                },
                headers=sales_h,
            )
            assert failed_call.status_code == 502
            assert "pin_tok" not in failed_call.text

            with db_session_factory() as check_db:
                failed_row = check_db.scalar(
                    select(BusinessCall).where(BusinessCall.company_id == seed["company"].id)
                )
                assert failed_row is not None
                assert failed_row.status == "FAILED"
                assert "Carrier trunk error" in (failed_row.failure_reason or "")

            # 2. Succeed initiate -> recording fetch fails -> FAILED_DOWNLOAD -> later retry recovers cleanly!
            state["mode"] = "ok_init"
            ok_call = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "recording_notice_acknowledged": True,
                },
                headers=sales_h,
            )
            assert ok_call.status_code == 201
            call_id = ok_call.json()["id"]

            sync_failed_rec = client.post(
                f"/api/v1/calling/calls/{call_id}/sync", headers=admin_h
            )
            assert sync_failed_rec.status_code == 200
            assert sync_failed_rec.json()["status"] == "COMPLETED"
            assert sync_failed_rec.json()["recording_status"] == "FAILED_DOWNLOAD"
            assert sync_failed_rec.json()["recording"]["status"] == "FAILED_DOWNLOAD"
            assert sync_failed_rec.json()["recording"]["download_attempts"] == 2

            # Retry once provider storage recovers
            state["recording_ok"] = True
            retry_resp = client.post(
                f"/api/v1/calling/calls/{call_id}/recording/retry-download",
                headers=admin_h,
            )
            assert retry_resp.status_code == 200
            assert retry_resp.json()["status"] == "AVAILABLE"

            # 3. Expire retention date and verify purge cleanup
            with db_session_factory() as exp_db:
                rec_row = exp_db.scalar(
                    select(CallRecording).where(CallRecording.business_call_id == uuid.UUID(call_id))
                )
                assert rec_row is not None
                rec_row.retention_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
                exp_db.commit()

            purge_resp = client.post(
                "/api/v1/calling/recordings/purge-expired", headers=admin_h
            )
            assert purge_resp.status_code == 200
            assert purge_resp.json()["purged_count"] == 1

            # 4. Disabled salesperson immediately blocked from calling endpoints
            assert (
                client.patch(
                    f"/api/v1/employees/{seed['sales'].id}/status",
                    json={"status": "DISABLED"},
                    headers=admin_h,
                ).status_code
                == 200
            )
            assert (
                client.get("/api/v1/calling/eligibility", headers=sales_h).status_code
                == 401
            )
            assert (
                client.post(
                    "/api/v1/calling/calls",
                    json={
                        "customer_id": str(seed["customer"].id),
                        "recording_notice_acknowledged": True,
                    },
                    headers=sales_h,
                ).status_code
                == 401
            )
    finally:
        mock_http.close()
        app.dependency_overrides.clear()


def test_storage_failure_presigned_s3_header_safety_fail_closed_webhook_and_rate_limit(
    db_session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path, monkeypatch
) -> None:
    seed = _seed_calling_tenant(
        db_session,
        company_name="Summit Properties",
        company_slug="summit-properties",
        admin_email="admin@summit.in",
        sales_email="sales@summit.in",
    )

    s3_auth_headers: list[str | None] = []
    wav_bytes = build_silent_wav_bytes()

    def _s3_transport(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/Calls/connect.json" in url:
            return httpx.Response(
                200, json={"Call": {"Sid": "exo_s3_003", "Status": "queued"}}
            )
        if "s3.ap-southeast-1.amazonaws.com" in url:
            s3_auth_headers.append(request.headers.get("authorization"))
            return httpx.Response(200, content=wav_bytes, headers={"Content-Type": "audio/wav"})
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(_s3_transport))

    # 1. Fail-closed webhook when NO token/HMAC/CIDR is configured
    try:
        with _make_ip_client(
            db_session_factory,
            peer_ip="203.0.113.60",
            tmp_path=tmp_path,
            extra_settings={"telephony_provider": "exotel"},
            http_client=mock_http,
        ) as unconfigured_client:
            closed_hook = unconfigured_client.post(
                "/api/v1/calling/webhooks/exotel",
                json={"CallSid": "exo_s3_003", "Status": "completed"},
            )
            assert closed_hook.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # 2. Recording storage failure during save_bytes + rate limiting + presigned S3 omitting Basic Auth
    settings_ok = {
        "telephony_provider": "exotel",
        "exotel_account_sid": "sum_sid",
        "exotel_api_key": "sum_key",
        "exotel_api_token": "sum_tok",
        "exotel_caller_id": "+918045678902",
        "exotel_flow_url": "http://my.exotel.com/sum_sid/exoml/start_voice/103",
        "exotel_kyc_verified": True,
        "exotel_webhook_token": "sum-hook-tok",
        "call_initiation_rate_limit_attempts": 1,
        "call_initiation_rate_limit_window_seconds": 60,
    }
    try:
        with _make_ip_client(
            db_session_factory,
            peer_ip="203.0.113.60",
            tmp_path=tmp_path,
            extra_settings=settings_ok,
            http_client=mock_http,
        ) as client:
            admin_h = _login_headers(client, "admin@summit.in", "AdminPassword123!")
            sales_h = _login_headers(client, "sales@summit.in", "SalesPassword123!")
            assert (
                client.post(
                    "/api/v1/calling/networks",
                    json={"label": "HQ", "cidr": "203.0.113.60/32"},
                    headers=admin_h,
                ).status_code
                == 201
            )

            first_call = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "recording_notice_acknowledged": True,
                },
                headers=sales_h,
            )
            assert first_call.status_code == 201
            call_id = first_call.json()["id"]

            # Second attempt immediately triggers 429 rate limit
            rate_limited = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "recording_notice_acknowledged": True,
                },
                headers=sales_h,
            )
            assert rate_limited.status_code == 429

            # Simulate local disk write error cleanly without crashing webhook
            from app.core.storage import LocalStorageBackend

            def _raise_disk_err(*args, **kwargs):
                raise OSError("Simulated disk full error")

            monkeypatch.setattr(LocalStorageBackend, "save_bytes", _raise_disk_err)
            presigned_url = (
                "https://s3.ap-southeast-1.amazonaws.com/exotel-rec/exo_s3_003.wav"
                "?X-Amz-Signature=abc123&X-Amz-Expires=600"
            )
            hook_resp = client.post(
                "/api/v1/calling/webhooks/exotel?token=sum-hook-tok",
                json={
                    "CallSid": "exo_s3_003",
                    "Status": "completed",
                    "EventType": "terminal",
                    "PreSignedRecordingUrl": presigned_url,
                },
            )
            assert hook_resp.status_code == 200
            assert hook_resp.json()["normalized_status"] == "COMPLETED"
            assert hook_resp.json()["recording_status"] == "FAILED_DOWNLOAD"
            # Presigned S3 URL must NOT receive Exotel Basic Auth credentials across all 3 retry attempts
            assert s3_auth_headers == [None, None, None]

            detail = client.get(f"/api/v1/calling/calls/{call_id}", headers=admin_h).json()
            assert detail["recording"]["status"] == "FAILED_DOWNLOAD"
            assert "Simulated disk full error" in (detail["recording"]["last_error"] or "")
    finally:
        mock_http.close()
        app.dependency_overrides.clear()


def test_calling_summary_filters_employee_phone_and_exotel_safety_gates(
    db_session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path
) -> None:
    seed = _seed_calling_tenant(
        db_session,
        company_name="Metro Developers",
        company_slug="metro-developers",
        admin_email="admin@metro.in",
        sales_email="sales@metro.in",
        sales_phone=None,  # Missing employee mobile initially
    )
    # Assign a second customer to other_sales so employee breakdown has multiple rows
    cust2 = Customer(
        company_id=seed["company"].id,
        full_name="Ananya Sharma",
        primary_phone="+919820033333",
        contact_consent=True,
        created_by_user_id=seed["admin"].id,
    )
    db_session.add(cust2)
    db_session.flush()
    db_session.add(
        Lead(
            company_id=seed["company"].id,
            customer_id=cust2.id,
            assigned_to_user_id=seed["other_sales"].id,
            assigned_by_user_id=seed["admin"].id,
            status="NEW",
            priority="MEDIUM",
            created_by_user_id=seed["admin"].id,
        )
    )
    db_session.commit()

    try:
        with _make_ip_client(
            db_session_factory,
            peer_ip="203.0.113.80",
            tmp_path=tmp_path,
            extra_settings={
                "telephony_provider": "mock",
                "exotel_account_sid": "met_sid",
                "exotel_api_key": "met_key",
                "exotel_api_token": "met_tok",
                "exotel_webhook_token": "met-hook",
            },
        ) as client:
            admin_h = _login_headers(client, "admin@metro.in", "AdminPassword123!")
            sales_h = _login_headers(client, "sales@metro.in", "SalesPassword123!")
            other_h = _login_headers(client, "other.sales@metro.in", "SalesPassword123!")

            assert (
                client.post(
                    "/api/v1/calling/networks",
                    json={"label": "HQ", "cidr": "203.0.113.80/32"},
                    headers=admin_h,
                ).status_code
                == 201
            )

            # 1. Config readiness lists invalid missing employee phone & allows admin to update it
            cfg_before = client.get("/api/v1/calling/config", headers=admin_h).json()
            assert cfg_before["exotel_ready_for_production"] is False
            readiness_map = {
                item["email"]: item for item in cfg_before["employee_phone_readiness"]
            }
            assert readiness_map["sales@metro.in"]["valid"] is False

            # Update salesperson phone via PATCH /employees/{id}/phone
            upd_phone = client.patch(
                f"/api/v1/employees/{seed['sales'].id}/phone",
                json={"phone": "9820011111"},
                headers=admin_h,
            )
            assert upd_phone.status_code == 200
            assert upd_phone.json()["phone"] == "+919820011111"

            # 2. Live EXOTEL cannot be enabled when KYC is unverified or IN_APP_ONLY notice is selected
            block_no_kyc = client.put(
                "/api/v1/calling/config",
                json={
                    "provider_name": "EXOTEL",
                    "is_enabled": True,
                    "kyc_verified": False,
                    "caller_id_number": "+918045678900",
                    "recording_enabled": True,
                    "recording_notice_mode": "EXOTEL_FLOW_GREETING",
                    "flow_app_id": "999",
                },
                headers=admin_h,
            )
            assert block_no_kyc.status_code == 400
            assert "KYC" in block_no_kyc.json()["detail"]

            block_in_app_only = client.put(
                "/api/v1/calling/config",
                json={
                    "provider_name": "EXOTEL",
                    "is_enabled": True,
                    "kyc_verified": True,
                    "caller_id_number": "+918045678900",
                    "recording_enabled": True,
                    "recording_notice_mode": "IN_APP_ONLY",
                },
                headers=admin_h,
            )
            assert block_in_app_only.status_code == 400
            assert "Salesperson in-app acknowledgement alone" in block_in_app_only.json()["detail"]

            # 3. Run two simulated calls across two employees & sync one to COMPLETED + STORED
            c1 = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(seed["customer"].id),
                    "recording_notice_acknowledged": True,
                },
                headers=sales_h,
            )
            assert c1.status_code == 201
            call1_id = c1.json()["id"]
            assert client.post(f"/api/v1/calling/calls/{call1_id}/sync", headers=sales_h).status_code == 200

            c2 = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": str(cust2.id),
                    "recording_notice_acknowledged": True,
                },
                headers=other_h,
            )
            assert c2.status_code == 201

            # Verify pagination size=1 still sees complete DB metrics via /calling/summary
            paged = client.get("/api/v1/calling/calls?page_size=1&page=1", headers=admin_h).json()
            assert len(paged["items"]) == 1
            assert paged["total"] == 2

            summary = client.get("/api/v1/calling/summary", headers=admin_h).json()
            assert summary["total_calls"] == 2
            assert summary["connected_calls"] == 1
            assert summary["available_recordings"] == 1
            assert summary["simulated_calls"] == 2
            assert summary["real_calls"] == 0
            assert summary["total_conversation_duration_seconds"] == 8
            assert len(summary["employee_breakdown"]) == 2

            # Filter search & status on /calls and /calls/my
            search_sharma = client.get(
                "/api/v1/calling/calls?search=Ananya", headers=admin_h
            ).json()
            assert search_sharma["total"] == 1
            assert search_sharma["items"][0]["customer_name"] == "Ananya Sharma"

            my_completed = client.get(
                "/api/v1/calling/calls/my?status=COMPLETED&search=Rohan", headers=sales_h
            ).json()
            assert my_completed["total"] == 1
            assert my_completed["items"][0]["id"] == call1_id
    finally:
        app.dependency_overrides.clear()


