"""Comprehensive Phase 4 integration tests against isolated PostgreSQL test DB."""

from __future__ import annotations

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import hash_password
from app.modules.audit.models import AuditLog
from app.modules.bookings.models import Booking
from app.modules.identity.models import Company, EmployeeProfile, User
from app.modules.identity.service import ensure_role
from app.modules.inventory.models import PropertyPriceHistory, PropertyUnit

# Valid minimal 1x1 PNG binary signature
SAMPLE_PNG = (
    b"\x89PNG\r\n\x1a\n"
    b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    b"\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _seed_user(
    db: Session,
    *,
    company_name: str,
    company_slug: str,
    email: str,
    password: str,
    role_name: str,
    full_name: str,
) -> tuple[Company, User]:
    company = db.scalar(select(Company).where(Company.slug == company_slug))
    if company is None:
        company = Company(name=company_name, slug=company_slug, status="ACTIVE")
        db.add(company)
        db.flush()

    role = ensure_role(db, role_name)
    user = User(
        company_id=company.id,
        role_id=role.id,
        email=email.lower(),
        password_hash=hash_password(password),
        status="ACTIVE",
        is_active=True,
        token_version=1,
    )
    db.add(user)
    db.flush()

    db.add(
        EmployeeProfile(
            company_id=company.id,
            user_id=user.id,
            full_name=full_name,
            designation=role_name.title(),
        )
    )
    db.commit()
    db.refresh(company)
    db.refresh(user)
    return company, user


def _auth_header(client: TestClient, email: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password, "client_type": "MOBILE_APP"},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _create_hierarchy_and_unit(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    code: str = "SKY-01",
    published: bool = True,
    unit_number: str = "701",
    base_price: str = "4500000.00",
    charges: str = "250000.00",
    taxes: str = "250000.00",
) -> tuple[str, str, str, str]:
    proj_resp = client.post(
        "/api/v1/projects",
        json={
            "name": f"Skyline {code}",
            "code": code,
            "address": "Baner Road",
            "city": "Pune",
            "state": "Maharashtra",
            "pin_code": "411045",
            "rera_number": "P52100012345",
            "project_type": "RESIDENTIAL",
            "status": "UNDER_CONSTRUCTION",
            "construction_progress_percent": "42.50",
            "is_published": published,
        },
        headers=admin_headers,
    )
    assert proj_resp.status_code == 201, proj_resp.text
    project_id = proj_resp.json()["id"]

    wing_resp = client.post(
        f"/api/v1/projects/{project_id}/wings",
        json={"name": "Tower A", "code": "A", "total_floors": 15},
        headers=admin_headers,
    )
    assert wing_resp.status_code == 201, wing_resp.text
    wing_id = wing_resp.json()["id"]

    floor_resp = client.post(
        f"/api/v1/projects/{project_id}/wings/{wing_id}/floors",
        json={"floor_number": 7, "label": "Floor 7"},
        headers=admin_headers,
    )
    assert floor_resp.status_code == 201, floor_resp.text
    floor_id = floor_resp.json()["id"]

    unit_resp = client.post(
        "/api/v1/properties",
        json={
            "project_id": project_id,
            "wing_id": wing_id,
            "floor_id": floor_id,
            "unit_number": unit_number,
            "property_type": "2 BHK",
            "carpet_area_sqft": "850.00",
            "built_up_area_sqft": "1050.00",
            "facing": "East",
            "approved_base_price": base_price,
            "additional_charges": charges,
            "applicable_taxes": taxes,
            "construction_status": "IN_PROGRESS",
            "is_published": published,
            "price_reason": "Launch approved rate",
        },
        headers=admin_headers,
    )
    assert unit_resp.status_code == 201, unit_resp.text
    return project_id, wing_id, floor_id, unit_resp.json()["id"]


