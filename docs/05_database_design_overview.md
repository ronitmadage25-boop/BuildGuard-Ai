# BuildGuard AI — Database Design Overview

## 1. Persistence Strategy

- **Engine**: PostgreSQL 16+
- **ORM & Migrations**: SQLAlchemy 2.0 (async `asyncpg` driver) + Alembic versioned migrations.
- **Primary Keys**: `UUID` (UUIDv7 preferred at application/DB boundary for chronological index locality).
- **Multi-Tenant Isolation**: Every tenant-owned table includes a non-null `company_id` foreign key referencing `companies.id`, indexed as leading column `(company_id, ...)` and backed by application-layer query filtering (plus optional PostgreSQL Row-Level Security policies as defense-in-depth).
- **Monetary Precision**: All prices, budgets, and quotes are stored in **Indian Rupees (`INR`)** using exact `NUMERIC(14, 2)` or integer paise (`BIGINT`)—never floating-point types. (Design baseline uses `NUMERIC(14, 2)` INR for clear readability across ₹ lakhs/crores and exact decimal arithmetic).
- **Timestamps**: All timestamps stored in UTC (`TIMESTAMPTZ`), formatted to `Asia/Kolkata` (`IST`) at presentation layers.

---

## 2. Core Entity Domains

### 2.1 Tenancy, Identity & Office Networks
- `companies`: Builder organization profile, status (`ACTIVE`, `SUSPENDED`), retention settings, calling configuration flags.
- `authorized_networks`: Allowed egress public IPv4/IPv6 CIDR blocks, VPN gateway identifiers, or office LAN attestation keys per `company_id` with `label` (e.g., `"Pune HQ Fiber"`), `is_active`, and audit metadata.
- `users`: `company_id`, `email` (unique globally or per-company; global unique email simplifies login UX), `phone_e164`, `full_name`, `role` (`COMPANY_ADMIN`, `SALESPERSON`), `status` (`PENDING_ACTIVATION`, `ACTIVE`, `DISABLED`), `password_hash` (Argon2id), `token_version`, `mfa_enabled`.
- `user_mfa_devices`: Encrypted TOTP secret + hashed recovery backup codes per admin user.
- `user_activations` & `password_reset_tokens`: Single-use SHA-256 token hashes with `expires_at` and `used_at`.
- `refresh_sessions`: Token family ID, token hash, parent token ID, device fingerprint, `expires_at`, `used_at`, `revoked_at`.

### 2.2 Real Estate Inventory, Pricing & Construction
- `projects`: Builder projects (`company_id`, `name`, `rera_registration_no`, `city`, `locality`, `status`).
- `buildings`: Towers/wings inside a project (`company_id`, `project_id`, `name`, `total_floors`).
- `floors`: Floors inside a building (`company_id`, `building_id`, `floor_number`, `label`).
- `flats`: Individual sellable units (`company_id`, `floor_id`, `unit_number`, `unit_type` e.g. `2BHK`, `carpet_area_sqft`, `super_builtup_sqft`, `facing`, `status` (`AVAILABLE`, `HOLD`, `BOOKED`, `SOLD`, `BLOCKED`), `approved_base_price`, `approved_all_inclusive_estimate`, `pricing_version`).
- `flat_price_history`: **Append-only** ledger recording every approved price change (`flat_id`, `previous_price`, `new_price`, `changed_by`, `reason`, `effective_from`).
- `construction_updates`: Milestone logs linked to `project_id` / optional `building_id` / `floor_id` (`title`, `completion_percent`, `notes`, `logged_by`, `logged_at`) with associated `media_assets`.

