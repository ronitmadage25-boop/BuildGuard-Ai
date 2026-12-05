# BuildGuard AI — Business Calling Architecture

## 1. Design Objectives & Privacy Boundaries

BuildGuard AI enables salespersons to place trackable, centrally recorded business calls to prospective buyers directly from the Flutter mobile application while respecting strict operational and privacy boundaries:

1. **Authorized Office Network Only**: Business calling is permitted **only** when the backend verifies the calling request originates from an authorized builder office network.
2. **Mobile Data for Everything Else**: All non-calling CRM features (lead viewing, site visit check-ins, follow-ups, photo uploads, approved price lookup) remain fully accessible over mobile cellular data.
3. **Customer Accessibility**: Customers receive ordinary PSTN/SIM phone calls on their regular mobile numbers—no mobile app or internet connection is required on the customer side.
4. **No Personal Call Monitoring**: Personal calls placed through the native phone dialer outside BuildGuard AI are never logged, intercepted, or recorded. The mobile app requests **zero** permissions to read call logs (`READ_CALL_LOG`) or passively monitor device microphones.
5. **Dual-Party Recording Notice**: Both the salesperson (via an explicit in-app notice/banner) and the customer (via an automated pre-conversation audio announcement) are informed that the business call is recorded.

---

## 2. Backend-Enforced Office Network Authorization

### 2.1 Why Client-Side Wi-Fi Checks Are Insufficient
Checking a Wi-Fi SSID (network name) inside Flutter is **not** a security control:
- Any user can create a personal mobile hotspot named `"BuilderOffice_WiFi"`.
- Modern Android and iOS restrict SSID/BSSID APIs behind coarse/fine location permissions and background location restrictions.
- Client-reported headers (`X-Wifi-SSID`) can be trivially forged.

### 2.2 Multi-Layer Server Verification Architecture
BuildGuard AI enforces network authorization entirely inside the FastAPI backend using **trusted edge network metadata** and optional **office gateway attestation**:

1. **Trusted Egress Public IP / CIDR Verification (Primary Baseline)**:
   - Each builder company registers one or more static office broadband public IPs / CIDRs (`authorized_networks`) or a corporate WireGuard/VPN gateway IP.
   - The reverse proxy (Nginx / Cloud ALB) strips untrusted client `X-Forwarded-For` headers and passes the true verified peer IP to FastAPI (`trusted_proxies` middleware).
   - FastAPI verifies `client_ip in company.authorized_cidrs`.
2. **Office Gateway / LAN Attestation Token (Optional Fallback for Dynamic ISP IPs)**:
   - For sales offices lacking a static public IP, an office-local lightweight attestation responder (or VPN concentrator on the office router) signs short-lived (`60-second`) cryptographic network leases reachable **only** over the private office LAN (`192.168.x.x` / `10.x.x.x`), paired with backend verification of ISP ASN/subnet continuity.
3. **Pre-Flight UX Check vs Atomic Enforcement**:
   - `GET /api/v1/calling/eligibility` lets Flutter update the UI badge (`"Office Network Verified"` vs `"Calling Unavailable Outside Office Network"`).
   - `POST /api/v1/calling/initiate` **re-evaluates network eligibility atomically** at call initiation time so switching from office Wi-Fi to mobile data mid-session cannot bypass enforcement.

```mermaid
flowchart TD
    Req["POST /api/v1/calling/initiate (Flutter App)"] --> Auth["Verify Active User + SALESPERSON/ADMIN + Lead Assignment"]
    Auth -->|"Unauthorized"| Deny403["HTTP 403 Denied"]
    Auth -->|"Authorized"| ExtractIP["Extract Verified Client IP from Trusted Reverse Proxy"]
    ExtractIP --> MatchCIDR{"Client IP in Company authorized_networks CIDR?"}
    MatchCIDR -->|"Yes"| PolicyOK["Network Authorized"]
    MatchCIDR -->|"No"| CheckLease{"Optional Office LAN Attestation Lease Enabled & Valid?"}
    CheckLease -->|"No"| DenyNet["HTTP 403 OFFICE_NETWORK_REQUIRED (CRM Still Works on Mobile Data)"]
    CheckLease -->|"Yes"| PolicyOK
    PolicyOK --> Trigger["Create call_sessions Record & Invoke Cloud Telephony API"]
```

---

## 3. Call Initiation & Recording Lifecycle