def test_project_hierarchy_creation_and_visibility(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Skyline",
        company_slug="skyline",
        email="admin@sky.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Admin User",
    )
    _seed_user(
        db_session,
        company_name="Skyline",
        company_slug="skyline",
        email="rep@sky.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Rep User",
    )
    admin_h = _auth_header(client, "admin@sky.in", "StrongPassword123")
    rep_h = _auth_header(client, "rep@sky.in", "StrongPassword123")

    pub_proj_id, _, _, pub_unit_id = _create_hierarchy_and_unit(
        client, admin_h, code="PUB-1", published=True, unit_number="701"
    )
    draft_proj_id, _, _, _ = _create_hierarchy_and_unit(
        client, admin_h, code="DRF-1", published=False, unit_number="702"
    )

    # Admin sees both non-archived projects; salesperson sees only published project
    assert client.get("/api/v1/projects", headers=admin_h).json()["total"] == 2
    rep_list = client.get("/api/v1/projects", headers=rep_h).json()
    assert rep_list["total"] == 1
    assert rep_list["items"][0]["id"] == pub_proj_id

    assert client.get(f"/api/v1/projects/{draft_proj_id}", headers=rep_h).status_code == 404

    # Salesperson cannot create or archive projects
    assert (
        client.post(f"/api/v1/projects/{pub_proj_id}/archive", headers=rep_h).status_code
        == 403
    )

    # Archive published project -> salesperson no longer sees project or its inventory
    assert (
        client.post(f"/api/v1/projects/{pub_proj_id}/archive", headers=admin_h).status_code
        == 200
    )
    assert client.get("/api/v1/projects", headers=rep_h).json()["total"] == 0
    assert client.get(f"/api/v1/properties/{pub_unit_id}", headers=rep_h).status_code == 404


