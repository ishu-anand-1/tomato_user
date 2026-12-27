# TOMATO LIVE — Rider UI Redesign

> **Status:** `IMPLEMENTED BUT NOT VERIFIED` (Backend geofence & dispatch logic preserved; UI restyled to Forest Green mobile-first hub)

| Feature | Component / File | Backend API | Status |
|---|---|---|---|
| Online / Offline & GPS Status Banner | `RiderDashboardPage.tsx` | `POST /api/riders/{id}/status`, `/location` | IMPLEMENTED BUT NOT VERIFIED |
| Live Offer Countdown Cards | `RiderDashboardPage.tsx` | `GET /api/riders/{id}/offers`, `/accept`, `/reject` | IMPLEMENTED BUT NOT VERIFIED |
| Available Ready Orders | `RiderDashboardPage.tsx` | `GET /api/riders/{id}/available-orders`, `POST .../orders/{id}/accept` | IMPLEMENTED BUT NOT VERIFIED |
| 4-Step Delivery Progress & 100m Geofence | `RiderDashboardPage.tsx` | `GET /api/riders/{id}/assignments`, `POST /api/orders/{id}/status` | IMPLEMENTED BUT NOT VERIFIED |
| Live Navigation Map | `LiveTrackingMap.tsx` | `GET /api/orders/{id}/route` | IMPLEMENTED BUT NOT VERIFIED |
| Delivery History & Earnings | `RiderDashboardPage.tsx` | `GET /api/riders/{id}/history` | IMPLEMENTED BUT NOT VERIFIED |
| AI Rider Assistant | `RoleAssistantPanel.tsx` | `POST /api/support/ask` (role-scoped) | IMPLEMENTED BUT NOT VERIFIED |
| Mobile Bottom Nav | `DashboardLayout.tsx` | React Router links | IMPLEMENTED BUT NOT VERIFIED |

## Visual Updates
- Bold Forest Green rider status header with Sunshine Yellow `Go Online` button & Tomato Orange `Go Offline` action.
- High-contrast Forest Green `Accept Order` and `Confirm Delivery Complete` buttons.
- Fixed map styling to match brand markers and route line.
