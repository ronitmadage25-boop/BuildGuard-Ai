# BuildGuard AI — Security, Privacy & Compliance Architecture

## 1. Threat Model & Core Risk Areas

Because BuildGuard AI handles high-value property pricing, buyer PII, business voice recordings, and employee integrity flags across multiple competing builder companies, the primary threat vectors are:
1. **Cross-Tenant Data Leakage (BOLA / IDOR)**: One builder accessing another builder's leads, inventory prices, or recordings.
2. **Privilege Escalation**: A salesperson tampering with approved flat prices, accessing another employee's leads, elevating their role, or deleting incriminating call recordings.
3. **Account Takeover & Ex-Employee Persistence**: Stolen tokens or deactivated salespersons continuing to view customer phone numbers after leaving the company.
4. **Calling Policy Bypass**: Attempting to initiate business calls outside authorized office networks by spoofing headers or Wi-Fi names.
5. **Webhook & File Upload Attacks**: Forged telephony webhooks, malicious `.xlsx` macro/formula injection payloads, or unauthorized S3 bucket access.
6. **Privacy & AI Due-Process Violations**: Unconsented recording, personal call snooping, or false accusations driven by unverified ASR errors.

---

## 2. Defense-in-Depth Control Matrix

```mermaid
flowchart TD
    Edge["Edge Security: TLS 1.3 + HSTS + Rate Limiting + Trusted Proxy IP"] --> Auth["Identity Security: Argon2id + EdDSA JWT + Refresh Reuse Detection + Admin MFA"]
    Auth --> Authz["Authorization Security: Server Role Check + company_id Isolation + Postgres RLS + Ownership Guard"]
    Authz --> Domain["Domain Security: Immutable Price Ledger + Atomic Booking Lock + Office Network Gate"]
    Domain --> Data["Data & Media Security: Private Encrypted S3 + Pre-Signed URLs + Magic-Byte & Excel Sanitization"]
    Data --> Audit["Governance & Privacy: Append-Only Audit Logs + Dual-Party Consent + Human Review Gate"]
```

### 2.1 Application & API Security Controls (OWASP API Top 10)
- **Strict Tenant & Ownership Enforcement**: Repository base classes require `company_id` extracted from the verified server session; `GET/PATCH/DELETE` by UUID always filter `WHERE id = :id AND company_id = :company_id`. Optional PostgreSQL Row-Level Security (`SET LOCAL app.current_company_id`) acts as a second safety net.
- **Rate Limiting & Brute-Force Protection**: Redis sliding-window limits per IP and per email on `/auth/login`, `/auth/mfa/verify`, `/auth/forgot-password`, `/auth/activate`, and `/calling/initiate`.
- **Upload & Excel Import Hardening**:
  - Restrict image uploads to explicit allowlisted MIME types (`image/jpeg`, `image/png`, `image/webp`) verified via magic bytes (not file extensions), stripped of sensitive EXIF metadata if required, and size-capped (e.g., `10 MB`).
  - Excel imports validated strictly for max file size/row count, parsed safely (avoiding XML external entity `XXE` attacks with `defusedxml`-safe parsers), and escaped against CSV/spreadsheet formula injection (`=`, `+`, `-`, `@` prefixes) on export.
- **Webhook Verification**: Telephony callbacks require cryptographic HMAC signature verification against a per-provider webhook secret, timestamp tolerance check (`<= 5 min` replay window), and provider IP allowlist where available.
- **Transport & Web Hardening**: TLS 1.2+/1.3 mandatory in production, HSTS, strict Content-Security-Policy (CSP), `X-Content-Type-Options: nosniff`, and strict origin CORS limited to the Admin Web origin.

### 2.2 Storage & Secrets Management
- **S3-Compatible Storage**: All buckets configured `Block Public Access = ON` and encrypted at rest (`SSE-KMS` or `SSE-S3`). Access happens exclusively through time-limited pre-signed URLs (`<= 120s` for playback/download, `<= 300s` for upload) scoped to exact `object_key` and `content_type`.
- **Secrets Management**: JWT signing keys, database credentials, telephony API keys, and TOTP encryption keys stored in a secrets manager (AWS Secrets Manager / HashiCorp Vault / environment-injected KMS secrets)—never committed to Git or bundled into Flutter/React builds.
- **Flutter Mobile Hardening**: Tokens stored solely in `flutter_secure_storage` (Android Keystore / iOS Keychain); certificate pinning optional/configurable for production builds; sensitive screens protected against accidental OS task-switcher screenshots where appropriate.

---

## 3. Privacy, DPDP Act (2023) Alignment & Employee Boundaries

BuildGuard AI aligns with India's **Digital Personal Data Protection (DPDP) Act, 2023** and ethical workplace monitoring principles:

| Privacy Principle | Implementation in BuildGuard AI |
| :--- | :--- |
| **Strict Business vs Personal Separation** | Only calls explicitly initiated inside BuildGuard AI on an authorized office network are routed through the corporate telephony bridge. Native personal SIM dialer calls, personal contacts, SMS, and device call logs are **never** accessed (`READ_CALL_LOG`, `READ_SMS`, and background mic permissions are never requested). |
| **Notice & Informed Consent** | Employees see clear recording notice in-app and in employment onboarding; customers hear an automated recording disclosure on call connect before speaking with the salesperson. |
| **Purpose Limitation & Access Minimization** | Recordings and transcripts are accessible strictly to authorized `COMPANY_ADMIN` reviewers (and optionally the originating salesperson for their own call history). Salespersons cannot view peers' calls. |
| **Immutable Evidence Retention & Lifecycle** | Business recordings are immutable against employee tampering (`is_immutable = true`) and governed by builder-configured retention schedules (e.g., 180–365 days or until RERA/dispute hold expires), after which expired recordings can be securely purged via audited retention jobs. |
| **Data Residency & Vendor Processing** | Prefer hosting PostgreSQL, S3 buckets, and AI inference endpoints inside India regions (e.g., `ap-south-1` Mumbai / `ap-south-2` Hyderabad) and require Zero-Data-Retention (ZDR) terms if third-party ASR/LLM APIs are used. |

---

## 4. Ethical AI & Human-in-the-Loop Governance

1. **Probabilistic Indicators, Not Verdicts**: The AI system surfaces `"Potential Price Mismatch"` alerts accompanied by exact audio timestamps, speaker attribution, and confidence scores. It never displays `"Fraud Confirmed"` autonomously.
2. **Mandatory Human Verification**: Only an authenticated `COMPANY_ADMIN` can review the audio clip alongside the approved price sheet and mark an alert as `CONFIRMED_POLICY_DEVIATION` or `DISMISSED_FALSE_POSITIVE`.
3. **Explainability & Dispute Fairness**: Salespersons and admins rely on preserved, unedited audio evidence so false alarms caused by ASR misrecognition (e.g., *"fifteen"* vs *"fifty"*, or customer-stated budget vs salesperson quote) or legitimate tax/stamp-duty inclusive quotes are quickly cleared without unfair penalization.