### 2.3 CRM, Leads, Visits, Follow-Ups & Bookings
- `customers`: Buyer records (`company_id`, `full_name`, `phone_e164`, `email`, `source` (`EXCEL_IMPORT`, `WALK_IN`, `REFERRAL`, `CAMPAIGN`), `assigned_to_user_id`, `pipeline_stage`, `created_by`). Unique constraint / deduplication check on `(company_id, phone_e164)`.
- `lead_assignments`: Immutable history of lead ownership (`customer_id`, `from_user_id`, `to_user_id`, `assigned_by`, `reason`, `assigned_at`).
- `customer_requirements`: Structured buyer profile (`customer_id`, `min_budget`, `max_budget`, `preferred_unit_types`, `preferred_project_id`, `possession_timeline`, `notes`).
- `site_visits`: Scheduled and completed visits (`company_id`, `customer_id`, `salesperson_id`, `project_id`, `flat_id`, `scheduled_at`, `status`, `visit_notes`).
- `follow_ups`: Scheduled tasks (`company_id`, `customer_id`, `salesperson_id`, `due_at`, `status`, `outcome_notes`).
- `bookings`: Deal submissions (`company_id`, `customer_id`, `flat_id`, `salesperson_id`, `submitted_price`, `approved_price_snapshot`, `price_variance`, `status` (`PENDING_APPROVAL`, `APPROVED`, `REJECTED`, `CANCELLED`), `reviewed_by`, `reviewed_at`, `review_remarks`).
- `media_assets`: Metadata for S3 objects (`company_id`, `entity_type`, `entity_id`, `s3_bucket`, `s3_key`, `mime_type`, `size_bytes`, `uploaded_by`).

### 2.4 Business Calling & AI Sales Integrity
- `call_sessions`: Initiated business calls (`company_id`, `salesperson_id`, `customer_id`, `flat_id`, `provider_name`, `provider_call_sid`, `caller_network_ip`, `network_policy_id`, `network_verified`, `consent_announced`, `status` (`INITIATED`, `RINGING`, `IN_PROGRESS`, `COMPLETED`, `FAILED`, `NO_ANSWER`), `started_at`, `ended_at`, `duration_seconds`).
- `call_recordings`: **Protected retention records** (`company_id`, `call_session_id`, `s3_key`, `sha256_checksum`, `duration_seconds`, `channels` (`MONO`/`STEREO`), `retention_until`, `is_immutable`).
- `ai_processing_jobs`: Async pipeline status (`company_id`, `call_session_id`, `status`, `attempt_count`, `error_message`, `started_at`, `completed_at`).
- `call_transcripts`: Summary metadata (`call_session_id`, `detected_languages`, `asr_provider`, `summary_text`, `overall_sentiment`).
- `transcript_segments`: Time-coded speaker utterances (`transcript_id`, `speaker_role` (`SALESPERSON`, `CUSTOMER`, `UNKNOWN`), `language_code`, `start_ms`, `end_ms`, `text`, `confidence`).
- `call_insights`: Structured extracted entities (`call_session_id`, `extracted_requirements_json`, `quoted_flat_ref`, `extracted_quoted_price`, `price_type` (`BASE`, `ALL_INCLUSIVE`, `AMBIGUOUS`), `evidence_segment_ids`, `extraction_confidence`).
- `price_mismatch_alerts`: Integrity flags (`company_id`, `call_session_id`, `salesperson_id`, `customer_id`, `flat_id`, `approved_price`, `quoted_price`, `variance_amount`, `variance_percent`, `severity`, `status` (`PENDING_REVIEW`, `UNDER_REVIEW`, `DISMISSED_FALSE_POSITIVE`, `CLARIFICATION_REQUESTED`, `CONFIRMED_POLICY_DEVIATION`, `ESCALATED`), `evidence_timestamp_ms`).
- `alert_reviews`: Human review actions (`alert_id`, `reviewed_by_admin_id`, `previous_status`, `new_status`, `review_notes`, `reviewed_at`).

### 2.5 Governance & Notifications
- `notifications`: User-targeted alerts (`company_id`, `recipient_user_id`, `type`, `title`, `body`, `reference_type`, `reference_id`, `read_at`).
- `audit_logs`: **Append-only** security & business audit ledger (`company_id`, `actor_user_id`, `actor_role`, `action`, `resource_type`, `resource_id`, `ip_address`, `metadata_json`, `created_at`).

