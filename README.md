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

**Phase 2, Step 2 — Project Initialization**
- Architecture docs completed in `docs/`.
- Flutter baseline preserved in `mobile_app/`.
- FastAPI backend initialized in `backend/` with `/api/v1/health`.
- Admin Web Portal initialized in `admin_web/` displaying live backend connectivity status.

## Local Development Startup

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