def test_property_uniqueness_price_validation_and_salesperson_price_block(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Apex",
        company_slug="apex",
        email="admin@apex.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Apex Admin",
    )
    _seed_user(
        db_session,
        company_name="Apex",
        company_slug="apex",
        email="rep@apex.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Apex Rep",
    )
    admin_h = _auth_header(client, "admin@apex.in", "StrongPassword123")
    rep_h = _auth_header(client, "rep@apex.in", "StrongPassword123")

    proj_id, wing_id, floor_id, unit_id = _create_hierarchy_and_unit(
        client,
        admin_h,
        code="APX-1",
        unit_number="701",
        base_price="4500000.00",
        charges="250000.00",
        taxes="250000.00",
    )

    unit_data = client.get(f"/api/v1/properties/{unit_id}", headers=admin_h).json()
    assert Decimal(unit_data["approved_total_price"]) == Decimal("5000000.00")
    assert unit_data["pricing_version"] == 1

    # Duplicate unit_number on same floor returns 409
    dup_resp = client.post(
        "/api/v1/properties",
        json={
            "project_id": proj_id,
            "wing_id": wing_id,
            "floor_id": floor_id,
            "unit_number": "701",
            "property_type": "2 BHK",
            "carpet_area_sqft": "850.00",
            "approved_base_price": "4500000.00",
            "is_published": True,
        },
        headers=admin_h,
    )
    assert dup_resp.status_code == 409

    # Invalid negative price rejected
    bad_price = client.patch(
        f"/api/v1/properties/{unit_id}/price",
        json={
            "approved_base_price": "-100.00",
            "reason": "Invalid test",
        },
        headers=admin_h,
    )
    assert bad_price.status_code == 422

    # Salesperson strictly forbidden from modifying price, metadata, or marking SOLD
    assert (
        client.patch(
            f"/api/v1/properties/{unit_id}/price",
            json={
                "approved_base_price": "6000000.00",
                "reason": "Unauthorized markup",
            },
            headers=rep_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/properties/{unit_id}",
            json={"facing": "North"},
            headers=rep_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(f"/api/v1/properties/{unit_id}/mark-sold", headers=rep_h).status_code
        == 403
    )

    # Admin updates price cleanly and immutable history preserves v1 and v2
    price_upd = client.patch(
        f"/api/v1/properties/{unit_id}/price",
        json={
            "approved_base_price": "5000000.00",
            "additional_charges": "300000.00",
            "applicable_taxes": "265000.00",
            "reason": "Tower slab completion revision",
        },
        headers=admin_h,
    )
    assert price_upd.status_code == 200
    assert Decimal(price_upd.json()["approved_total_price"]) == Decimal("5565000.00")
    assert price_upd.json()["pricing_version"] == 2

    hist = client.get(f"/api/v1/properties/{unit_id}/price-history", headers=rep_h).json()
    assert len(hist) == 2
    assert hist[0]["pricing_version"] == 2
    assert Decimal(hist[0]["old_total_price"]) == Decimal("5000000.00")
    assert Decimal(hist[0]["new_total_price"]) == Decimal("5565000.00")


def test_cross_company_access_rejection_across_crm_modules(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Alpha Builders",
        company_slug="alpha-b",
        email="admin@alpha.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Alpha Admin",
    )
    _seed_user(
        db_session,
        company_name="Beta Builders",
        company_slug="beta-b",
        email="admin@beta.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Beta Admin",
    )
    alpha_h = _auth_header(client, "admin@alpha.in", "StrongPassword123")
    beta_h = _auth_header(client, "admin@beta.in", "StrongPassword123")

    proj_a, _, _, unit_a = _create_hierarchy_and_unit(client, alpha_h, code="ALP-1")
    cust_a = client.post(
        "/api/v1/customers",
        json={"full_name": "Rohan Kale", "primary_phone": "+919820000001"},
        headers=alpha_h,
    ).json()["id"]
    lead_a = client.post(
        "/api/v1/leads",
        json={"customer_id": cust_a, "interested_project_id": proj_a},
        headers=alpha_h,
    ).json()["id"]

    assert client.get(f"/api/v1/projects/{proj_a}", headers=beta_h).status_code == 404
    assert client.get(f"/api/v1/properties/{unit_a}", headers=beta_h).status_code == 404
    assert client.get(f"/api/v1/customers/{cust_a}", headers=beta_h).status_code == 404
    assert client.get(f"/api/v1/leads/{lead_a}", headers=beta_h).status_code == 404
    assert client.get("/api/v1/projects", headers=beta_h).json()["total"] == 0


def test_assigned_vs_unassigned_leads_and_followups(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Crest",
        company_slug="crest",
        email="admin@crest.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Crest Admin",
    )
    _, rep1 = _seed_user(
        db_session,
        company_name="Crest",
        company_slug="crest",
        email="rep1@crest.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Rep One",
    )
    _, rep2 = _seed_user(
        db_session,
        company_name="Crest",
        company_slug="crest",
        email="rep2@crest.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Rep Two",
    )
    admin_h = _auth_header(client, "admin@crest.in", "StrongPassword123")
    rep1_h = _auth_header(client, "rep1@crest.in", "StrongPassword123")
    rep2_h = _auth_header(client, "rep2@crest.in", "StrongPassword123")

    cust_resp = client.post(
        "/api/v1/customers",
        json={
            "full_name": "Neha Patil",
            "primary_phone": "+919822001122",
            "budget_min": "4500000.00",
            "budget_max": "5500000.00",
            "preferred_property_type": "2 BHK",
            "source": "REFERRAL",
        },
        headers=admin_h,
    )
    assert cust_resp.status_code == 201
    cust_id = cust_resp.json()["id"]

    lead_resp = client.post(
        "/api/v1/leads",
        json={
            "customer_id": cust_id,
            "assigned_to_user_id": str(rep1.id),
            "priority": "HIGH",
        },
        headers=admin_h,
    )
    assert lead_resp.status_code == 201
    lead_id = lead_resp.json()["id"]

    # Rep 1 sees assigned lead & customer; Rep 2 cannot access either
    assert client.get(f"/api/v1/leads/{lead_id}", headers=rep1_h).status_code == 200
    assert client.get(f"/api/v1/customers/{cust_id}", headers=rep1_h).status_code == 200
    assert client.get(f"/api/v1/leads/{lead_id}", headers=rep2_h).status_code == 404
    assert client.get(f"/api/v1/customers/{cust_id}", headers=rep2_h).status_code == 404

    # Salesperson cannot reassign leads or directly force CONVERTED status
    assert (
        client.patch(
            f"/api/v1/leads/{lead_id}/assign",
            json={"assigned_to_user_id": str(rep2.id)},
            headers=rep1_h,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/leads/{lead_id}",
            json={"status": "CONVERTED"},
            headers=rep1_h,
        ).status_code
        == 403
    )

    # Rep 1 updates status, schedules follow-up, and adds activity note
    follow_up_dt = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    upd = client.patch(
        f"/api/v1/leads/{lead_id}",
        json={"status": "SITE_VISIT", "next_follow_up_at": follow_up_dt},
        headers=rep1_h,
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "SITE_VISIT"

    act = client.post(
        f"/api/v1/leads/{lead_id}/activities",
        json={"activity_type": "NOTE_ADDED", "note": "Buyer interested in Wing A"},
        headers=rep1_h,
    )
    assert act.status_code == 201

    # Admin reassigns lead to Rep 2
    reassign = client.patch(
        f"/api/v1/leads/{lead_id}/assign",
        json={"assigned_to_user_id": str(rep2.id), "note": "Territory handover"},
        headers=admin_h,
    )
    assert reassign.status_code == 200
    assert client.get(f"/api/v1/leads/{lead_id}", headers=rep1_h).status_code == 404
    detail_rep2 = client.get(f"/api/v1/leads/{lead_id}", headers=rep2_h).json()
    assert len(detail_rep2["activities"]) >= 4


def test_construction_progress_approval_and_secure_image_uploads(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Metro",
        company_slug="metro",
        email="admin@metro.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Metro Admin",
    )
    _, rep_assigned = _seed_user(
        db_session,
        company_name="Metro",
        company_slug="metro",
        email="rep1@metro.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Assigned Rep",
    )
    _, rep_other = _seed_user(
        db_session,
        company_name="Metro",
        company_slug="metro",
        email="rep2@metro.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Other Rep",
    )
    admin_h = _auth_header(client, "admin@metro.in", "StrongPassword123")
    rep1_h = _auth_header(client, "rep1@metro.in", "StrongPassword123")
    rep2_h = _auth_header(client, "rep2@metro.in", "StrongPassword123")

    proj_id, wing_id, _, _ = _create_hierarchy_and_unit(client, admin_h, code="MET-1")

    assert (
        client.post(
            f"/api/v1/projects/{proj_id}/assignments",
            json={"user_id": str(rep_assigned.id)},
            headers=admin_h,
        ).status_code
        == 201
    )

    # Unassigned salesperson blocked from submitting construction update
    assert (
        client.post(
            "/api/v1/construction/updates",
            json={
                "project_id": proj_id,
                "wing_id": wing_id,
                "title": "Unauthorized update",
                "description": "Attempted post",
                "update_date": str(date.today()),
                "progress_percent": "55.00",
            },
            headers=rep2_h,
        ).status_code
        == 403
    )

    # Assigned salesperson cannot publish immediately
    assert (
        client.post(
            "/api/v1/construction/updates",
            json={
                "project_id": proj_id,
                "wing_id": wing_id,
                "title": "Slab 8 cast",
                "description": "Completed slab 8",
                "update_date": str(date.today()),
                "progress_percent": "60.00",
                "publish_immediately": True,
            },
            headers=rep1_h,
        ).status_code
        == 403
    )

    # Out-of-range progress rejected
    assert (
        client.post(
            "/api/v1/construction/updates",
            json={
                "project_id": proj_id,
                "title": "Bad pct",
                "description": "Over 100",
                "update_date": str(date.today()),
                "progress_percent": "120.00",
            },
            headers=rep1_h,
        ).status_code
        == 422
    )

    # Assigned salesperson submits valid PENDING_APPROVAL update
    upd_resp = client.post(
        "/api/v1/construction/updates",
        json={
            "project_id": proj_id,
            "wing_id": wing_id,
            "title": "Slab 8 completed",
            "description": "Concrete curing started",
            "update_date": str(date.today()),
            "progress_percent": "62.50",
        },
        headers=rep1_h,
    )
    assert upd_resp.status_code == 201
    update_id = upd_resp.json()["id"]
    assert upd_resp.json()["approval_status"] == "PENDING_APPROVAL"
    assert upd_resp.json()["is_published"] is False

    # Fake non-image binary disguised as image/png rejected by magic-byte check
    bad_upload = client.post(
        f"/api/v1/construction/updates/{update_id}/media",
        files={"file": ("malware.png", b"MZ\x90\x00not_a_png", "image/png")},
        headers=rep1_h,
    )
    assert bad_upload.status_code == 415

    # Valid PNG upload succeeds
    good_upload = client.post(
        f"/api/v1/construction/updates/{update_id}/media",
        files={"file": ("../../evil_path.png", SAMPLE_PNG, "image/png")},
        headers=rep1_h,
    )
    assert good_upload.status_code == 201
    media_id = good_upload.json()["id"]
    assert good_upload.json()["original_filename"] == "evil_path.png"

    # Unapproved photo cannot be downloaded by other salesperson, only submitter & admin
    assert (
        client.get(
            f"/api/v1/construction/media/{media_id}/download", headers=rep2_h
        ).status_code
        == 404
    )

    # Admin approves and publishes update -> updates wing progress & allows download
    approve = client.post(
        f"/api/v1/construction/updates/{update_id}/approve",
        json={"publish": True, "review_notes": "Verified site progress"},
        headers=admin_h,
    )
    assert approve.status_code == 200
    assert approve.json()["is_published"] is True

    dl = client.get(f"/api/v1/construction/media/{media_id}/download", headers=rep2_h)
    assert dl.status_code == 200
    assert dl.content == SAMPLE_PNG


def test_booking_lifecycle_price_snapshot_exception_and_expiry(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Horizon",
        company_slug="horizon",
        email="admin@horizon.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Horizon Admin",
    )
    _, rep = _seed_user(
        db_session,
        company_name="Horizon",
        company_slug="horizon",
        email="rep@horizon.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Horizon Rep",
    )
    admin_h = _auth_header(client, "admin@horizon.in", "StrongPassword123")
    rep_h = _auth_header(client, "rep@horizon.in", "StrongPassword123")

    proj_id, _, _, unit_id = _create_hierarchy_and_unit(
        client,
        admin_h,
        code="HRZ-1",
        unit_number="501",
        base_price="4500000.00",
        charges="250000.00",
        taxes="250000.00",
    )
    cust_id = client.post(
        "/api/v1/customers",
        json={"full_name": "Amitabh Rao", "primary_phone": "+919800112233"},
        headers=admin_h,
    ).json()["id"]
    lead_id = client.post(
        "/api/v1/leads",
        json={
            "customer_id": cust_id,
            "interested_project_id": proj_id,
            "assigned_to_user_id": str(rep.id),
        },
        headers=admin_h,
    ).json()["id"]

    # 1. Salesperson proposes ₹60 lakh vs ₹50 lakh approved -> creates exception reservation
    b1_resp = client.post(
        "/api/v1/bookings",
        json={
            "customer_id": cust_id,
            "lead_id": lead_id,
            "property_unit_id": unit_id,
            "proposed_price": "6000000.00",
            "booking_amount": "100000.00",
        },
        headers=rep_h,
    )
    assert b1_resp.status_code == 201, b1_resp.text
    b1 = b1_resp.json()
    assert b1["has_price_exception"] is True
    assert Decimal(b1["price_variance_amount"]) == Decimal("1000000.00")
    assert Decimal(b1["approved_total_price_snapshot"]) == Decimal("5000000.00")

    unit_reserved = client.get(f"/api/v1/properties/{unit_id}", headers=admin_h).json()
    assert unit_reserved["availability_status"] == "RESERVED"

    # Approval without explicit price-exception authorization fails
    assert (
        client.post(
            f"/api/v1/bookings/{b1['id']}/approve",
            json={"authorize_price_exception": False},
            headers=admin_h,
        ).status_code
        == 400
    )

    # Admin rejects -> property becomes AVAILABLE again
    rej = client.post(
        f"/api/v1/bookings/{b1['id']}/reject",
        json={"review_remarks": "Price variance not approved"},
        headers=admin_h,
    )
    assert rej.status_code == 200
    assert (
        client.get(f"/api/v1/properties/{unit_id}", headers=admin_h).json()[
            "availability_status"
        ]
        == "AVAILABLE"
    )

    # 2. Reservation expiry test
    b2_resp = client.post(
        "/api/v1/bookings",
        json={"customer_id": cust_id, "property_unit_id": unit_id},
        headers=rep_h,
    )
    assert b2_resp.status_code == 201
    b2_id = uuid.UUID(b2_resp.json()["id"])

    # Backdate reservation_expires_at in DB and invoke expire-stale
    b2_row = db_session.scalar(select(Booking).where(Booking.id == b2_id))
    assert b2_row is not None
    b2_row.reservation_expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
    db_session.commit()

    exp_resp = client.post("/api/v1/bookings/expire-stale", headers=admin_h)
    assert exp_resp.status_code == 200
    assert str(b2_id) in exp_resp.json()["expired_booking_ids"]
    assert (
        client.get(f"/api/v1/properties/{unit_id}", headers=admin_h).json()[
            "availability_status"
        ]
        == "AVAILABLE"
    )

    # 3. Clean approval + historical price snapshot preservation when unit price later increases
    b3_resp = client.post(
        "/api/v1/bookings",
        json={"customer_id": cust_id, "lead_id": lead_id, "property_unit_id": unit_id},
        headers=rep_h,
    )
    assert b3_resp.status_code == 201
    b3_id = b3_resp.json()["id"]

    app_resp = client.post(
        f"/api/v1/bookings/{b3_id}/approve",
        json={"review_remarks": "Approved at launch rate"},
        headers=admin_h,
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["status"] == "APPROVED"
    assert (
        client.get(f"/api/v1/properties/{unit_id}", headers=admin_h).json()[
            "availability_status"
        ]
        == "BOOKED"
    )

    # Admin updates unit price after booking; existing booking retains original ₹50 lakh snapshot
    client.patch(
        f"/api/v1/properties/{unit_id}/price",
        json={"approved_base_price": "5500000.00", "reason": "Post-booking hike"},
        headers=admin_h,
    )
    b3_after = client.get(f"/api/v1/bookings/{b3_id}", headers=admin_h).json()
    assert Decimal(b3_after["approved_total_price_snapshot"]) == Decimal("5000000.00")
    assert b3_after["pricing_version_snapshot"] == 1

    # Admin marks BOOKED property SOLD
    sold_resp = client.patch(
        f"/api/v1/properties/{unit_id}/mark-sold", headers=admin_h
    )
    assert sold_resp.status_code == 200
    assert sold_resp.json()["availability_status"] == "SOLD"


def test_concurrent_double_booking_prevention(
    client: TestClient, db_session_factory: sessionmaker[Session]
) -> None:
    with db_session_factory() as db:
        _, admin = _seed_user(
            db,
            company_name="Concurrency Corp",
            company_slug="conc-corp",
            email="admin@conc.in",
            password="StrongPassword123",
            role_name="ADMIN",
            full_name="Conc Admin",
        )
        _, rep = _seed_user(
            db,
            company_name="Concurrency Corp",
            company_slug="conc-corp",
            email="rep@conc.in",
            password="StrongPassword123",
            role_name="SALESPERSON",
            full_name="Conc Rep",
        )
        rep_id = rep.id

    admin_h = _auth_header(client, "admin@conc.in", "StrongPassword123")
    rep_h = _auth_header(client, "rep@conc.in", "StrongPassword123")

    proj_id, _, _, unit_id = _create_hierarchy_and_unit(client, admin_h, code="CNC-1")
    cust1_id = client.post(
        "/api/v1/customers",
        json={"full_name": "Buyer 1", "primary_phone": "+919811111111"},
        headers=admin_h,
    ).json()["id"]
    cust2_id = client.post(
        "/api/v1/customers",
        json={"full_name": "Buyer 2", "primary_phone": "+919822222222"},
        headers=admin_h,
    ).json()["id"]
    client.post(
        "/api/v1/leads",
        json={
            "customer_id": cust1_id,
            "interested_project_id": proj_id,
            "assigned_to_user_id": str(rep_id),
        },
        headers=admin_h,
    )
    client.post(
        "/api/v1/leads",
        json={
            "customer_id": cust2_id,
            "interested_project_id": proj_id,
            "assigned_to_user_id": str(rep_id),
        },
        headers=admin_h,
    )

    def _attempt_booking(customer_id: str) -> int:
        resp = client.post(
            "/api/v1/bookings",
            json={"customer_id": customer_id, "property_unit_id": unit_id},
            headers=rep_h,
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(_attempt_booking, cust1_id)
        f2 = pool.submit(_attempt_booking, cust2_id)
        codes = sorted([f1.result(), f2.result()])

    assert codes == [201, 409]


def test_dashboard_aggregations_and_booked_vs_collected_clarity(
    client: TestClient, db_session: Session
) -> None:
    _seed_user(
        db_session,
        company_name="Metrics Realty",
        company_slug="metrics-realty",
        email="admin@metrics.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Metrics Admin",
    )
    _, rep = _seed_user(
        db_session,
        company_name="Metrics Realty",
        company_slug="metrics-realty",
        email="rep@metrics.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Metrics Rep",
    )
    admin_h = _auth_header(client, "admin@metrics.in", "StrongPassword123")
    rep_h = _auth_header(client, "rep@metrics.in", "StrongPassword123")

    proj_id, wing_id, floor_id, unit1_id = _create_hierarchy_and_unit(
        client,
        admin_h,
        code="MTR-1",
        unit_number="101",
        base_price="5000000.00",
        charges="0.00",
        taxes="0.00",
    )
    unit2_id = client.post(
        "/api/v1/properties",
        json={
            "project_id": proj_id,
            "wing_id": wing_id,
            "floor_id": floor_id,
            "unit_number": "102",
            "property_type": "2 BHK",
            "carpet_area_sqft": "900.00",
            "approved_base_price": "6000000.00",
            "is_published": True,
        },
        headers=admin_h,
    ).json()["id"]

    c1 = client.post(
        "/api/v1/customers",
        json={"full_name": "Cust One", "primary_phone": "+919900000001"},
        headers=admin_h,
    ).json()["id"]
    c2 = client.post(
        "/api/v1/customers",
        json={"full_name": "Cust Two", "primary_phone": "+919900000002"},
        headers=admin_h,
    ).json()["id"]

    upcoming_dt = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    overdue_dt = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

    l1 = client.post(
        "/api/v1/leads",
        json={
            "customer_id": c1,
            "assigned_to_user_id": str(rep.id),
            "next_follow_up_at": upcoming_dt,
        },
        headers=admin_h,
    ).json()["id"]
    client.post(
        "/api/v1/leads",
        json={
            "customer_id": c2,
            "assigned_to_user_id": str(rep.id),
            "next_follow_up_at": overdue_dt,
        },
        headers=admin_h,
    )

    # Book unit1 (approved -> ₹50,00,000 booked property value) and reserve unit2 (pending -> ₹60,00,000)
    b1 = client.post(
        "/api/v1/bookings",
        json={
            "customer_id": c1,
            "lead_id": l1,
            "property_unit_id": unit1_id,
            "booking_amount": "200000.00",
        },
        headers=rep_h,
    ).json()["id"]
    client.post(f"/api/v1/bookings/{b1}/approve", json={}, headers=admin_h)

    client.post(
        "/api/v1/bookings",
        json={
            "customer_id": c2,
            "property_unit_id": unit2_id,
            "booking_amount": "150000.00",
        },
        headers=rep_h,
    )

    summary_resp = client.get("/api/v1/dashboard/summary", headers=admin_h)
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["total_projects"] == 1
    assert summary["total_units"] == 2
    assert summary["booked_units"] == 1
    assert summary["reserved_units"] == 1
    assert summary["total_customers"] == 2
    assert summary["active_leads"] == 1
    assert summary["overdue_follow_ups"] == 1
    assert summary["pending_booking_approvals"] == 1
    assert Decimal(summary["booked_property_value_inr"]) == Decimal("5000000.00")
    assert Decimal(summary["pending_booking_value_inr"]) == Decimal("6000000.00")
    assert Decimal(summary["collected_revenue_inr"]) == Decimal("0.00")
    assert "distinct from collected_revenue_inr" in summary["revenue_classification_note"]

    # Salesperson dashboard access restricted to self
    assert (
        client.get("/api/v1/dashboard/summary", headers=rep_h).status_code == 403
    )
    sales_stats = client.get("/api/v1/dashboard/salesperson", headers=rep_h).json()
    assert sales_stats["approved_bookings"] == 1
    assert sales_stats["pending_bookings"] == 1
    assert Decimal(sales_stats["booked_property_value_inr"]) == Decimal("5000000.00")
    assert Decimal(sales_stats["collected_revenue_inr"]) == Decimal("0.00")


def test_end_to_end_crm_workflow_audit_logs_and_unassign(
    client: TestClient, db_session: Session
) -> None:
    """Section 10 full 12-step CRM lifecycle plus assignment deletion and audit feed."""
    _, admin = _seed_user(
        db_session,
        company_name="Apex Builders",
        company_slug="apex-builders",
        email="admin@apex.in",
        password="StrongPassword123",
        role_name="ADMIN",
        full_name="Apex Admin",
    )
    _, rep = _seed_user(
        db_session,
        company_name="Apex Builders",
        company_slug="apex-builders",
        email="rep@apex.in",
        password="StrongPassword123",
        role_name="SALESPERSON",
        full_name="Apex Rep",
    )
    admin_h = _auth_header(client, "admin@apex.in", "StrongPassword123")
    rep_h = _auth_header(client, "rep@apex.in", "StrongPassword123")

    # 1. Project -> Wing -> Floor -> Property Unit
    project_id, wing_id, floor_id, unit_id = _create_hierarchy_and_unit(
        client, admin_h, code="APX-101", unit_number="A-301"
    )

    # 2. Assign and unassign salesperson on project cleanly
    assign_resp = client.post(
        f"/api/v1/projects/{project_id}/assignments",
        json={"user_id": str(rep.id)},
        headers=admin_h,
    )
    assert assign_resp.status_code == 201
    unassign_resp = client.delete(
        f"/api/v1/projects/{project_id}/assignments/{rep.id}",
        headers=admin_h,
    )
    assert unassign_resp.status_code == 204
    # Re-assign so salesperson can post site update
    assert (
        client.post(
            f"/api/v1/projects/{project_id}/assignments",
            json={"user_id": str(rep.id)},
            headers=admin_h,
        ).status_code
        == 201
    )

    # 3. Admin updates official property price -> ₹55,00,000 and checks immutable history
    price_upd = client.patch(
        f"/api/v1/properties/{unit_id}/price",
        json={
            "approved_base_price": "5000000.00",
            "additional_charges": "250000.00",
            "applicable_taxes": "250000.00",
            "reason": "Floor-rise revision",
        },
        headers=admin_h,
    )
    assert price_upd.status_code == 200
    assert Decimal(price_upd.json()["approved_total_price"]) == Decimal("5500000.00")
    assert len(client.get(f"/api/v1/properties/{unit_id}/price-history", headers=admin_h).json()) == 2

    # 4. Customer + Lead -> Salesperson logs follow-up & updates stage
    cust_id = client.post(
        "/api/v1/customers",
        json={
            "full_name": "Rohan Kapoor",
            "primary_phone": "+919811122233",
            "budget_max": "6000000.00",
        },
        headers=admin_h,
    ).json()["id"]
    lead_id = client.post(
        "/api/v1/leads",
        json={
            "customer_id": cust_id,
            "interested_project_id": project_id,
            "assigned_to_user_id": str(rep.id),
            "priority": "HIGH",
        },
        headers=admin_h,
    ).json()["id"]

    assert (
        client.patch(
            f"/api/v1/leads/{lead_id}",
            json={"status": "SITE_VISIT"},
            headers=rep_h,
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/leads/{lead_id}/activities",
            json={"activity_type": "NOTE_ADDED", "note": "Visited Wing A 3rd floor"},
            headers=rep_h,
        ).status_code
        == 201
    )

    # 5. Salesperson submits construction update + JPEG/PNG photo -> Admin approves & publishes
    upd_resp = client.post(
        "/api/v1/construction/updates",
        json={
            "project_id": project_id,
            "wing_id": wing_id,
            "title": "Wing A Slab Concreted",
            "description": "Completed curing inspection.",
            "update_date": date.today().isoformat(),
            "progress_percent": "62.50",
            "publish_immediately": False,
        },
        headers=rep_h,
    )
    assert upd_resp.status_code == 201
    update_id = upd_resp.json()["id"]
    media_resp = client.post(
        f"/api/v1/construction/updates/{update_id}/media",
        files={"file": ("site.png", SAMPLE_PNG, "image/png")},
        headers=rep_h,
    )
    assert media_resp.status_code == 201
    media_id = media_resp.json()["id"]
    assert client.get(f"/api/v1/construction/media/{media_id}/download", headers=admin_h).status_code == 200

    assert (
        client.post(
            f"/api/v1/construction/updates/{update_id}/approve",
            json={"publish": True, "review_notes": "Verified photo"},
            headers=admin_h,
        ).status_code
        == 200
    )

    # 6. Salesperson submits booking with price mismatch (₹60L vs ₹55L) -> Admin authorizes -> Unit BOOKED -> SOLD
    bk_resp = client.post(
        "/api/v1/bookings",
        json={
            "customer_id": cust_id,
            "lead_id": lead_id,
            "property_unit_id": unit_id,
            "proposed_price": "6000000.00",
            "booking_amount": "200000.00",
        },
        headers=rep_h,
    )
    assert bk_resp.status_code == 201
    bk_id = bk_resp.json()["id"]
    assert bk_resp.json()["has_price_exception"] is True

    # Must fail without explicit exception authorization
    assert (
        client.post(
            f"/api/v1/bookings/{bk_id}/approve",
            json={"authorize_price_exception": False},
            headers=admin_h,
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"/api/v1/bookings/{bk_id}/approve",
            json={"authorize_price_exception": True, "review_remarks": "Corner PLC approved"},
            headers=admin_h,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/properties/{unit_id}/mark-sold",
            headers=admin_h,
        ).json()["availability_status"]
        == "SOLD"
    )

    # 7. Audit logs accessible to Admin only & scoped to company
    assert client.get("/api/v1/audit-logs", headers=rep_h).status_code == 403
    logs_resp = client.get("/api/v1/audit-logs", headers=admin_h)
    assert logs_resp.status_code == 200
    actions = {item["action"] for item in logs_resp.json()["items"]}
    assert "PROJECT_SALESPERSON_UNASSIGNED" in actions
    assert "BOOKING_APPROVED" in actions
    assert "PROPERTY_MARKED_SOLD" in actions

