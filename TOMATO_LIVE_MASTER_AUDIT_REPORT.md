# TOMATO LIVE — Master Technical Audit Report

**Audit Date:** 2026-12-27  
**Audit Type:** Complete Evidence-Based End-to-End Source Code & Runtime-Evidence Audit (**AUDIT-ONLY — Zero source code modified**)  
**Project Root:** `d:\tomato_user`  
**Note on Original Challenge Brief:** No standalone original challenge specification file exists inside the repository root; challenge requirements cross-referenced below are sourced from existing repository contract docs, tests (`backend/tests/test_challenge_compliance.py`), and `backend/app/api/eval.py`.

---

## 1. Project Overview

**TOMATO LIVE** is a multi-role real-time food delivery, rider dispatch, live GPS tracking, signed payment webhook, and Gemini-powered AI support & food recommendation platform designed as a **modular FastAPI monolith with Celery background workers**.

### Technology Stack (Verified from `backend/requirements.txt` & `frontend/package.json`)
- **Frontend:** React 18 + TypeScript + Vite 6.4.6 + Tailwind CSS + Framer Motion + GSAP/ScrollTrigger + Three.js/R3F (installed; hero uses GPU-safe stylized SVG/Framer Motion) + TanStack Query + Zustand + React Router + React Hook Form + Zod + Recharts + Leaflet/OpenStreetMap + Axios + Lucide React.
- **Backend:** Python 3.11.8 (venv) / 3.12+ target, FastAPI, Pydantic v2, SQLAlchemy 2.0 async, `asyncpg`, Alembic (`migrations/versions/0001–0003`), Redis 7 (`redis` async), Celery 5.x + Beat, PyJWT, Argon2id (`argon2-cffi`), `google-genai`, `groq`, HTTPX, Pytest/pytest-asyncio/aiosqlite.
- **Database:** Native local **PostgreSQL 18.3** (`localhost:5432/tomato_live`) — NO PostgreSQL Docker container.
- **Cache / Broker / GEO / PubSub:** **Redis 7** via Docker (`docker compose up -d redis`, DBs `/0` app+GEO+PubSub, `/1` Celery broker, `/2` Celery results).
- **DevOps:** Docker Compose (`redis` default + `full` profile for backend/worker/beat), Nginx config (`deploy/nginx.conf`), GitHub Actions (`.github/workflows/ci.yml`), load simulator (`simulator/run_simulation.py`).

### High-Level Architecture & Communication
```text
Browser (React/Vite :5173)
  ├─ REST JSON (Axios + in-memory JWT + HttpOnly refresh cookie) ──► FastAPI (:8000)
  ├─ WebSocket (/ws/orders/{id}/track?token=<jwt>) ◄──────────────── ConnectionManager (Redis Pub/Sub)
  ├─ SSE fallback (/api/orders/{id}/track) ◄──────────────────────── Redis Pub/Sub
  └─ Polling (Restaurant 6s, Rider 3–8s, Admin 5–12s, Notifs 15s) ──► FastAPI (:8000)
                                                                       │
       ┌───────────────────────────────────────────────────────────────┤
       ▼                                                               ▼
PostgreSQL 18.3 (22 tables, ACID source of truth)          Redis 7 (GEO, locks, rate limits, Pub/Sub, Celery)
                                                                       ▲
                                                                       │
                                                            Celery Worker + Beat (5s/15s/daily tasks)
```

---

## 2. Current Completion Summary (Honest Status)

