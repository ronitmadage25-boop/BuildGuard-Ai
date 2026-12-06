# BuildGuard AI — Exotel Phase 5 Integration, Feasibility Findings, and Limitations

> **Status Summary**: Phase 5 Step 1 implements the complete PostgreSQL schema, Alembic migration (`4bb0cf719bff`), Exotel Voice v1 Click-to-Call adapter, office network IP/CIDR enforcement, webhook security, private recording storage, and automated tests. Live two-phone PSTN calling has **not** yet been tested against a funded/KYC-approved Exotel production account and requires physical-phone verification once company KYC and virtual numbers are provisioned.

---

## 1. Official Exotel Voice v1 Architecture & Verified API Findings

1. **Click-to-Call (Connect Two Numbers)**:
   - Endpoint: `POST https://{subdomain}/v1/Accounts/{AccountSid}/Calls/connect.json`
   - Regional subdomains:
     - India (Mumbai cluster): `api.in.exotel.com`
     - Singapore cluster (default for older accounts): `api.exotel.com`
   - Authentication: HTTP Basic Auth (`EXOTEL_API_KEY:EXOTEL_API_TOKEN`) + `Content-Type: application/x-www-form-urlencoded`.
   - Parameters used: `From` (salesperson mobile, dialed first), `To` (customer mobile, dialed after salesperson answers), `CallerId` (ExoPhone virtual DID), `CallType=trans`, `Record=true|false`, `RecordingChannels=dual|single`, `CustomField` (internal BuildGuard `BusinessCall.id`), `StatusCallback`, `StatusCallbackContentType=application/json`, `StatusCallbackEvents[]` (`terminal`, `answered`).
2. **Call Details Fallback Synchronization**:
   - Endpoint: `GET https://{subdomain}/v1/Accounts/{AccountSid}/Calls/{CallSid}.json`
   - Because Exotel notes that `Duration` and final billing/`RecordingUrl` values can lag briefly after call disconnect, `POST /api/v1/calling/calls/{call_id}/sync` reconciles delayed call states and recording URLs safely.
3. **Dual-Party Recording & Audio Channels**:
   - Supports `Record=true` with `RecordingChannels=dual` (stereo track separating agent/customer channels where supported by Exotel) or `single`.
   - **Limitation on Simultaneous Pre-Bridge Consent Notice**: Exotel's direct `Calls/connect` two-number call accepts optional `WaitUrl` (`.wav` < 2 MB played while bridging), which plays to the waiting first party rather than an interactive IVR greeting to both parties simultaneously. True pre-bridge automated disclosure announcements require configuring an **Exotel App Bazaar Flow (`Url`)** containing a **Greeting / Audio Disclosure Applet** prior to connecting (`Connect` applet). BuildGuard AI tracks `consent_notice_status` honestly (`IN_APP_ACKNOWLEDGED`, `PROVIDER_PROMPT_CONFIGURED`, or `PROVIDER_PROMPT_UNVERIFIED`) without fabricating announcement guarantees.
4. **Recording Retrieval Security**:
   - Exotel recording URLs are private by default and require HTTP Basic Auth (`API Key` + `API Token`), IP allowlisting, or short-lived `PreSignedRecordingUrl` links (typically 5–60 minute TTL).
   - BuildGuard AI downloads recordings server-side into private `StorageBackend` storage, validates audio headers and SHA-256 checksums, blocks SSRF hosts, omits Exotel Basic Auth headers when fetching third-party pre-signed S3 URLs, and serves playback strictly through administrator-only authenticated endpoints (`/api/v1/calling/calls/{call_id}/recording/stream`).
5. **Webhook Security**:
   - Exotel Voice v1 callbacks support HTTPS + Exotel IP allowlisting, shared callback verification tokens (`?token=...`), and HMAC-SHA256 headers (`X-Exotel-Signature: sha256=...` used on modern Exotel CQA/WhatsApp webhooks).
   - BuildGuard AI fails **closed** if no webhook authentication (`EXOTEL_WEBHOOK_TOKEN`, `EXOTEL_WEBHOOK_HMAC_SECRET`, or `EXOTEL_WEBHOOK_ALLOWED_CIDRS`) is configured, verifies credentials in constant time (`hmac.compare_digest`), deduplicates retries by `event_key`, and guards against out-of-order late events regressing terminal call states.

---

## 2. Exotel India KYC, Trial Limitations, and Pricing Findings

