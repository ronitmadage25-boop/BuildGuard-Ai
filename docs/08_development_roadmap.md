# BuildGuard AI — Development Roadmap

## 1. Roadmap Principles

- **Preserve Existing Foundation**: The Flutter application inside `mobile_app` (already building and running on `emulator-5554`) serves as the baseline mobile client and must remain buildable throughout every phase.
- **De-Risk Telephony Early**: External Indian cloud telephony constraints (carrier rules, Flutter SDK availability, stereo recording, costs) are validated via a dedicated **Feasibility & PoC Spike** before building full calling workflows.
- **Security Before Features**: Tenant isolation, Argon2id auth, MFA, and RBAC are implemented before any CRM or financial pricing data enters the system.

---

## 2. Phase Dependency Overview

```mermaid
flowchart LR
    P2S1["Phase 2 Step 1: Architecture Docs (Current)"] --> P2S2["Phase 2 Step 2: Repo & Infra Scaffold"]
    P2S2 --> P3["Phase 3: Auth, Tenancy, MFA & RBAC"]
    P3 --> P4["Phase 4: Inventory, Approved Pricing & Core CRM"]
    P3 --> Spike["Phase 5A: Telephony Provider PoC Spike"]
    P4 --> P5B["Phase 5B: Office-Gated Business Calling & Recording"]
    Spike --> P5B
    P5B --> P6["Phase 6: Multilingual AI Pipeline & Price Alerts"]
    P6 --> P7["Phase 7: Security Audit, Load Test & Pilot Launch"]
```

---

## 3. Detailed Phase Breakdown

### Phase 2, Step 2 — Repository & Infrastructure Foundation
- **Deliverables**:
  - `backend/`: FastAPI modular project layout, Pydantic settings, async SQLAlchemy 2.0 engine, Alembic configuration, healthcheck endpoints, structured JSON logging.
  - `web_admin/`: React + TypeScript + Vite + Tailwind CSS scaffold with router, API client, and design system tokens (blue/white consistent with `mobile_app`).
  - `mobile_app/`: Modularize Flutter folder structure (`core/`, `features/auth/`, `features/admin/`, `features/salesperson/`) while keeping the existing Android/iOS build intact.
  - Local `docker-compose.yml` for PostgreSQL 16, Redis, and MinIO (local S3-compatible storage).
- **Exit Criteria**: All three tiers start locally; Alembic initial migration succeeds; Flutter app continues running on `emulator-5554`.

### Phase 3 — Identity, Multi-Tenancy, Auth & Role-Based Routing
- **Deliverables**:
  - Secure CLI `bootstrap-tenant` command to provision a builder `company` and first `COMPANY_ADMIN`.
  - Admin employee creation/invitation + single-use activation flow.
  - Argon2id password hashing, JWT access tokens + rotating hashed refresh tokens with reuse detection.
  - Mandatory TOTP MFA + recovery codes for `COMPANY_ADMIN`.
  - Instant account deactivation (`token_version` + Redis cache).
  - Flutter unified login flow routing to Admin Shell or Salesperson Shell strictly via `/api/v1/auth/me`.
  - Admin Web Dashboard login (rejecting `SALESPERSON` credentials).
- **Exit Criteria**: Automated integration tests verify zero public registration, MFA enforcement, refresh reuse revocation, instant lockout on disable, and cross-tenant isolation.

### Phase 4 — Core Real Estate Inventory, Pricing & CRM
- **Deliverables**:
  - Inventory CRUD (`Project -> Building -> Floor -> Flat`) + immutable `flat_price_history`.
  - Construction progress tracking with S3 pre-signed image uploads.
  - Customer registration, validated Excel import worker (`.xlsx`/`.csv`), lead assignment & reassignment.
  - Salesperson mobile workflows: assigned leads, requirement/budget capture, read-only approved prices, site visit scheduling, follow-ups, deal stage updates, booking submission, and site media uploads.
  - Admin booking approval/rejection workflow with concurrency-safe double-booking guard.
  - Admin dashboard KPIs, employee management UI, and immutable `audit_logs` viewer.
- **Exit Criteria**: End-to-end CRM workflow verified across Web Admin and Flutter Salesperson/Admin interfaces; negative RBAC tests prove salespersons cannot modify prices or view unassigned leads.

### Phase 5A — Indian Cloud Telephony Feasibility & PoC Spike (Gate)
- **Deliverables**:
  - Vendor technical evaluation and sandbox PoC across 2–3 shortlisted Indian cloud telephony providers (testing criteria from `10_telephony_feasibility.md`).
  - Decision ADR selecting Calling Mode (Server-Initiated Two-Leg PSTN Bridge vs In-App VoIP SDK), recording channel format (Stereo vs Mono), and real-time vs post-call audio ingestion.
  - Validation of office-network enforcement strategy (static IP allowlist vs office VPN / LAN attestation for dynamic ISP offices).
- **Exit Criteria**: Signed-off Go/No-Go architecture decision confirming legal compliance (TRAI/DND/consent), recording webhook reliability, and acceptable per-minute unit economics.

### Phase 5B — Office-Network-Gated Business Calling & Recording Archival
- **Deliverables**:
  - `authorized_networks` management in Admin Web Dashboard.
  - Backend network gatekeeper (`GET /calling/eligibility`, `POST /calling/initiate`).
  - Cloud telephony adapter, automated customer consent audio prompt, and signed webhook receiver + CDR reconciliation cron.
  - S3 encrypted recording archival worker + short-lived pre-signed playback endpoints (strictly non-deletable by salespersons).
  - Flutter calling UX showing office-network readiness and own call history while keeping CRM functional on mobile data.
- **Exit Criteria**: Calls succeed exclusively from authorized office networks, reject cellular/unauthorized IPs with `403`, play customer consent announcement, archive recordings to S3, and keep personal native dialer calls untouched.

### Phase 6 — Multilingual AI Engine & Price Integrity Alert System
- **Deliverables**:
  - Async worker pipeline: audio normalization, multilingual ASR (`hi`, `mr`, `en` + code-switching), speaker separation (`SALESPERSON` vs `CUSTOMER`).
  - Structured extraction: conversation summary, customer requirements, attributed quoted prices.
  - Deterministic Indian currency normalizer (`lakh`/`crore`) & price integrity comparator against `flats.approved_base_price` / `approved_all_inclusive_estimate`.
  - Real-time WebSocket + push notifications to Admins on `PENDING_REVIEW` alerts.
  - Admin Alert Review UI with synchronized audio playback at exact mismatch timestamp and mandatory disposition workflow.
  - Employee performance & pricing-integrity reports.
- **Exit Criteria**: Evaluation test suite using synthetic/recorded Hindi, Marathi, and English real estate sample dialogues achieves target extraction accuracy; zero automated punitive actions without Admin review.

### Phase 7 — Security Hardening, Performance Testing & Pilot Rollout
- **Deliverables**:
  - OWASP API security audit & automated IDOR/privilege-escalation test suite.
  - Load testing (concurrent Excel imports, WebSocket connections, AI worker queue backpressure).
  - Production observability (OpenTelemetry metrics, Prometheus/Grafana or cloud APM, dead-letter queue alerting, automated encrypted PostgreSQL backups).
  - Controlled pilot deployment with 1–2 Indian builder partners, collecting feedback on ASR accuracy (regional accents) and office-network edge cases.
- **Exit Criteria**: Zero critical/high security findings; backup restore drill passed; pilot builder sign-off.
