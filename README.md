# BuildGuard AI

BuildGuard AI is a production-oriented real estate CRM, property inventory management, and AI-powered sales integrity platform designed for real estate builders in India.

## Repository Structure

- `docs/` — Project architecture, requirements, RBAC, auth, database design, calling, AI engine, security, roadmap, and telephony feasibility documentation.
- `mobile_app/` — Unified Flutter mobile application (Admin Mobile Interface & Salesperson Mobile Interface routed by server-verified role).
- `backend/` — Python FastAPI modular backend core (`api`, `core`, `modules`, `tests`).
- `admin_web/` — Builder Administrator web dashboard (React, TypeScript, Vite, Tailwind CSS).
- `database/` — Reserved for database schema migrations and seed/bootstrap scripts (Phase 3+).
- `ai_engine/` — Reserved for multilingual ASR, speaker separation, and price-integrity analysis workers (Phase 6+).
- `tests/` — Reserved for cross-service integration and end-to-end tests.
- `deployment/` — Reserved for containerization, reverse proxy, and deployment manifests (Phase 7+).

## Current Phase Status

**Phase 6.5 — Unified AI Intelligence Center, Automated Pipeline & Admin Mobile Integration**
- Local AI pipeline: Faster-Whisper (`int8` CPU) transcription, Pyannote Community-1 speaker diarization, Ollama Qwen3 contextual analysis, and PostgreSQL-grounded property price verification.
- Unified 8-stage pipeline orchestration, consolidated evidence reports (`TXT`/`JSON`/`CSV`/`HTML`/`PDF`), deduplicated admin notifications, and Admin Web + Admin Mobile AI Intelligence Center.
- Telephony remains strictly in `MOCK` mode. See [`docs/12_authorized_recording_ingestion_contract.md`](docs/12_authorized_recording_ingestion_contract.md) for the provider-independent recording ingestion contract and Windows startup guide.

## Local Development Startup

### Recommended Unified Startup (Windows PowerShell)

Starts/verifies FastAPI (`:8000`), the 3 sequential local AI workers (`transcription`, `diarization`, `analysis`), and Admin Web (`:5173`) without duplicating already-running processes:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_dev.ps1
```

### Backend (FastAPI on port 8000)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### Admin Web Portal (Vite/React on port 5173)

```powershell
cd admin_web
npm run dev -- --host 0.0.0.0 --port 5173
```

### Mobile App (Flutter)

```powershell
cd mobile_app
C:\src\flutter\bin\flutter.bat run -d emulator-5554
```