---

## 3. Entity-Relationship Diagrams

### 3.1 Tenancy, Inventory & CRM Schema

```mermaid
erDiagram
    COMPANIES ||--o{ USERS : "employs"
    COMPANIES ||--o{ AUTHORIZED_NETWORKS : "configures"
    COMPANIES ||--o{ PROJECTS : "develops"
    COMPANIES ||--o{ CUSTOMERS : "owns"
    USERS ||--o{ REFRESH_SESSIONS : "holds"
    USERS ||--o| USER_MFA_DEVICES : "protects"
    USERS ||--o{ CUSTOMERS : "assigned_to"
    PROJECTS ||--o{ BUILDINGS : "contains"
    PROJECTS ||--o{ CONSTRUCTION_UPDATES : "tracks"
    BUILDINGS ||--o{ FLOORS : "contains"
    FLOORS ||--o{ FLATS : "contains"
    FLATS ||--o{ FLAT_PRICE_HISTORY : "audits"
    CUSTOMERS ||--o| CUSTOMER_REQUIREMENTS : "specifies"
    CUSTOMERS ||--o{ LEAD_ASSIGNMENTS : "history"
    CUSTOMERS ||--o{ SITE_VISITS : "schedules"
    CUSTOMERS ||--o{ FOLLOW_UPS : "requires"
    CUSTOMERS ||--o{ BOOKINGS : "requests"
    FLATS ||--o{ BOOKINGS : "subject_of"
    USERS ||--o{ BOOKINGS : "submits_or_reviews"
```

### 3.2 Business Calling, AI Pipeline & Integrity Review Schema

```mermaid
erDiagram
    COMPANIES ||--o{ CALL_SESSIONS : "scopes"
    USERS ||--o{ CALL_SESSIONS : "initiates"
    CUSTOMERS ||--o{ CALL_SESSIONS : "receives"
    AUTHORIZED_NETWORKS ||--o{ CALL_SESSIONS : "authorizes"
    CALL_SESSIONS ||--o| CALL_RECORDINGS : "produces"
    CALL_SESSIONS ||--o| AI_PROCESSING_JOBS : "triggers"
    CALL_SESSIONS ||--o| CALL_TRANSCRIPTS : "transcribed_as"
    CALL_TRANSCRIPTS ||--o{ TRANSCRIPT_SEGMENTS : "splits_into"
    CALL_SESSIONS ||--o| CALL_INSIGHTS : "extracts"
    CALL_SESSIONS ||--o{ PRICE_MISMATCH_ALERTS : "may_flag"
    FLATS ||--o{ PRICE_MISMATCH_ALERTS : "benchmarked_against"
    PRICE_MISMATCH_ALERTS ||--o{ ALERT_REVIEWS : "reviewed_by_admin"
    USERS ||--o{ ALERT_REVIEWS : "adjudicates"
    COMPANIES ||--o{ AUDIT_LOGS : "records"
    USERS ||--o{ NOTIFICATIONS : "receives"
```

---

## 4. Indexing & Integrity Constraints

- **Tenant Composite Keys & Indexes**:
  - `idx_customers_company_assignee` on `customers (company_id, assigned_to_user_id, pipeline_stage)`
  - `idx_flats_company_status` on `flats (company_id, floor_id, status)`
  - `idx_calls_company_salesperson_time` on `call_sessions (company_id, salesperson_id, started_at DESC)`
  - `idx_alerts_company_status` on `price_mismatch_alerts (company_id, status, created_at DESC)`
  - `idx_audit_company_time` on `audit_logs (company_id, created_at DESC)`
- **Double-Booking Prevention**: Partial unique index on `bookings (flat_id)` where `status IN ('APPROVED')` guarantees at the database level that two approved bookings cannot claim the same flat concurrently.
- **No Float Arithmetic**: Application and DB constraints enforce `submitted_price > 0`, `approved_base_price > 0`, and `completion_percent BETWEEN 0 AND 100`.
