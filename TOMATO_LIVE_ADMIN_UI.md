# TOMATO LIVE — Admin UI Redesign

> **Status:** `IMPLEMENTED BUT NOT VERIFIED` (All SQL metrics & endpoints preserved; visual overhaul completed)

| Feature | Component / File | Backend API | Status |
|---|---|---|---|
| Telemetry & Surge Hero | `AdminDashboardPage.tsx` | `GET /api/admin/metrics` | IMPLEMENTED BUT NOT VERIFIED |
| Dispatch, Outbox & Celery Queue Strip | `AdminDashboardPage.tsx` | `GET /api/admin/dispatch-overview` | IMPLEMENTED BUT NOT VERIFIED |
| Live Online Fleet Map | `LiveTrackingMap.tsx` | `GET /api/admin/riders` | IMPLEMENTED BUT NOT VERIFIED |
| Revenue, Status & Delay Charts | `AdminDashboardPage.tsx` | `GET /api/admin/metrics?days=...` | IMPLEMENTED BUT NOT VERIFIED |
| Users / Restaurants / Orders / Payments / Audit Tabs | `AdminDashboardPage.tsx` | `/api/admin/*` | IMPLEMENTED BUT NOT VERIFIED |
| Active Demo Simulations Manager | `AdminDashboardPage.tsx` | `GET /api/demo/simulations`, `POST .../stop` | IMPLEMENTED BUT NOT VERIFIED |
| AI Ops Copilot | `RoleAssistantPanel.tsx` | `POST /api/support/ask` (ADMIN tools) | IMPLEMENTED BUT NOT VERIFIED |

## Visual Updates
- Replaced pale peach telemetry header with deep Forest Green command banner + Sunshine Yellow system-health accents.
- Updated chart palette (`#075B43`, `#F4512A`, `#FFD84D`, `#0E8A63`, `#2B6CB0`, `#66706A`) and fixed light-surface grid/tooltip contrast.