| Module / Role | Overall Status | Key Verified Strength | Key Gap / Bug |
|---|---|---|---|
| **Authentication & RBAC** | VERIFIED (test run 2026-12-27: `test_auth.py` 4/4 PASSED) | Argon2id hashing, JWT rotation via HttpOnly cookie, in-memory access token, `ADMIN` signup blocked | WebSocket client sends `?token=<jwt>` instead of single-use `?ticket=` (`api.ts:21-27`) |
| **Customer Portal** | PARTIALLY WORKING | Full browse/search/detail/cart/checkout/demo-pay/track/review/AI flow wired to real APIs | Cart is Zustand-only (lost on refresh); no PG `carts` table; no refund workflow |
| **Restaurant Portal** | PARTIALLY WORKING | Live PG orders, accept/reject/mark `READY`, menu CRUD + categories, SQL 30d analytics, `AI Kitchen` tab | Uses **6s HTTP polling** (no WS push); no operating hours schedule; `menu_items` edit UI doesn't expose new semantic tags |
| **Rider Portal** | PARTIALLY WORKING | Online toggle, 30s offers, direct claim, active orders, 100m UI geofence lock, history, `AI Rider` | Uses **3–8s HTTP polling**; **`tool_get_navigation_details` crashes (`TypeError`)**; 100m geofence NOT enforced server-side in FSM |
| **Admin Dashboard** | PARTIALLY WORKING | SQL-aggregated KPIs, dispatch/outbox/Celery queue depth, live fleet map, user/rest toggles, audit logs, `AI Copilot` | No refund UI/API; no restaurant/rider approval queue workflow separation; no live WS subscription in UI |
| **Payments & Webhooks** | VERIFIED (test suite PASSED except 2 `dispatch_service` tests) | Raw-body HMAC-SHA256, replay-proof `webhook_events`, Decimal match, shared `apply_payment_succeeded` handler | No real gateway SDK; no refund endpoint (`PaymentStatus.REFUNDED` unused) |
| **Dispatch & Concurrency** | **BUG FOUND & FIXED (awaiting re-run)** | Redis GEO + PG `SELECT ... FOR UPDATE`, partial unique index `uq_dispatch_active_order`, 30s TTL | **P1 `NameError: other_pending_offers`** discovered in `dispatch_service.py:586` (patched earlier; requires `pytest` re-run!) |
| **Live Tracking & ETA** | PARTIALLY WORKING | Real WS + SSE snapshot parity, sequence dedup, OSRM route, rotating marker, monotonic GPS + jump guard | ETA is `Haversine × 1.32` (not live traffic/OSRM duration); Vite logged `ws proxy ECONNABORTED` on disconnect/reload |
| **AI Support & Food Buddy** | IMPLEMENTED (partial tests verified) | Gemini 3.8 Flash default + bounded retry + Hinglish/typo parser + hybrid menu search + recommendation cards + 4 role UIs | **Bug in `role_tools.py:433`** (`estimate_travel_minutes(dist_km)` TypeError); live Gemini API key test not executed here |
| **Database (PG 18.3)** | VERIFIED (migrations `0001–0003` applied) | 22 tables, check constraints, composite indexes, partial unique index, transactional `outbox_events` | No `carts`/`cart_items`/`refunds` tables; `menu_items` semantic cols nullable (unpopulated for legacy rows) |

---

## 3. Customer Dashboard Audit

Detailed line-by-line matrix in [TOMATO_LIVE_FEATURE_INVENTORY.md](TOMATO_LIVE_FEATURE_INVENTORY.md).  
Highlights:
- **Working & wired to PostgreSQL:** Registration/Login/Logout, Dashboard KPIs (`Active`, `Total`, `Delivered`, `Cancelled`), Dish/Restaurant/Budget/Veg/Sort search (`GET /api/restaurants`), Menu Category tabs & dish search (`RestaurantDetailPage.tsx`), Idempotent order creation (`POST /api/orders` with `Idempotency-Key`), Demo UPI/Card/COD modal (`DemoPaymentModal.tsx`), Live WS tracking (`/ws/orders/{id}/track`), Post-delivery review (`POST /api/orders/{id}/review`), Profile editing, AI Support + Smart Food Recommendation cards with Add-to-Cart.
- **Incomplete / Client-Only:** Cart (`useCartStore.ts` — Zustand in-memory, cleared on full browser reload; NOT persisted in PostgreSQL). Saved multi-address book missing (single `default_address` on `customers`). Refunds missing. Coupons missing (explicitly noted by AI).

## 4. Restaurant Dashboard Audit