> **Architectural Note on Calling Mechanism**: Subject to the telephony feasibility spike documented in [10_telephony_feasibility.md](file:///c:/Users/RONIT%20MADAGE/OneDrive/Desktop/SEM%205/PROJECTS/Buildguard%20ai/docs/10_telephony_feasibility.md), the primary low-risk pattern for India is **Server-Initiated Two-Leg PSTN Bridging (Click-to-Call)**, with **In-App VoIP (WebRTC/SIP)** evaluated as a secondary candidate if provider Flutter SDKs and DoT regulatory compliance are verified.

### 3.1 Two-Leg PSTN Bridge Flow (Baseline Design)
1. Salesperson opens an assigned customer inside the Flutter app on the office network and taps **Call Customer (Business Line)**.
2. Flutter displays the pre-call compliance reminder (`"Business calls are recorded for quality and pricing accuracy"`) and sends `POST /api/v1/calling/initiate` with `customer_id` and optional `flat_id`.
3. Backend validates:
   - User is `ACTIVE` and assigned to `customer_id` (or is `COMPANY_ADMIN`).
   - Request IP passes `authorized_networks` verification.
   - Customer is not flagged `DO_NOT_CALL` / DND-restricted without inquiry consent.
4. Backend creates `call_sessions` (`status = INITIATED`, `network_verified = true`) and calls the Indian cloud telephony provider API:
   - **Leg A**: Dials the salesperson's registered business phone/SIP endpoint (or initiates VoIP leg if WebRTC is chosen).
   - **Leg B**: Once Leg A answers, dials the customer's standard SIM phone number using the builder's masked/business caller ID (Virtual Number / DID).
5. **Customer Announcement**: Before bridging voice audio, the telephony IVR plays a brief clear prompt (e.g., `"Welcome to [Builder Name]. This business call is being recorded."`) and updates `consent_announced = true`.
6. **Status & Recording Webhooks**:
   - Provider sends signed webhooks (`ringing`, `answered`, `completed`) updating `call_sessions`.
   - When `recording_ready` arrives, FastAPI validates the webhook HMAC signature and enqueues an async worker job to download the recording over HTTPS, verify its SHA-256 checksum, encrypt and store it in private S3 storage (`call_recordings`), and dispatch the AI pipeline job.

```mermaid
sequenceDiagram
    actor Sales as Salesperson (Flutter App)
    participant API as FastAPI Calling Service
    participant DB as PostgreSQL
    participant Tel as Indian Cloud Telephony Provider
    actor Cust as Customer (Ordinary SIM Phone)
    participant Worker as Recording & AI Worker
    participant S3 as Private S3 Storage

    Sales->>API: POST /api/v1/calling/initiate (customer_id, flat_id)
    API->>DB: Verify assignment & office IP in authorized_networks
    DB-->>API: Verified
    API->>DB: Insert call_sessions (INITIATED)
    API->>Tel: Trigger Bridged Call (Leg A Salesperson, Leg B Customer, Record=True)
    Tel-->>Sales: Ring Salesperson Business Endpoint (Leg A)
    Sales->>Tel: Answer Leg A
    Tel-->>Cust: Dial Customer SIM Number (Leg B)
    Cust->>Tel: Answer Leg B
    Tel-->>Cust: Play Automated Call Recording Notice
    Tel-->>Sales: Bridge Audio + Start Recording
    Note over Sales,Cust: Business Conversation (Hindi / Marathi / English)
    Tel->>API: Signed Webhook (call.completed + recording_url)
    API->>DB: Update call_sessions (COMPLETED, duration)
    API->>Worker: Enqueue Download & AI Analysis Job
    Worker->>Tel: Fetch Recording over TLS
    Worker->>S3: Upload Encrypted Recording (recordings/company_id/call_id)
    Worker->>DB: Insert Immutable call_recordings Metadata + SHA-256
    Worker->>Worker: Trigger AI Transcription & Price Integrity Pipeline
```

---

## 4. Recording Retention, Access & Immutability

- **Zero Client-Side Storage**: Recordings are never stored unencrypted on the salesperson's phone.
- **No Deletion by Salespersons**: Salespersons have **no** API endpoint or permission to delete or alter business call recordings. Even `COMPANY_ADMIN` accounts cannot hard-delete evidentiary recordings within the company's configured compliance retention window (`is_immutable = true`).
- **Pre-Signed Playback**: When an authorized Admin (or owning Salesperson for own calls, if company policy permits) plays back a call, the backend issues a short-lived (`60–120s`) pre-signed S3 GET URL and logs the playback event in `audit_logs`.
- **Failure Handling**:
  - If the office network drops before initiation: call blocked cleanly with actionable error (`OFFICE_NETWORK_REQUIRED`).
  - If the telephony webhook delivery fails or lags: a scheduled reconciliation job polls the provider's Call Detail Record (CDR) API for `IN_PROGRESS`/`INITIATED` sessions older than 15 minutes to prevent orphaned calls or missing recordings.