- **Mandatory Business KYC (TRAI Compliance)**: Production Indian DIDs (**ExoPhones**) require corporate KYC submission (Company registration/COI, GST, Entity PAN, Authorized Signatory documentation, and office address verification).
- **Trial Account Limitations**:
  - Unverified trial accounts typically receive promotional evaluation credits (~INR 500–1,000) and 1 sandbox ExoPhone.
  - Outbound calls in Trial Mode are strictly restricted to a small whitelist of verified phone numbers (**maximum ~10 numbers**). Calling arbitrary customer numbers is blocked until KYC approval and paid activation.
- **Commercial Pricing & Two-Leg PSTN Reality**:
  - Click-to-Call bridges **two cellular PSTN legs** (`Exotel -> Salesperson` + `Exotel -> Customer`), meaning call minutes consume **2x PSTN leg charges** concurrently in addition to recurring platform subscription plans (historically entry/mid/enterprise tiers plus DID rentals, DLT charges, and 18% GST).
  - Verify current exact rates directly in your Exotel commercial proposal before rollout.

---

## 3. Office Network Authorization Boundaries & Limitations

- Authorized office IPs/CIDRs are stored in `authorized_office_networks` per company. Wildcards (`0.0.0.0/0`, `::/0`) and overly broad subnets are rejected.
- **Anti-Spoofing Protection**: Client-reported Wi-Fi SSIDs are never trusted. `X-Forwarded-For` / `X-Real-IP` headers are **ignored** unless the immediate TCP socket peer IP matches `TRUSTED_PROXY_CIDRS` (evaluating right-most non-trusted proxy IP).
- **Scope at Call Initiation**: Office network authorization is verified **at call initiation time** (`GET /calling/eligibility` and atomically inside `POST /calling/calls`). Because bridged legs travel over the cellular PSTN network once connected, an established cellular conversation may continue if the office Wi-Fi disconnects mid-call.
- **Dynamic ISP IPs & Shared Networks**: Residential/branch fiber connections (e.g., Airtel/JioFiber) often rotate public IPs or share CGNAT subnets; administrators should use either a static business IP, office VPN egress gateway (`CORPORATE_VPN`), or updated office CIDRs.
- **Ordinary CRM Unblocked**: Lead updates, inventory checks, bookings, and construction photos remain fully functional over mobile data outside office networks.

---

## 4. Exotel Account Setup Instructions

1. Sign up at [Exotel](https://my.exotel.com) under an Indian business entity and submit KYC documents (COI, PAN, GST, Authorized Signatory) to lift the 10-number trial sandbox limit.
2. Provision or verify an **ExoPhone** virtual business number supporting voice.
3. Retrieve your regional API cluster (`api.in.exotel.com` for Mumbai or `api.exotel.com` for Singapore), **Account SID**, **API Key**, and **API Token** from Exotel Dashboard -> API Settings.
4. (Optional for pre-bridge IVR disclaimer) Create an Exotel App Bazaar flow with a **Greeting** applet reading the call-recording disclosure followed by a **Connect** applet, and record the `flow_app_id`.
5. Configure your public HTTPS backend URL (`TELEPHONY_PUBLIC_BASE_URL`) and webhook secret (`EXOTEL_WEBHOOK_TOKEN` and/or `EXOTEL_WEBHOOK_ALLOWED_CIDRS`).
6. Populate private `backend/.env` variables (never commit real secrets to Git):
   - `TELEPHONY_PROVIDER=exotel` (or keep `mock` in local non-funded dev)
   - `TELEPHONY_PUBLIC_BASE_URL=https://your-api-domain`
   - `TRUSTED_PROXY_CIDRS=["..."]`
   - `EXOTEL_ACCOUNT_SID=...`
   - `EXOTEL_API_KEY=...`
   - `EXOTEL_API_TOKEN=...`
   - `EXOTEL_SUBDOMAIN=api.in.exotel.com`
   - `EXOTEL_CALLER_ID=+91...`
   - `EXOTEL_RECORDING_CHANNELS=dual`
   - `EXOTEL_WAIT_URL=` (optional `.wav` URL < 2 MB)
   - `EXOTEL_FLOW_URL=` (optional App Bazaar flow URL)
   - `EXOTEL_WEBHOOK_TOKEN=...`
   - `EXOTEL_WEBHOOK_HMAC_SECRET=` (if HMAC header enabled)
   - `EXOTEL_WEBHOOK_ALLOWED_CIDRS=["..."]`
   - `RECORDING_RETENTION_DAYS=180`
7. Before calling live customers, run end-to-end physical-phone testing between a registered salesperson mobile and a test customer mobile to confirm Leg A ring, Leg B bridge, audio disclosure clarity, `StatusCallback` webhook arrival, dual-channel recording quality, and authorized admin playback.
