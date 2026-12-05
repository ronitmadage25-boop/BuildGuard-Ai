# BuildGuard AI — System Architecture

## 1. Architectural Style & Guiding Principles

BuildGuard AI uses a **Modular Monolith Backend + Asynchronous Worker Architecture**:
- **Single cohesive FastAPI core** organized into strongly isolated domain modules (`identity`, `crm`, `inventory`, `calling`, `ai_integrity`, `audit`), preventing premature microservice network overhead while keeping module boundaries clean for future extraction.
- **Dedicated async workers** for CPU/IO-intensive tasks (Excel bulk imports, S3 recording archival, multilingual ASR/diarization, LLM extraction, and price comparison).
- **Server-enforced security** for role routing, multi-tenant `company_id` isolation, and office-network verification.
- **Unified mobile codebase** in `mobile_app` (Flutter/Dart) that dynamically selects the **Admin Mobile UI** or **Salesperson Mobile UI** purely from the server-verified role claim and `/api/v1/auth/me` profile.

---

## 2. High-Level System Architecture

```mermaid
flowchart TD
    subgraph Clients["Client Applications"]
        WebAdmin["Admin Web Dashboard (React + TypeScript + Vite + Tailwind)"]
        MobileApp["Unified Flutter Mobile App (Admin UI & Salesperson UI)"]
        CustomerPhone["Customer SIM / PSTN Phone"]
    end

    subgraph Edge["Edge & Network Layer"]
        Proxy["Reverse Proxy / TLS Gateway (Nginx or Cloud ALB)"]
    end

    subgraph Backend["FastAPI Modular Monolith"]
        AuthMod["Auth & Session Module (JWT + Refresh + Argon2id + MFA)"]
        RBAC["Tenant & RBAC Guard"]
        CRMMod["CRM, Inventory & Pricing Module"]
        CallMod["Calling Orchestrator & Network Gatekeeper"]
        AIMod["AI Insights & Mismatch Review Module"]
        WSMod["WebSocket & Notification Hub"]
        AuditMod["Immutable Audit Logger"]
    end

    subgraph Workers["Async Worker Tier"]
        Queue["Task Broker & Pub/Sub (Redis)"]
        ImportWorker["Excel Import & Media Worker"]
        AIWorker["AI Pipeline Worker (ASR + Diarization + NLP)"]
    end

    subgraph Storage["Persistence & Object Storage"]
        PG["PostgreSQL (Multi-Tenant Relational DB + Alembic)"]
        S3["S3-Compatible Object Storage (Recordings, Site Photos, Imports)"]
    end

    subgraph External["External Services"]
        Telephony["Indian Cloud Telephony Provider"]
        LLM_ASR["Speech-to-Text & LLM Inference Services"]
        NotifyExt["Email / SMS / Push Providers"]
    end

    WebAdmin -->|"HTTPS REST & WSS"| Proxy
    MobileApp -->|"HTTPS REST & WSS"| Proxy
    Proxy -->|"Verified Client IP & TLS"| AuthMod
    Proxy -->|"API Requests"| RBAC

    RBAC --> CRMMod
    RBAC --> CallMod
    RBAC --> AIMod
    RBAC --> WSMod

    AuthMod --> PG
    AuthMod --> Queue
    CRMMod --> PG
    CRMMod -->|"Pre-signed URLs"| S3
    CRMMod --> AuditMod

    CallMod -->|"Verify Office IP / Gateway Lease"| PG
    CallMod -->|"Initiate Call API"| Telephony
    Telephony -->|"PSTN / SIM Bridging"| CustomerPhone
    Telephony -->|"Signed Webhooks (CDR & Recording)"| CallMod
    CallMod -->|"Dispatch Ingestion Job"| Queue

    AIMod --> PG
    AIMod --> Queue
    AuditMod --> PG

    Queue --> ImportWorker
    Queue --> AIWorker
    ImportWorker --> PG
    ImportWorker --> S3

    AIWorker -->|"Fetch Audio"| S3
    AIWorker -->|"Transcribe & Extract"| LLM_ASR
    AIWorker -->|"Persist Transcript & Mismatch Alert"| PG
    AIWorker -->|"Publish Alert Event"| Queue
    Queue -->|"Fan-out Real-Time Alert"| WSMod
    WSMod -->|"Push Notification"| NotifyExt
```

---

## 3. Component Breakdown

### 3.1 Client Tier
1. **Admin Web Dashboard (`React + TypeScript + Vite + Tailwind CSS`)**:
   - Optimized for high-density operations: inventory grids, Excel customer uploads, booking approvals, call recording audio player with synchronized transcript highlights, price mismatch triage queue, and company analytics.
   - Enforces `COMPANY_ADMIN` role; `SALESPERSON` credentials are rejected by web-admin session policy.
2. **Unified Mobile Application (`mobile_app`, Flutter + Dart)**:
   - Single binary distributed to both administrators and salespersons.
   - Does **not** rely on local role toggles or client-stored role preferences. Upon authentication, the app reads `/api/v1/auth/me` and navigates to either `AdminShell` or `SalespersonShell`.
   - Every backend endpoint re-validates the role and `company_id` independently—even if a client UI were tampered with, privileged APIs remain inaccessible to salespersons.

