"""Phase 5.3 integration tests: independent salesperson customers, privacy-safe duplicates & mandatory recording."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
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
from app.modules.identity.models import Company, EmployeeProfile, User
from app.modules.identity.service import ensure_role


def _seed_tenant(
    db: Session,
    *,
    company_name: str,
    company_slug: str,
    admin_email: str,
    sales1_email: str,
    sales2_email: str,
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
    sales1 = User(
        company_id=comp.id,
        role_id=sales_role.id,
        email=sales1_email,
        password_hash=hash_password("SalesPassword123!"),
        status="ACTIVE",
        is_active=True,
        token_version=1,
    )
    sales2 = User(
        company_id=comp.id,
        role_id=sales_role.id,
        email=sales2_email,
        password_hash=hash_password("SalesPassword123!"),
        status="ACTIVE",
        is_active=True,
        token_version=1,
    )
    db.add_all([admin, sales1, sales2])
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
                user_id=sales1.id,
                full_name="Riya Kulkarni",
                phone="+919820011111",
                designation="Sales Executive",
            ),
            EmployeeProfile(
                company_id=comp.id,
                user_id=sales2.id,
                full_name="Kabir Deshmukh",
                phone="+919820022222",
                designation="Sales Executive",
            ),
        ]
    )
    db.commit()
    return {"company": comp, "admin": admin, "sales1": sales1, "sales2": sales2}


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "client_type": "MOBILE_APP"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _make_client(
    db_session_factory: sessionmaker[Session],
    *,
    peer_ip: str,
    tmp_path: Path,
    extra_settings: dict[str, Any] | None = None,
    http_client: httpx.Client | None = None,
    allow_insecure_hosts: bool = False,
) -> TestClient:
    base = get_settings()
    data = base.model_dump()
    data.update(
        {
            "local_storage_dir": str(tmp_path),
            "trusted_proxy_cidrs": [],
            "telephony_provider": "mock",
        }
    )
    if extra_settings:
        data.update(extra_settings)
    custom = Settings(**data)

    def _override_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: custom
    app.dependency_overrides[get_telephony_http_client] = lambda: http_client
    app.dependency_overrides[get_allow_insecure_test_recording_hosts] = (
        lambda: allow_insecure_hosts
    )
    return TestClient(app, client=(peer_ip, 51234))


def test_independent_salesperson_customer_ownership_duplicates_reassignment_and_save_and_call(
    db_session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path
) -> None:
    alpha = _seed_tenant(
        db_session,
        company_name="Skyline Realty",
        company_slug="skyline-realty-53",
        admin_email="admin@skyline53.in",
        sales1_email="riya@skyline53.in",
        sales2_email="kabir@skyline53.in",
    )
    beta = _seed_tenant(
        db_session,
        company_name="Apex Homes",
        company_slug="apex-homes-53",
        admin_email="admin@apex53.in",
        sales1_email="sara@apex53.in",
        sales2_email="dev@apex53.in",
    )

    try:
        office_ip = "203.0.113.45"
        outside_ip = "198.51.100.88"

        with _make_client(
            db_session_factory, peer_ip=office_ip, tmp_path=tmp_path
        ) as client:
            admin_h = _login(client, "admin@skyline53.in", "AdminPassword123!")
            riya_h = _login(client, "riya@skyline53.in", "SalesPassword123!")
            kabir_h = _login(client, "kabir@skyline53.in", "SalesPassword123!")
            beta_h = _login(client, "sara@apex53.in", "SalesPassword123!")

            # Create project & register office CIDR for calling
            proj = client.post(
                "/api/v1/projects",
                json={
                    "name": "Skyline Emerald",
                    "code": "SKY-53",
                    "address": "Baner",
                    "city": "Pune",
                    "state": "Maharashtra",
                    "pin_code": "411045",
                    "project_type": "RESIDENTIAL",
                    "status": "UNDER_CONSTRUCTION",
                    "construction_progress_percent": "40.00",
                    "is_published": True,
                },
                headers=admin_h,
            )
            assert proj.status_code == 201
            project_id = proj.json()["id"]

            assert (
                client.post(
                    "/api/v1/calling/networks",
                    json={"label": "HQ Office", "cidr": f"{office_ip}/32"},
                    headers=admin_h,
                ).status_code
                == 201
            )

            # 1. Salesperson creates customer independently (minimal or detailed)
            follow_up = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
            create_resp = client.post(
                "/api/v1/customers",
                json={
                    "full_name": "Vikram Kulkarni",
                    "primary_phone": "9820055566",
                    "alternate_phone": "+919820055577",
                    "preferred_location": "Baner",
                    "preferred_property_type": "3 BHK",
                    "budget_min": "8500000",
                    "budget_max": "11000000",
                    "purchase_purpose": "SELF_USE",
                    "expected_purchase_timeline": "1-3 Months",
                    "interested_project_id": project_id,
                    "requirements": "East facing high floor",
                    "notes": "Met at Baner site office",
                    "next_follow_up_at": follow_up,
                    "priority": "HIGH",
                    "source": "WALK_IN",
                    "contact_consent": True,
                    "preferred_channel": "PHONE",
                },
                headers=riya_h,
            )
            assert create_resp.status_code == 201, create_resp.text
            cust = create_resp.json()
            cust_id = cust["id"]
            lead_id = cust["initial_lead_id"]
            assert cust["primary_phone"] == "+919820055566"
            assert cust["alternate_phone"] == "+919820055577"
            assert cust["created_by_user_id"] == str(alpha["sales1"].id)
            assert cust["assigned_to_user_id"] == str(alpha["sales1"].id)
            assert cust["purchase_purpose"] == "SELF_USE"
            assert cust["expected_purchase_timeline"] == "1-3 Months"
            assert lead_id is not None

            # Cannot assign self-created customer to peer salesperson
            spoof_assign = client.post(
                "/api/v1/customers",
                json={
                    "full_name": "Spoof Target",
                    "primary_phone": "+919820099900",
                    "assigned_to_user_id": str(alpha["sales2"].id),
                },
                headers=riya_h,
            )
            assert spoof_assign.status_code == 403

            # 2. Immediately visible in Admin Customers, Leads & Dashboard Summary + Riya's lists
            admin_custs = client.get("/api/v1/customers", headers=admin_h).json()
            assert admin_custs["total"] == 1
            assert admin_custs["items"][0]["created_by_name"] == "Riya Kulkarni"
            assert admin_custs["items"][0]["assigned_to_name"] == "Riya Kulkarni"

            admin_leads = client.get("/api/v1/leads", headers=admin_h).json()
            assert admin_leads["total"] == 1
            assert admin_leads["items"][0]["assigned_to_user_id"] == str(alpha["sales1"].id)

            riya_custs = client.get("/api/v1/customers", headers=riya_h).json()
            assert riya_custs["total"] == 1
            assert riya_custs["items"][0]["id"] == cust_id

            # 3. Tenant & peer isolation: Kabir & Beta company blocked cleanly
            assert client.get(f"/api/v1/customers/{cust_id}", headers=kabir_h).status_code == 404
            assert client.get(f"/api/v1/leads/{lead_id}", headers=kabir_h).status_code == 404
            assert client.patch(
                f"/api/v1/customers/{cust_id}",
                json={"notes": "Unauthorized edit"},
                headers=kabir_h,
            ).status_code == 404
            assert client.get(f"/api/v1/customers/{cust_id}", headers=beta_h).status_code == 404

            # 4. Company-level duplicate detection: Kabir sees NO private data of Riya's customer
            dup_peer = client.post(
                "/api/v1/customers",
                json={"full_name": "Someone Else", "primary_phone": "09820055566"},
                headers=kabir_h,
            )
            assert dup_peer.status_code == 409
            dup_peer_detail = dup_peer.json()["detail"]
            assert dup_peer_detail["code"] == "DUPLICATE_CUSTOMER_PHONE"
            assert dup_peer_detail["owned_by_caller"] is False
            assert "existing_customer_id" not in dup_peer_detail
            assert "Vikram" not in str(dup_peer_detail)

            # Owner receives safe reference ID without leaking anything outside ownership
            dup_owner = client.post(
                "/api/v1/customers",
                json={"full_name": "Duplicate Check", "primary_phone": "+919820055566"},
                headers=riya_h,
            )
            assert dup_owner.status_code == 409
            assert dup_owner.json()["detail"]["owned_by_caller"] is True
            assert dup_owner.json()["detail"]["existing_customer_id"] == cust_id

            # Different company (Beta) CAN create same phone number independently
            beta_same = client.post(
                "/api/v1/customers",
                json={"full_name": "Beta Buyer", "primary_phone": "+919820055566"},
                headers=beta_h,
            )
            assert beta_same.status_code == 201

            # 5. Save & Call flow (Quick minimal prospect -> Save -> Eligibility -> Call -> Post-call update)
            quick_cust = client.post(
                "/api/v1/customers",
                json={"full_name": "Quick Prospect", "primary_phone": "9811122334"},
                headers=riya_h,
            )
            assert quick_cust.status_code == 201
            q_id = quick_cust.json()["id"]
            q_lead_id = quick_cust.json()["initial_lead_id"]

            call_resp = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": q_id,
                    "lead_id": q_lead_id,
                    "idempotency_key": f"p53-{uuid.uuid4().hex[:8]}",
                    "recording_notice_acknowledged": True,
                },
                headers=riya_h,
            )
            assert call_resp.status_code == 201, call_resp.text
            call_id = call_resp.json()["id"]

            sync_resp = client.post(f"/api/v1/calling/calls/{call_id}/sync", headers=riya_h)
            assert sync_resp.status_code == 200
            assert sync_resp.json()["status"] == "COMPLETED"
            assert sync_resp.json()["recording_status"] == "STORED"

            # Riya enriches customer requirements right after call
            enrich_resp = client.patch(
                f"/api/v1/customers/{q_id}",
                json={
                    "preferred_property_type": "2 BHK",
                    "purchase_purpose": "INVESTMENT",
                    "expected_purchase_timeline": "Immediate",
                    "budget_max": "7200000",
                    "requirements": "Wants rental yield unit",
                },
                headers=riya_h,
            )
            assert enrich_resp.status_code == 200
            assert enrich_resp.json()["purchase_purpose"] == "INVESTMENT"
            assert Decimal(enrich_resp.json()["budget_max"]) == Decimal("7200000.00")

            # 6. Admin reassigns customer + open leads from Riya to Kabir
            reassign_resp = client.patch(
                f"/api/v1/customers/{cust_id}/assign",
                json={
                    "assigned_to_user_id": str(alpha["sales2"].id),
                    "reassign_open_leads": True,
                    "note": "Territory balance",
                },
                headers=admin_h,
            )
            assert reassign_resp.status_code == 200
            assert reassign_resp.json()["assigned_to_user_id"] == str(alpha["sales2"].id)
            assert client.get(f"/api/v1/customers/{cust_id}", headers=riya_h).status_code == 404
            assert client.get(f"/api/v1/leads/{lead_id}", headers=riya_h).status_code == 404
            assert client.get(f"/api/v1/customers/{cust_id}", headers=kabir_h).status_code == 200
            assert client.get(f"/api/v1/leads/{lead_id}", headers=kabir_h).status_code == 200

            # Audit log check
            logs = client.get("/api/v1/audit-logs", headers=admin_h).json()["items"]
            actions = {item["action"] for item in logs}
            assert "CUSTOMER_CREATED" in actions
            assert "CUSTOMER_UPDATED" in actions
            assert "CUSTOMER_REASSIGNED" in actions
            assert "CUSTOMER_DUPLICATE_PHONE_DETECTED" in actions

        # 7. Outside office network still blocks Quick Call initiation while customer creation works
        with _make_client(
            db_session_factory, peer_ip=outside_ip, tmp_path=tmp_path
        ) as outside_client:
            kabir_out = _login(outside_client, "kabir@skyline53.in", "SalesPassword123!")
            created_out = outside_client.post(
                "/api/v1/customers",
                json={"full_name": "Field Lead", "primary_phone": "9820088899"},
                headers=kabir_out,
            )
            assert created_out.status_code == 201
            blocked_call = outside_client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": created_out.json()["id"],
                    "recording_notice_acknowledged": True,
                },
                headers=kabir_out,
            )
            assert blocked_call.status_code == 403
            assert blocked_call.json()["detail"]["code"] == "OFFICE_NETWORK_REQUIRED"
    finally:
        app.dependency_overrides.clear()


def test_mandatory_recording_policy_and_empty_audio_rejection(
    db_session_factory: sessionmaker[Session], db_session: Session, tmp_path: Path
) -> None:
    seed = _seed_tenant(
        db_session,
        company_name="Pinnacle Realty",
        company_slug="pinnacle-53",
        admin_email="admin@pinnacle53.in",
        sales1_email="sales@pinnacle53.in",
        sales2_email="sales2@pinnacle53.in",
    )

    def _bad_wav_transport(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "/Calls/connect.json" in url:
            return httpx.Response(200, json={"Call": {"Sid": "exo_bad_rec", "Status": "queued"}})
        if "recordings.exotel.com" in url:
            # Tiny corrupted WAV header only (44 bytes, zero samples)
            return httpx.Response(
                200,
                content=b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x02\x00" + b"\x00" * 16,
                headers={"Content-Type": "audio/wav"},
            )
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(_bad_wav_transport))

    try:
        office_ip = "203.0.113.99"
        with _make_client(
            db_session_factory,
            peer_ip=office_ip,
            tmp_path=tmp_path,
            extra_settings={
                "telephony_provider": "exotel",
                "exotel_account_sid": "pin_sid",
                "exotel_api_key": "pin_key",
                "exotel_api_token": "pin_tok",
                "exotel_caller_id": "+918045678900",
                "exotel_flow_url": "http://my.exotel.com/pin_sid/exoml/start_voice/100",
                "exotel_kyc_verified": True,
                "exotel_webhook_token": "pin-hook-tok",
            },
            http_client=mock_http,
        ) as client:
            admin_h = _login(client, "admin@pinnacle53.in", "AdminPassword123!")
            sales_h = _login(client, "sales@pinnacle53.in", "SalesPassword123!")

            # Mandatory recording cannot be disabled by Admin or Salesperson
            disable_rec = client.put(
                "/api/v1/calling/config",
                json={
                    "provider_name": "MOCK",
                    "is_enabled": True,
                    "recording_enabled": False,
                    "recording_channels": "dual",
                    "recording_notice_mode": "IN_APP_ONLY",
                },
                headers=admin_h,
            )
            assert disable_rec.status_code == 422

            assert (
                client.put(
                    "/api/v1/calling/config",
                    json={"provider_name": "MOCK", "is_enabled": True, "recording_enabled": True},
                    headers=sales_h,
                ).status_code
                == 403
            )

            assert (
                client.post(
                    "/api/v1/calling/networks",
                    json={"label": "HQ", "cidr": f"{office_ip}/32"},
                    headers=admin_h,
                ).status_code
                == 201
            )

            cust_resp = client.post(
                "/api/v1/customers",
                json={"full_name": "Recording Check Buyer", "primary_phone": "+919820066677"},
                headers=sales_h,
            )
            assert cust_resp.status_code == 201
            call_resp = client.post(
                "/api/v1/calling/calls",
                json={
                    "customer_id": cust_resp.json()["id"],
                    "recording_notice_acknowledged": True,
                },
                headers=sales_h,
            )
            assert call_resp.status_code == 201
            call_id = call_resp.json()["id"]

            # Recording with 44-byte empty WAV must NOT be reported STORED/AVAILABLE
            hook = client.post(
                "/api/v1/calling/webhooks/exotel?token=pin-hook-tok",
                json={
                    "CallSid": "exo_bad_rec",
                    "Status": "completed",
                    "EventType": "terminal",
                    "RecordingUrl": "https://recordings.exotel.com/exo_bad_rec.wav",
                },
            )
            assert hook.status_code == 200
            assert hook.json()["recording_status"] == "FAILED_DOWNLOAD"

            detail = client.get(f"/api/v1/calling/calls/{call_id}", headers=admin_h).json()
            assert detail["recording"]["status"] == "FAILED_DOWNLOAD"

            # Salesperson blocked from all admin recording endpoints
            assert client.get(f"/api/v1/calling/calls/{call_id}/recording/stream", headers=sales_h).status_code == 403
            assert client.post(f"/api/v1/calling/calls/{call_id}/recording/retry-download", headers=sales_h).status_code == 403
            assert client.request(
                "DELETE",
                f"/api/v1/calling/calls/{call_id}/recording",
                json={"reason": "Attempt unauthorized delete"},
                headers=sales_h,
            ).status_code == 403
            assert client.post("/api/v1/calling/recordings/purge-expired", headers=sales_h).status_code == 403
    finally:
        mock_http.close()
        app.dependency_overrides.clear()
