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
  - `GET /api/reports/executive` returns branded PDF (dark cyber theme, ~80KB) with 5 sections
  - Uses `reportlab==5.0.0` + `matplotlib==3.11.1`
  - 15 new pytest cases, all pass.
- ✅ **Cyber Takedown Monitoring** (iter 3) — new `/takedowns` module:
  - Backend endpoints under `/api/takedowns/*`: CRUD with report_number auto-gen (TD-YYYYMMDD-NNN), filters (status/platform/category/overdue/date), `dashboard/stats` (answers all pimpinan questions: total, processed_by_komdigi, taken_down, pending, avg_duration_days, top_platform, success_rate, 14-day trend), `dashboard/alerts` (SLA overdue >7 days + platform surge).
  - Auto-manages `submitted_at`/`completed_at` on status transitions.
  - 6 statuses with color visual per spec: `taken_down`=green, `in_progress`=yellow, `rejected`=red, `submitted`=blue, `needs_retry`=orange, `draft`=slate.
  - Frontend page: 6 KPI cards, alert banner, platform breakdown, full table with all requested columns (No. Laporan/Tanggal/Pelapor/Platform/Kategori/URL/No. Komdigi/Status/Durasi/Aksi), CRUD dialog, filters, overdue toggle, executive read-only.
  - Seeded 64 realistic takedown records (weights [1,3,5,6,2,2]).
  - 24 new pytest cases, all pass. Frontend E2E verified for both admin (CRUD) and executive (read-only).
- ✅ **Takedown CSV Bulk Import** (iter 4) — new endpoints:
  - `GET /api/takedowns/template` returns branded CSV template with 8 columns + 2 sample rows
  - `POST /api/takedowns/import` (multipart, `dry_run` form field) — validates each row, returns `{created, valid_count, skipped, errors[], total_errors}`
  - Row-level validation: required fields, platform/category/status enum, URL format; file-level: encoding (UTF-8 BOM + latin-1), size (5MB), CSV format, headers
  - Auto-generates sequential report numbers, sets submitted_at/completed_at per status
  - Frontend Import dialog: template download, drag-and-drop file picker, dry-run preview, real import with per-row error details ("Baris N · pelapor" + bullet list)
  - RBAC: analyst/admin only; executive gets 403
  - 23 new pytest cases, all pass (107/107 total).
- ✅ **XLSX (Excel) Import Support** (iter 6):
  - New `GET /api/takedowns/template-xlsx` — styled Excel template (bold white header on dark bg, column widths, frozen top row)
  - Updated `POST /api/takedowns/import` accepts both `.csv` and `.xlsx`; response includes `file_type` field
  - `_parse_xlsx` helper via `openpyxl==3.1.5` (read_only mode)
  - Handles int/float/bool cell coercion, empty middle rows, invalid binaries
  - Size limit raised 5MB → 10MB for both formats
  - Frontend: two template buttons (cyan CSV + emerald XLSX), file picker `accept=".csv,.xlsx"`, file preview shows Excel/CSV label
  - 20 new pytest cases, all pass (127/127 total).
- ✅ **Mobile Responsive Layout** (iter 5) — full mobile + tablet + desktop support:
  - Sidebar → collapsible drawer on mobile (`<lg` breakpoint) with hamburger toggle, backdrop overlay, auto-close on route change
  - Navbar: date/time hidden on mobile, breadcrumb shows only current page, avatar shows initials only on small screens
  - Content padding scales: `p-3` mobile → `p-4` sm → `p-6` lg
  - All dialogs: `w-[95vw] sm:w-full` + `max-h-[90vh] overflow-y-auto` to prevent overflow
  - Data tables: `min-w-[800px]/900px]` inside `overflow-x-auto` — horizontal scroll on mobile keeps all columns
  - Grid density: KPI cards `grid-cols-2 sm:grid-cols-3 lg:grid-cols-6`; dashboard stats `grid-cols-2 lg:grid-cols-4`
  - Verified visually at 390×844 (iPhone) and 1920×1080 (desktop)

## Phase 2 — Backlog (Prioritized)
- **P0**
  - ~~Incident Management with timeline + docs + notes.~~ ✅
  - ~~Intelligence Report generator (Executive PDF export).~~ ✅
  - ~~Cyber Takedown Monitoring System.~~ ✅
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