Full step-by-step trace in [TOMATO_LIVE_RESTAURANT_RIDER_AUDIT.md](TOMATO_LIVE_RESTAURANT_RIDER_AUDIT.md).  
- **Real PG data (zero fake/static orders):** `GET /api/orders?limit=100` filtered strictly by `Order.restaurant_id == current_user.restaurant_profile.id`.
- **Notifications:** Backend creates `Notification` DB rows (`NEW PAID ORDER`) on payment success, but frontend polls `GET /api/orders` every **6 seconds** and `GET /api/notifications` every **15 seconds** (no WebSocket listener opened on `RestaurantDashboardPage.tsx`).
- **Payment gate enforced server-side:** `order_state_machine.py:134` rejects `ACCEPTED` with HTTP `409 PAYMENT_REQUIRED` if `payment_status != SUCCEEDED`.
- **Gaps:** No operating-hours schedule (`is_open` boolean only); no sound/push alert for incoming orders; no UI form fields for new `menu_items` semantic metadata (`flavor_tags`, `spice_level`, `ingredients`, `preparation_style`); no dedicated handover PIN/OTP verification.

## 5. Rider Dashboard Audit

Full step-by-step trace in [TOMATO_LIVE_RESTAURANT_RIDER_AUDIT.md](TOMATO_LIVE_RESTAURANT_RIDER_AUDIT.md).  
- **Real PG + Redis GEO:** `POST /api/riders/{id}/status`, `POST /api/riders/{id}/location`, `GET /api/riders/{id}/offers`, `POST /api/riders/{id}/offers/{offerId}/accept`, `GET /api/riders/{id}/available-orders`, `POST /api/riders/{id}/orders/{orderId}/accept`, `GET /api/riders/{id}/assignments`, `GET /api/riders/{id}/history`.
- **GPS Reality Check:** Uses real browser `navigator.geolocation` (5s interval) when online; **switches cleanly to backend Demo GPS Simulator** (`schedule_pickup_to_delivery_drive`) when `DEMO_RIDER_SIMULATION=true` and an order is `PICKED_UP`, displaying `Demo GPS Simulation Active`.
- **Critical Gaps Found:**
  1. **`backend/app/ai/role_tools.py:433`** calls `estimate_travel_minutes(dist_km)` (1 arg) instead of `estimate_travel_minutes(lat1, lng1, lat2, lng2)` (4 args) → **guaranteed `TypeError` when Rider AI fetches navigation details**.
  2. **100m Delivery Geofence** is enforced in **UI + `GET /assignments` (`within_delivery_radius`)**, **NOT** in `order_state_machine.py:transition_order_status()` → direct API calls bypass radius check!
  3. Rider dashboard polls HTTP every 3–8s instead of opening `/ws/notifications`.
  4. No delivery proof (photo/OTP) implemented.

## 6. Admin Dashboard Audit

- **Real SQL-aggregated telemetry:** `GET /api/admin/metrics?days=7|30|90` uses SQL `COUNT`/`SUM`/`GROUP BY` (never loads full `orders` table into Python memory).
- **Live Dispatch & Outbox Monitor:** `GET /api/admin/dispatch-overview` reports `awaiting_dispatch_orders`, `active_pending_offers`, `expired_offers_total`, `outbox_pending`, `outbox_failed`, and Redis `celery` list length.
- **Management Actions Persisted + Audited:** `PATCH /api/admin/users/{id}` (active/suspend), `PATCH /api/admin/restaurants/{id}` (approve/revoke/open), `POST /api/demo/simulations/{order_id}/stop` — all write `audit_logs` rows.
- **Gaps:** No refund console; no live WebSocket connection to `/ws/admin/live` (uses 5–12s polling); no CSV export.

## 7–11. Lifecycle, Payments, Realtime, Dispatch, Tracking & ETA

