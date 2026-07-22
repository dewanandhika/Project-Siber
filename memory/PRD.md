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
- ✅ **Incident Timeline** (iter 1) — case detail page at `/threats/:id` and `/incidents/:id` with vertical event timeline, notes composer, document uploads (5MB, base64 in Mongo), status selector auto-firing timeline events, executive read-only, cascade delete.
- ✅ **Executive PDF Report** (iter 2) — `/reports` page + backend endpoints:
  - `GET /api/reports/executive/preview` returns JSON preview (stats, top incidents, alerts, period)
  - `GET /api/reports/executive` returns branded PDF (dark cyber theme, ~80KB) with 5 sections: Situasi, Ancaman Utama, Statistik & Tren (charts via matplotlib), Analisa Tren, Rekomendasi Tindakan
  - Date range selector + presets (7/14/30 hari); default = last 7 days
  - Download filename: `CEID-Executive-Report-YYYYMMDD-YYYYMMDD.pdf`
  - Uses `reportlab==5.0.0` + `matplotlib==3.11.1`
  - 15 new pytest cases, all pass. Frontend E2E verified for executive.

## Phase 2 — Backlog (Prioritized)
- **P0**
  - ~~Incident Management with timeline + docs + notes.~~ ✅
  - ~~Intelligence Report generator (Executive PDF export).~~ ✅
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
