# BuildGuard AI — Exotel Live Integration & Configuration Guide (Phase 5.3)

> [!IMPORTANT]
> **Current Workspace Mode**: BuildGuard AI runs in **`MOCK` simulation mode** in development so CRM workflows, mobile Click-to-Call flows, and admin audio playback can be validated without paid PSTN telecom lines or fabricated credentials. Do **not** enable `EXOTEL` in production without legitimate Exotel credentials, Indian KYC approval, and verified pre-bridge disclosure configuration.

---

## 1. Required Exotel Account & Compliance Prerequisites

1. **Account Tier & India Region**:
   - Register an Exotel India account and select the Mumbai API cluster (`api.in.exotel.com`) for low-latency Indian PSTN routing (`api.exotel.com` is supported only for Singapore cluster accounts).
   - **Trial Account Limits**: Exotel Trial accounts restrict Click-to-Call bridging to **up to 10 verified phone numbers** (both the salesperson leg and the customer test phone must be verified inside your Exotel dashboard).
   - **Production Account Eligibility**: Complete Indian Telecom / DLT / Business **KYC verification** inside Exotel before placing calls to unverified prospective buyers. Confirm KYC inside **Calling Settings -> Confirm Exotel KYC Approved** (`EXOTEL_KYC_VERIFIED=true`).
2. **Verified Virtual Business Number (ExoPhone)**:
   - Provision an ExoPhone in Exotel and record its E.164 format (e.g., `+918045678900`) as `EXOTEL_CALLER_ID`.
   - Every Click-to-Call call uses `CallType="trans"` and presents this ExoPhone to both parties instead of exposing the salesperson's personal SIM caller ID when supported by carrier policy.
3. **API Credentials (Backend Environment Only — Never Mobile/Web Clients)**:
   - Generate an API Key and API Token under **Exotel Dashboard -> Settings -> API Settings**.
   - Store them strictly in `backend/.env`:
     - `EXOTEL_ACCOUNT_SID=<your_exotel_sid>`
     - `EXOTEL_API_KEY=<your_exotel_api_key>`
     - `EXOTEL_API_TOKEN=<your_exotel_api_token>`
     - `EXOTEL_SUBDOMAIN=api.in.exotel.com`
     - `EXOTEL_CALLER_ID=+918045678900`
     - `EXOTEL_RECORDING_CHANNELS=dual` (`dual` separates salesperson vs customer audio channels for clear review)

---

## 2. Mandatory Recording Disclosure & Pre-Bridge Flow Setup

Exotel `POST /v1/Accounts/{sid}/Calls/connect.json` bridges two PSTN numbers (`From` = Salesperson cellular mobile, `To` = Customer cellular mobile). Salesperson in-app consent alone does **not** notify the customer. Therefore, BuildGuard AI blocks live `EXOTEL` calls unless one of the following carrier-side prompts is configured:

1. **Option A (Recommended): Exotel App Bazaar Flow Greeting (`EXOTEL_FLOW_GREETING`)**
   - In **Exotel App Bazaar**, build a Voice Flow with a short **Greeting Applet** stating:
     > *"Notice: This business call with Skyline Builders is recorded for quality and pricing accuracy."*
     followed by a **Connect Applet** bridging the customer.
   - Set either:
     - `flow_app_id` in Admin **Calling Settings**, **OR**
     - `EXOTEL_FLOW_URL=http://my.exotel.com/<sid>/exoml/start_voice/<flow_app_id>` in `backend/.env`.
   - Select **Exotel Flow Greeting Applet** in Admin Calling Settings.
2. **Option B: Exotel Wait Audio Prompt (`EXOTEL_WAIT_URL`)**
   - Host an HTTPS or Exotel-accessible `.mp3`/`.wav` disclosure prompt.
   - Set `EXOTEL_WAIT_URL=https://<your-host>/audio/recording-notice.mp3` in `backend/.env` and select **Exotel WaitUrl Audio Prompt** in Admin Calling Settings.

---

## 3. Public HTTPS Webhook & Authentication Configuration

For real-time lifecycle updates (`INITIATED -> QUEUED -> RINGING -> IN_PROGRESS -> COMPLETED`) and automated recording download (`PreSignedRecordingUrl` / `RecordingUrl`), Exotel servers must reach your backend over public HTTPS:

1. Set `TELEPHONY_PUBLIC_BASE_URL=https://api.yourdomain.com` (never `http://` in production; for temporary staging tests, use an authenticated HTTPS reverse tunnel pointing to port `8000` cleanly without modifying firewall/access controls).
2. Configure **fail-closed webhook authentication** in `backend/.env` (at least one mechanism is enforced by `ExotelTelephonyProvider.verify_and_parse_webhook`):
   - `EXOTEL_WEBHOOK_TOKEN=<long_random_secret>` (appended cleanly to Exotel `StatusCallback` URL and verified with constant-time comparison)
   - `EXOTEL_WEBHOOK_HMAC_SECRET=<hmac_secret>` (verified against `X-Exotel-Signature` / `X-Signature` SHA-256 HMAC)
   - `EXOTEL_WEBHOOK_ALLOWED_CIDRS=["<exotel_egress_cidr>"]` (only when `TRUSTED_PROXY_CIDRS` accurately reflects your ingress proxy)

Example complete production snippet in `backend/.env`:

```dotenv
TELEPHONY_PROVIDER=exotel
TELEPHONY_PUBLIC_BASE_URL=https://api.yourdomain.com
EXOTEL_ACCOUNT_SID=your_sid_here
EXOTEL_API_KEY=your_api_key_here
EXOTEL_API_TOKEN=your_api_token_here
EXOTEL_SUBDOMAIN=api.in.exotel.com
EXOTEL_CALLER_ID=+918045678900
EXOTEL_RECORDING_CHANNELS=dual
EXOTEL_FLOW_URL=http://my.exotel.com/your_sid_here/exoml/start_voice/123456
EXOTEL_KYC_VERIFIED=true
EXOTEL_WEBHOOK_TOKEN=replace_with_32_byte_random_token
```

---

## 4. Physical Two-Phone Live Verification Checklist

Once valid Exotel credentials, KYC/trial verified handsets, and an HTTPS webhook URL are configured:

1. Confirm all 5 readiness checks pass in **Admin Web -> Calling Settings** (green badges for Credentials, ExoPhone Caller ID, Webhook Auth, Indian KYC, and Pre-Bridge Disclosure Flow).
2. Add the test workstation/office public IPv4 `/32` CIDR under **Authorized Office Networks**.
3. Ensure the salesperson user has a real cellular SIM phone number configured in **Employee Cellular Number Validation**, and the prospective test customer has a second real cellular phone with informed consent.
4. From the salesperson mobile app, tap **Call Customer**, review the cellular incoming-first explanation, acknowledge the recording notice, and confirm.
5. Verify:
   - Salesperson handset rings first from the ExoPhone virtual number.
   - Upon salesperson pickup, customer handset rings and plays the recording disclosure greeting before bridging.
   - Both parties speak briefly and end the call on the native phone dialer.
   - Backend receives the `terminal` webhook (`COMPLETED`) or syncs via `POST /api/v1/calling/calls/{id}/sync`, downloads the audio file, validates MIME/audio headers, and stores it privately (`AVAILABLE` / `STORED`).
   - Open **Admin Web -> Calls & Recordings** (and Admin Mobile) and verify playback streams cleanly and both voices are audible.