- Detailed lifecycle table: [TOMATO_LIVE_ORDER_LIFECYCLE_AUDIT.md](TOMATO_LIVE_ORDER_LIFECYCLE_AUDIT.md)
- Detailed restaurant/rider/realtime trace: [TOMATO_LIVE_RESTAURANT_RIDER_AUDIT.md](TOMATO_LIVE_RESTAURANT_RIDER_AUDIT.md)
- **Screenshot/Live Tracking Check (`PICKED_UP`, `2.03 km`, `~4 min`, `last GPS`):**
  - Source of `status`, `rider.lat/lng`, `last_seen_at`: real `Order` + `Rider` PG rows pushed through Redis Pub/Sub `tracking_service.py`.
  - Source of `distance_km` & `eta_minutes`: `eta_service.py:calculate_order_eta` computes `haversine_km * 1.32` divided by rider speed (clamped `[8, 45]` km/h, default `25 km/h`). Note: `2.03 km / 28–30 km/h * 60 ≈ 4 min` is **mathematically consistent** with the formula, but it is a **coordinate-based approximation, NOT live traffic or OSRM route-duration ETA**.
  - **Demo GPS Disclosure:** When `DEMO_RIDER_SIMULATION=true`, coordinates are emitted by `demo_simulator_service.py` along an OSRM route polyline and flagged `is_demo_simulation: true` in tracking snapshots.
  - **Vite WS Log Explanation:** The two `ws proxy socket error: Error: write ECONNABORTED` entries at `09:22:08` and `09:25:47` occur when Vite's dev WS proxy writes to a socket closed by the browser tab or backend Uvicorn `--reload` restart. `useOrderWebSocket.ts` retries every 3s without exponential backoff/jitter.

## 12. AI Integration Summary

- **Default Provider:** `gemini` (`gemini-3.8-flash`) configured strictly backend-only (`backend/app/core/config.py`). Legacy `LLM_PROVIDER` honored if set.
- **Health Endpoint:** `GET /api/support/health` returns `{ai_enabled, provider, model, key_configured, fallback_enabled, status, last_error_code}` — zero key exposure.
- **4 Assistants:** Customer (18 tools + Smart Food Buddy + memory + recommendation cards + cart action), Restaurant (12 tools + confirmed `mark_order_ready`), Rider (7 tools + confirmed `confirm_order_pickup` — **see `role_tools.py:433` bug!**), Admin (11 SQL-aggregated tools).
- **Live Gemini Status:** Mocked Gemini unit tests (`test_ai_support.py`, `test_food_recommendations.py`) implemented and passed locally on 2026-12-27; **live Gemini API round-trip with a real key is NOT yet verified in recorded outputs**.

## 13–14. Database & API Inventory
Complete inventories documented in [TOMATO_LIVE_API_DATABASE_INVENTORY.md](TOMATO_LIVE_API_DATABASE_INVENTORY.md).

## 15–16. Security, Testing & Performance
Complete findings documented in [TOMATO_LIVE_SECURITY_PERFORMANCE_AUDIT.md](TOMATO_LIVE_SECURITY_PERFORMANCE_AUDIT.md).  
- **Latest User-Executed Run (2026-12-27 08:55 IST):**
  - Alembic migration `0003_food_recommendation_fields`: **APPLIED CLEANLY**.
  - Frontend `npm run typecheck` (`tsc --noEmit`): **0 errors**.
  - Frontend `npm run build` (`vite build`): **BUILT in 16.49s** (`ErrorBoundary.tsx` import bug appeared later at `09:04:18` and was resolved at `09:04:51`).
  - Backend `pytest`: **28 / 33 PASSED, 5 FAILED** — all 5 root causes were subsequently patched (`dispatch_service.py`, `food_intent.py`, `providers.py`, `test_ai_support.py`), **awaiting final re-run to confirm 33 / 33 PASSED**.
- **Load Simulator (previously executed runs in `simulator/reports/`):**
  - `smoke` (10/10/10): `10/10` orders, `70/70` OK, `14.02 rps`, p50 `280.5ms`, p95 `549.47ms`, `0` double / `0` capacity violations.
  - `small` (100/100/100): `100/100` orders, `700/700` OK, `30.16 rps` (Run 1) / `22.72 rps` (Run 2), `0` double / `0` capacity violations.
  - `gps_stress` (1,000 riders, 15s): `1,324/1,324` OK, `36.27 rps`, p50 `2324.12ms`, p95 `2940.73ms`.

## 17–20. Bugs, Gaps, Compliance & Roadmap
See:
- [TOMATO_LIVE_FINAL_GAP_ANALYSIS.md](TOMATO_LIVE_FINAL_GAP_ANALYSIS.md)
- [TOMATO_LIVE_NEXT_DEVELOPMENT_ROADMAP.md](TOMATO_LIVE_NEXT_DEVELOPMENT_ROADMAP.md)
