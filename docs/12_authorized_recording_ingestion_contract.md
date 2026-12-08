# Authorized Recording Ingestion Contract & Development Restart Guide

## 1. Purpose

BuildGuard AI Phase 6.5 separates **authorized business audio capture/telephony providers** from the **AI processing pipeline**.  
Instead of binding transcription or price verification to a single vendor API or unapproved phone-call recorder hacks, any future approved business calling connector or authorized device sync service delivers recordings through one strictly validated, admin-only ingestion contract:

`POST /api/v1/ai/transcription/ingest`

Only genuine authorized recordings are admitted:
- `MANUAL_UPLOAD` (admin web studio upload)
- `AUTHORIZED_DEVICE_RECORDING` (future approved company-device recording connector)
- `APPROVED_TELEPHONY_RECORDING` (future approved telephony provider webhooks/sync)

Synthetic `MOCK` test calls (`BusinessCall.is_simulated = true`) are **strictly excluded** from automated AI ingestion and overview intelligence counts.

---

## 2. Ingestion Endpoint Contract (`POST /api/v1/ai/transcription/ingest`)

**Authorization:** `ADMIN` bearer JWT required (`require_admin`). Salesperson tokens receive `403 Forbidden`. All company lookups are strictly tenant-scoped.

**Content-Type:** `multipart/form-data`

| Field | Type | Required | Rules & Validation |
|---|---|---|---|
| `file` | Binary UploadFile | Yes | Validated via magic bytes, decoder probe, size limit (`MAX_AUDIO_UPLOAD_MB`), and duration limit (`MAX_AUDIO_DURATION_MINUTES`). |
| `ingestion_provider` | String | Yes | Provider identifier normalized uppercase (e.g., `AUTHORIZED_DEVICE_SYNC`, `EXOTEL_APPROVED`). Minimum 2 chars. |
| `external_recording_id` | String | Yes | Provider-unique ID. Combined with `(company_id, ingestion_provider)` for idempotent deduplication. |
| `title` | String | Yes | Human-readable label (truncated cleanly to 200 chars). |
| `consent_confirmed` | Boolean | Yes | **Must be `true`**. Unconsented recordings are rejected (`400`). |
| `consent_reference` | String | No | Policy/IVR/notice reference identifier stored alongside the recording. |
| `customer_id` | UUID | No | Must belong to the admin's company (`404` otherwise). |
| `employee_id` | UUID | No | Must belong to the admin's company (`404` otherwise). |
| `business_call_id` | UUID | No | Must belong to the admin's company (`404` otherwise) and **must NOT be synthetic `is_simulated=true` (`400`)**. |
| `recorded_at` | ISO-8601 DateTime | No | Defaults to `business_call.initiated_at` or current UTC timestamp. |
| `expected_sha256` | Hex SHA-256 | No | If provided, verified strictly against uploaded bytes (`400` on mismatch). |
| `start_pipeline` | Boolean | No | Overrides `CompanyAiPreferences.auto_run_pipeline_on_authorized_ingestion`. |
| `requested_language` | String | No | `auto` (default), `en`, `hi`, or `mr`. |

### Guardrails & Deduplication
1. **Provider Deduplication:** If an `AVAILABLE` recording already exists for `(company_id, ingestion_provider, external_recording_id)`, the endpoint returns `deduplicated: true` with the existing `recording_id` and latest `pipeline_run` without storing duplicate files or re-queueing work.
2. **Call Checksum Deduplication:** If `business_call_id` is supplied and an `AVAILABLE` recording with the same `sha256_checksum` is already linked, returns `409 Conflict`.
3. **Private Storage:** Audio files are stored outside the static webroot under `PRIVATE_STORAGE_DIR` (`storage/private`) and served only through authenticated admin streaming endpoints with `Cache-Control: no-store`.
4. **Audit Trail:** Every accepted ingestion records an `AI_AUTHORIZED_RECORDING_INGESTED` entry in `audit_logs`.

---

## 3. Scope Boundary (Telephony & Call Recording on Hold)

The following remain **strictly on HOLD** during Phase 6.5:
- Live Exotel telephony configuration and webhooks (telephony stays in `MOCK` mode).
- ShizuCallRecorder / Android Accessibility / VoIP background tapping or OEM personal SIM interception.
- Physical Android device rollout outside approved development/emulator testing.

When telephony integration resumes in a future phase, the provider bridge simply submits recorded audio and verified consent metadata into `/api/v1/ai/transcription/ingest` with `ingestion_provider` and `external_recording_id`.

---

## 4. Complete Windows Restart & Verification Procedure

### Prerequisites
1. **PostgreSQL** running locally on `127.0.0.1:5432`.
2. **Ollama** active on `http://127.0.0.1:11434` with `qwen3:4b` pulled (`ollama pull qwen3:4b`).
3. **`backend/.env`** configured locally (never committed to Git).
4. Apply any pending migrations inside `backend/`:
   ```powershell
   cd backend
   .\.venv\Scripts\alembic.exe upgrade head
   ```

### One-Command Startup (`scripts/start_dev.ps1`)
From the repository root in PowerShell:
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_dev.ps1
```
This script verifies PostgreSQL and Ollama availability, avoids duplicate background processes, and ensures the following services are running cleanly:
- FastAPI API server on `http://127.0.0.1:8000`
- Sequential local AI workers:
  - `python -m app.workers.transcription_worker` (Faster-Whisper)
  - `python -m app.workers.diarization_worker` (Pyannote Community-1)
  - `python -m app.workers.analysis_worker` (Pipeline coordinator + Ollama Qwen3 + Database Price Verification + Unified Reports)
- Admin Web Vite dev server on `http://localhost:5173`

### Android Emulator Launch
```powershell
cd mobile_app
C:\src\flutter\bin\flutter.bat run -d emulator-5554 --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

### Verification Checklist After Restart
1. Check `GET http://127.0.0.1:8000/api/v1/health`.
2. Sign in to Admin Web (`http://localhost:5173`) -> **AI Insights** -> **AI System Status** tab to confirm workers (`RECENT` / `IDLE`) and engines (Faster-Whisper, Pyannote, Ollama Qwen3) report `AVAILABLE` without exposing secrets.
3. On Android emulator, sign in as Admin -> **More** -> **AI Intelligence Center** -> **System & Queue** to verify mobile connectivity and live pipeline status.