```mermaid
sequenceDiagram
    actor User as Mobile User
    participant App as Flutter App (mobile_app)
    participant API as FastAPI Auth & Profile API
    participant DB as PostgreSQL

    User->>App: Submit credentials
    App->>API: POST /api/v1/auth/login
    API->>DB: Verify Argon2id hash, account active status, MFA (if Admin)
    DB-->>API: User(id, company_id, role, status, token_version)
    API-->>App: Access JWT + Refresh Token
    App->>API: GET /api/v1/auth/me (Bearer Access JWT)
    API-->>App: Verified Profile (role = COMPANY_ADMIN or SALESPERSON)
    alt role == COMPANY_ADMIN
        App-->>User: Mount Admin Mobile Workspace (Alerts, Approvals, Overview)
    else role == SALESPERSON
        App-->>User: Mount Salesperson Workspace (My Leads, Prices, Office Calling)
    end
```

### 3.2 Backend Core (`Python FastAPI`)
- **Framework**: FastAPI with Pydantic v2 request/response validation, async SQLAlchemy 2.0, and Alembic schema migrations.
- **Layered Structure per Module**:
  - `router.py`: HTTP/WebSocket endpoints, schema validation, auth dependencies.
  - `service.py`: Business rules, state transitions, cross-module coordination, audit emission.
  - `repository.py`: Database queries with mandatory `company_id` tenant filter.
  - `models.py` / `schemas.py`: SQLAlchemy ORM models and Pydantic DTOs.
- **WebSocket Hub (`/ws/events`)**:
  - Authenticated via short-lived token or ticket exchange.
  - Subscribes clients to tenant-scoped channels (`company:{company_id}:admins` for mismatch alerts and booking requests; `user:{user_id}` for personal lead assignments or call status updates).
  - Backed by Redis Pub/Sub so multiple FastAPI worker processes broadcast seamlessly.

### 3.3 Storage & Data Tier
- **PostgreSQL**: Primary system of record for users, multi-tenant company policies, real estate inventory, price history, CRM pipeline, call metadata, AI insights, and audit logs.
- **S3-Compatible Object Storage**: Private buckets storing call recordings (`recordings/{company_id}/{year}/{month}/{call_id}.wav`), construction/site-visit images, and Excel import workbooks. No direct public bucket access; all reads/writes use time-limited pre-signed URLs or backend-streamed downloads.
- **Redis**: Serves dual roles: (a) background job broker and WebSocket pub/sub channel, and (b) ultra-fast cache for revoked `token_version` / disabled user flags and API rate limiting.

### 3.4 Asynchronous Worker Tier
- Isolates heavy operations from API request threads:
  - **Call Recording Archival**: Downloads audio from the telephony provider upon webhook notification, verifies checksum, encrypts/uploads to S3, and chains the AI job.
  - **AI Pipeline**: Runs audio preprocessing, multilingual ASR + speaker diarization, structured requirement/price extraction, and deterministic price comparison.
  - **Bulk Excel Processing**: Parses uploaded spreadsheets safely (mitigating formula injection and oversized files) and batch-upserts customers with validation error reports.

---

## 4. Key Architectural Decisions (ADRs)

| Decision ID | Decision | Rationale | Trade-off / Mitigation |
| :--- | :--- | :--- | :--- |
| **ADR-01** | **Modular Monolith in FastAPI + Async Workers** | Fast iteration, single transactional boundary for inventory/bookings/audit logs, and clean module isolation without distributed tracing complexity early on. | Requires discipline to avoid cross-module direct SQL joins across unrelated aggregates; mitigated via module service interfaces. |
| **ADR-02** | **Single Unified Flutter App with Server-Driven Role Shell** | Simplifies deployment, store publishing, and shared offline/UI components while meeting the single-app requirement. | Risk of Admin UI code shipping in binary; mitigated by strict backend RBAC on every endpoint so UI code alone grants zero data access. |
| **ADR-03** | **Logical Multi-Tenancy (`company_id` + optional Postgres RLS)** | Cost-effective onboarding for dozens/hundreds of Indian builders with simple migrations compared to database-per-tenant. | Cross-tenant leakage risk if a query omits `company_id`; mitigated by repository base enforcement, automated tenant-isolation tests, and Postgres RLS. |
| **ADR-04** | **Deterministic Price Comparator + Human Review Over Pure LLM Decisions** | LLMs handle noisy multilingual speech well, but deterministic SQL/rule math guarantees exact comparison against approved ₹ prices and avoids false fraud accusations. | Requires currency normalization and charge-component awareness (base vs all-inclusive); surfaced transparently to the Admin reviewer. |
| **ADR-05** | **Backend-Enforced Office Network Gating** | Client Wi-Fi SSID checks on mobile OSes are unreliable and bypassable; backend IP/gateway attestation enforces real office presence for calling. | Offices with dynamic ISP IPs need a static IP, office VPN, or lightweight LAN attestation token (detailed in Doc 06 & Doc 10). |
