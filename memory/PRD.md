# CEID — Cyber Executive Intelligence Dashboard

## Original Problem Statement
Buatkan sebuah aplikasi web bernama CEID (Cyber Executive Intelligence Dashboard) menggunakan framework Laravel terbaru dengan desain profesional, modern, dan berorientasi untuk kebutuhan pimpinan. Tujuan aplikasi: CEID adalah dashboard intelijen siber yang menyajikan ringkasan situasi keamanan siber secara real-time agar pimpinan dapat mengambil keputusan strategis berdasarkan data.

**Stack override (user-confirmed):** React + FastAPI + MongoDB (Emergent platform), Leaflet.js maps, JWT auth.

## Architecture
- **Backend:** FastAPI (`/app/backend/server.py`) with `/api` prefix, bcrypt password hashing, PyJWT tokens (httpOnly cookie + Bearer header).
- **Database:** MongoDB (`ceid_database`) — collections: `users`, `threats`, indexes on email/id/created_at/category.
- **Frontend:** React 19 + react-router 7 + shadcn/ui + recharts + react-leaflet + sonner.
- **Auth:** JWT (12h expiry). Roles: `super_admin`, `analyst`, `executive`.

## User Personas
1. **Super Admin** — full system control (CRUD threats, manage users planned P2).
2. **Analyst Cyber** — creates & manages threat data, updates incident status.
3. **Executive / Pimpinan** — strategic read-only view of dashboards, maps, alerts.

## Core Requirements (Static)
- Dark-mode Cyber Security Command Center aesthetic (slate/navy, cyan/blue accents, JetBrains Mono + IBM Plex Sans).
- Real-time threat overview, categorized by risk level and platform.
- Indonesian regional threat map.
- Automatic early-warning surge detection.
- Role-based access control.

## Phase 1 — Delivered (Feb 22, 2026)
- ✅ JWT auth (login/logout/me) with 3 seeded roles + admin/analyst/executive users.
- ✅ Executive Overview Dashboard: 4 stat cards (today/active/resolved/critical) + trend area chart (14d), severity pie, regions bar, platforms bar, category heatmap tiles.
- ✅ Cyber Threat Monitoring: full CRUD, category/severity/date filters, search, CSV export, RBAC-hidden actions for executive.
- ✅ Digital Threat Map: react-leaflet + CartoDB dark tiles, 120 seeded markers across 15 Indonesian cities, severity filter chips, HUD overlay + legend.
- ✅ Early Warning Alert Banner: auto-detects critical threats + category surges (>30% 24h vs prior 24h), navbar bell notification count.
- ✅ Seed data: 120 realistic Indonesian cyber incidents (Phishing/Malware/Ransomware/Judi Online/Hoaks/etc.).

## Phase 2 — In Progress (Feb 22, 2026)
- ✅ **Incident Timeline** — case detail page at `/threats/:id` and `/incidents/:id` with:
  - Vertical event timeline (auto-logs: `created`, `status_change`, `note`, `document`)
  - Analyst notes composer (RBAC-gated)
  - File uploads (5MB max, stored base64 in MongoDB `documents` collection) with download endpoint
  - Status selector in meta card that auto-fires timeline events
  - Executive role: fully read-only (composer/upload hidden, status shown as badge, downloads still work)
  - Cascade delete on threat removes timeline events + documents
  - Sidebar "Incident Management" enabled (mirrors threat list route)
  - Backend endpoints: `GET/POST /api/threats/{id}/timeline`, `POST /api/threats/{id}/documents`, `GET /api/documents/{id}`, single-threat `GET /api/threats/{id}`
  - 18 new pytest cases, all pass. Frontend E2E verified for analyst + executive roles.

## Phase 2 — Backlog (Prioritized)
- **P0**
  - ~~Incident Management System with timeline + document upload + analyst notes.~~ ✅ Done
  - Intelligence Report generator (Executive PDF export).
- **P1**
  - Statistics deep-dive page (month-over-month, resolution rate, per-analyst).
  - User Management UI (Spatie-equivalent role/permission editor).
  - Audit trail + activity logging.
- **P2**
  - External API endpoints for data ingestion (webhook + API key).
  - Rate limiting + brute-force lockout (5-fail).
  - Split `server.py` into routers (auth/threats/dashboard).
  - Pagination on threat list.
  - Refresh token flow.

## Test Credentials (see `/app/memory/test_credentials.md`)
- Super Admin: `admin@ceid.id` / `Admin@2026`
- Analyst: `analyst@ceid.id` / `Analyst@2026`
- Executive: `executive@ceid.id` / `Executive@2026`

## Testing Status
- Backend: 27/27 pytest passed.
- Frontend: 100% critical flows passed (Playwright).
- Report: `/app/test_reports/iteration_1.json`.
