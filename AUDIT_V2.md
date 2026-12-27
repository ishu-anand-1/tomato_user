# TOMATO LIVE — Enterprise Audit Report v2 (`AUDIT_V2.md`)

> **Audit Date:** 2026-12-25
> **Auditor Scope:** Full source-code inspection of `d:\tomato_user` (Backend, Database/Migrations, Redis, Celery, WebSockets/SSE, Payments, Demo Simulator, Dispatch Engine, AI Support, Frontend, Load Simulator, Docker, CI).
> **Runtime Disclosure:** Shell execution (`run_command`) is blocked by environment permissions (`Access is denied.`). Findings are verified against current source code plus live terminal logs shared earlier by the repository owner. No runtime tests or benchmarks are claimed as executed unless actually run.

---

## 1. Existing Architecture

- **Backend:** Modular monolith (`FastAPI` + `SQLAlchemy 2.0 async` + `asyncpg` + `Pydantic v2` + `Alembic`).
- **Database:** Local native `PostgreSQL 18.3` (`localhost:5432/tomato_live`) — 20 core normalized tables + `password_reset_tokens`. No duplicate PostgreSQL Docker container.
- **Cache / GEO / PubSub / Rate Limit:** `Redis 7` via Docker (`localhost:6379`, DB 0 app / DB 1 Celery broker / DB 2 Celery results).
- **Async Workers:** `Celery` worker + `Celery Beat` (`cleanup_stale_offers` every 5s, `mark_stale_riders_offline` every 15s) using persistent per-PID asyncio event loop (`--pool=solo` on Windows).
- **Realtime:** Authenticated WebSockets (`/ws/orders/{id}/track`, `/ws/notifications`, `/ws/admin/live`) backed by Redis Pub/Sub (`socket_timeout=None`) + SSE fallback (`GET /api/orders/{id}/track`).
- **Payments:** Raw-body HMAC-SHA256 webhook (`POST /api/payments/webhook`) sharing `apply_payment_succeeded()` / `apply_payment_failed()` with `DEMO_MODE` payments (`/api/demo/payments/*`).
- **Dispatch:** Progressive radius Redis GEO lookup (`3 km → 15 km`), PostgreSQL `SELECT ... FOR UPDATE` row locks, capacity reservation, 30s offer TTL, 2-order batch compatibility, plus direct-claim endpoint (`GET /api/riders/{id}/available-orders`, `POST /api/riders/{id}/orders/{order_id}/accept`).
- **AI Support:** Provider abstraction (`Groq` / `Google Gemini` / clearly labeled local grounded fallback) calling 6 RBAC-checked read-only tools.
- **Frontend:** `React 18` + `TypeScript` + `Vite 6` + `Tailwind CSS` + `TanStack Query` + `Zustand` + `Framer Motion` + `GSAP` + `Leaflet` + `Recharts` (Midnight Dark SaaS design system).

---

## 2. Verification Status of Existing Features

| Feature Area | Evidence Status | Notes |
|---|---|---|
| PostgreSQL 18.3 schema migration (`0001_initial_schema`) | **Verified in prior user logs** | `alembic upgrade head` succeeded against native PG 18.3. |
| Docker Redis 7 + Pub/Sub subscription | **Verified in prior user logs** | `tomato-live-redis` healthy; fixed `socket_timeout=None`. |
| Celery Worker & Beat ticks (5s / 15s) | **Verified in prior user logs** | Fixed closed-loop crash via persistent `_worker_loops[pid]`. |
| Auth (Register, Login, Refresh, Logout, Argon2id, JWT rotation) | **Verified by source inspection** | HttpOnly cookie, reuse detection, no public `ADMIN` signup. |
| Order creation (`Idempotency-Key`, Decimal totals, snapshots) | **Verified in prior user logs & source** | `POST /api/orders -> 201 Created` observed; `409` when restaurant closed. |
| Demo payment flow (`create` / `simulate-success` / `simulate-failure`) | **Verified by source inspection** | Shared payment-success handler, DB-authoritative amounts, IDOR protected. |
| Demo bike simulator (`ensure_demo_rider` `MissingGreenlet` fix) | **Source fixed — awaiting runtime re-test** | Replaced lazy `user.rider_profile` access with explicit `select(Rider)` + `populate_existing=True`. |
| Direct rider order claim (`available-orders` / `accept`) | **Source implemented — awaiting runtime test** | Atomic `SELECT ... FOR UPDATE`, cancels competing offers, stops demo sim. |
| Live tracking WebSocket + ETA fallback | **Source fixed — awaiting runtime re-test** | Stale `PLACED` `eta_note` cleared; stage-accurate ETA fallback added. |
| AI Support tool calling (Groq/Gemini/Fallback) | **Verified by source inspection** | Strictly RBAC-checked; missing saved conversation history sidebar in UI. |
| Load simulator (`simulator/run_simulation.py`) | **Source inspected — needs optimization** | Sequential per-rider offer polling causes `O(orders × riders)` HTTP calls. |
| Pytest suite (`backend/tests/`) | **Source inspected — not executed here** | Defaults to SQLite in-memory; needs PG integration coverage. |

---

## 3. Prioritized Findings Register (Confirmed Against Current Source)

| ID | Sev | File Path | Function / Component | Root Cause | Impact | Recommended Fix | Verification Method |
|---|---|---|---|---|---|---|---|
| **F-01** | **P0** | `backend/app/core/config.py` | `Settings` | Default dev strings for `JWT_SECRET_KEY` / `JWT_REFRESH_SECRET_KEY`, no production startup guard for weak/default secrets, empty `PAYMENT_WEBHOOK_SECRET`, `DEMO_MODE`, `EVAL_MODE`, `DEBUG`, or insecure cookies. | Misconfigured prod deployment could boot with known JWT secrets or demo payment endpoints active. | Add Pydantic `model_validator(mode="after")` rejecting invalid production settings (without logging secret values). | Unit test asserting `Settings(APP_ENV="production", ...)` raises `ValueError`. |
| **F-02** | **P0** | `backend/app/api/orders.py` / `backend/app/services/order_service.py` | `create_order_idempotent` | Concurrent checkout vs restaurant closing/item sold-out could race without locking `Restaurant` / `MenuItem`; also `POST /api/demo/payments/{id}/simulate-success` accepts duplicate pending row without checking `order.status == CANCELLED`. | Could allow paying a cancelled order or ordering a just-paused dish. | Block payment simulation on `CANCELLED` orders (`409`); lock checked menu rows (`FOR SHARE` / `FOR UPDATE` on PG) or validate cleanly inside transaction. | Integration test for paying cancelled order → `409`. |
| **F-03** | **P1** | `backend/app/services/location_service.py` | `ingest_rider_location` | Redis GEO rejects stale out-of-order pings, **but PostgreSQL `rider.current_lat/lng/last_seen_at` overwrites unconditionally** without comparing timestamp monotonicity. Also accepts `client_ts` not validated / no impossible-jump guard. | Stale delayed HTTP ping can move rider backwards on DB & tracking UI. | Add optional `recorded_at` / monotonic check comparing incoming timestamp against `rider.last_seen_at` (with server receipt clock ceiling + Haversine speed jump check). | Unit/integration test sending older timestamp → PG coordinates unchanged. |
| **F-04** | **P1** | `backend/app/api/orders.py` | `track_order_sse` | SSE snapshot omits `rider.full_name`, `heading`, `speed`, `vehicle_number`, `last_seen_at`, `is_demo_simulation`, `distance_km`, and `event_type` present in WebSocket snapshot. | Inconsistent tracking UX between WS and SSE fallback. | Extract shared `build_tracking_snapshot(order, is_simulated)` helper used by both `ws.py` and `orders.py`. | Inspect both WS & SSE initial snapshot JSON keys match. |
| **F-05** | **P1** | `backend/app/api/admin.py` | `get_admin_metrics` | Executes `select(Order)` and `select(Rider)` loading **every row in the database** into Python memory to compute KPIs and charts. | OOM & multi-second latency at 50K orders/day scale. | Replace with PostgreSQL SQL aggregates (`COUNT`, `SUM`, `AVG`, `FILTER`, `GROUP BY`, `DATE_TRUNC`) plus optional `days`/`status`/`restaurant_id` filters. | Query plan inspection (`EXPLAIN ANALYZE`) + unit test on metrics response. |
| **F-06** | **P1** | `backend/app/api/demo.py` & `backend/app/api/orders.py` | `simulate_demo_payment_success` / `update_order_status` | If `DEMO_AUTO_ACCEPT_RESTAURANT=false` and `DEMO_RIDER_SIMULATION=true`, calling `schedule_demo_order_lifecycle()` at payment time exits because order is still `PLACED`, and never triggers later when restaurant manually marks `READY`. | Manual-restaurant demo mode never launches bike simulation. | Trigger `schedule_demo_order_lifecycle(order_id)` when transitioning to `READY` if `demo_rider_sim_active` and `not demo_auto_accept_active` (and order has no rider yet). | Unit test / manual test with auto-accept off & rider sim on. |
| **F-07** | **P1** | `backend/app/services/demo_simulator_service.py` | `_active_tasks` / `_simulation_meta` | In-process global dicts track active simulations. Under multi-worker Uvicorn/Gunicorn or process restarts, state is lost or invisible to other replicas. | Admin `/api/demo/simulations` & stop API become replica-local; restart drops active simulations. | Track simulation state/cancel flags in Redis hash (`tomato:demo:sim:{order_id}`) while keeping in-process task handle for local cancellation; add distributed lock (`SET NX EX`) so two workers never duplicate a simulation. Document Celery worker migration path. | Code inspection + multi-call idempotency test. |
| **F-08** | **P1** | `backend/app/workers/tasks.py` & `celery_app.py` | Background cleanup / queue reliability | Missing scheduled retention cleanup tasks for expired `idempotency_keys`, old `rider_locations` samples, and old revoked `refresh_tokens`. | Unbounded growth of auxiliary tables over months of high traffic. | Add daily Celery Beat task `tomato.cleanup_retention` (preserves `payments`, `orders`, `delivery_events`, `audit_logs` forever). | Celery task registration & unit test. |
| **F-09** | **P1** | `backend/app/models/entities.py` + `migrations/` | Transactional outbox & sequence tracking | Order state changes publish directly to Redis Pub/Sub after `db.commit()`; if Redis blips during commit→publish window, real-time WS event is dropped (not durable). | Missed WS updates during transient Redis hiccups. | Add `outbox_events` table (Alembic migration `0002_enterprise_upgrades`) persisted in the **same DB transaction** + Celery publisher/retry task; add monotonic event `sequence` helper on WS events. | Migration inspection + outbox write/publish unit test. |
| **F-10** | **P1** | `backend/app/core/database.py` | `_create_engine` | Missing `pool_timeout=30` explicit configuration and documentation of `max_connections` sizing across API + Celery replicas. | Risk of hanging requests or connection exhaustion at scale. | Set explicit `pool_timeout=30` and document connection budget formula in `SCALING_GUIDE.md`. | Config inspection. |
| **F-11** | **P1** | `backend/app/api/orders.py` / `ws.py` | WS event envelope | WS events lack unified `event_id`, `sequence`, `occurred_at`, `server_sent_at`, so frontend cannot strictly drop out-of-order/duplicate frames. | Rare out-of-order event could momentarily revert UI state. | Add lightweight monotonic sequence generator (Redis `INCR tomato:seq:{order_id}`) + `event_id` + `occurred_at` + `server_sent_at` in `publish_order_event()` and enforce sequence check in `useOrderWebSocket.ts`. | Unit test + frontend hook inspection. |
| **F-12** | **P2** | `backend/app/api/riders.py` / `dispatch_service.py` | `GET /{id}/available-orders` & `POST /{id}/orders/{order_id}/accept` | Direct claim allows any online rider to grab a `READY` order immediately even if dispatch offered it to a closer rider with a live 30s offer. | Could undercut nearest-rider fairness during normal auto-dispatch unless governed. | Audit & log every direct claim (`claim_mode="DIRECT_CLAIM"`), enforce `is_online` + capacity + paid + `READY` + no double assignment, and add a clear config flag `ALLOW_DIRECT_RIDER_CLAIM` (default `true` for local/demo UX, configurable `false` for strict dispatch-only fairness). | Check `dispatch_service.py` & `config.py`. |
| **F-13** | **P2** | `backend/app/api/admin.py` & `frontend/src/pages/admin/AdminDashboardPage.tsx` | Admin Operations Center | Backend exposes `/users` and `PATCH /users/{id}`, but Admin UI lacks **Users**, **Restaurants**, **Dispatch Monitoring**, **Platform Health/Queue Depth**, and **Filters**. | Ops team cannot suspend users, approve/toggle restaurants, or inspect active dispatch offers from UI. | Add `GET /api/admin/restaurants`, `PATCH /api/admin/restaurants/{id}`, `GET /api/admin/dispatch-overview`, `GET /api/admin/queue-health` (Redis/Celery queue depths), plus full Admin UI tabs & filters. | Inspect API schemas & UI tabs. |
| **F-14** | **P2** | `frontend/src/pages/support/SupportPage.tsx` | Saved AI conversations | Backend already implements `GET /api/support/conversations` and `/messages`, but UI never loads past conversations. | Refreshing `/support` loses visible chat history. | Add conversation history sidebar allowing click-to-resume any saved thread + "New Chat" button. | Inspect UI state & API integration. |
| **F-15** | **P2** | `frontend/src/pages/restaurant/RestaurantDashboardPage.tsx` | Menu Edit / Categories / Analytics | Missing menu item **Edit**, **Category creation/assignment**, **restaurant profile edit**, and SQL-backed **revenue chart**. | Kitchen owners cannot edit dish prices or organize categories. | Add category creation, dish edit modal, open/prep-time settings, and `Recharts` order status/revenue breakdown backed by `GET /api/restaurants/mine/analytics`. | Inspect UI & new endpoint. |
| **F-16** | **P2** | `frontend/src/pages/rider/RiderDashboardPage.tsx` | Delivery History / Route Line / Earnings | Rider map omits route polyline; no Delivery History tab (`DELIVERED` orders) or earnings breakdown. | Riders lack route guidance and completed-trip history. | Add `GET /api/riders/{id}/history` + Delivery History tab + fetch `/api/orders/{id}/route` for active delivery polyline. | Inspect UI & new endpoint. |
| **F-17** | **P2** | `simulator/run_simulation.py` | Load simulator polling | Loops `for r in riders:` polling `/offers` sequentially (`O(orders × riders)` HTTP requests). Lacks selectable load profiles (`smoke`, `small`, `medium`, `large`, `gps_stress`, `burst`), p50/p95/p99 latency tracking, and Markdown report generation. | Cannot efficiently benchmark 500–1,000+ riders/orders. | Refactor with configurable `--profile`, direct tracking of pending offers/available-orders, GPS stress mode (`1000 riders @ 5s`), burst mode, p50/p95/p99 percentiles, and both JSON + Markdown report output in `simulator/reports/`. | Static syntax & CLI inspection. |
| **F-18** | **P2** | `backend/app/main.py` | Observability | Missing Prometheus-compatible `/metrics` endpoint for request count, latency histograms, active WS connections, and dispatch/payment counters. | Harder to integrate SRE monitoring & alerting. | Add lightweight in-process Prometheus exposition formatter at `GET /metrics` (no extra heavy dependency required) + expose WS connection counts from `ws_manager`. | Inspect `/metrics` output format. |
| **F-19** | **P3** | `README.md` & Docs | Documentation drift | `README.md` still references removed Three.js/R3F hero and Light/Dark theme. Missing dedicated `DATABASE.md`, `API_DOCUMENTATION.md`, `SECURITY.md`, `SCALING_GUIDE.md`, `LOAD_TESTING.md`, `DEPLOYMENT.md`, `FINAL_ENGINEERING_REPORT.md`. | Misleads reviewers/operators about actual architecture. | Create/update all 8 documentation files accurately matching the codebase. | File presence & cross-reference check. |

---

## 4. Database Bottleneck & Indexing Review

Existing strengths:
- `orders`: composite indexes `ix_orders_status_created`, `ix_orders_restaurant_status`, `ix_orders_customer_created`.
- `dispatch_assignments`: **partial unique index** `uq_dispatch_active_order (order_id) WHERE is_active = true` — guarantees zero double assignments at DB engine level.
- `riders`: composite `ix_riders_online_avail` + `CHECK (active_orders_count + reserved_capacity_count <= capacity)`.
- `rider_offers`: `ix_rider_offers_rider_status`, `ix_rider_offers_status_expires`.
- `payments`: unique `provider_event_id`, `NUMERIC(12,2)`.
- `webhook_events`: unique `event_id`.
- `idempotency_keys`: unique `(scope, key)` + `ix_idempotency_expires`.

New additions recommended (via Alembic migration `0002_enterprise_upgrades.py`):
1. `outbox_events` table with partial index `ix_outbox_pending (status, created_at) WHERE status = 'PENDING'` for fast transactional outbox polling.
2. `order_reviews` table (unique `order_id`, customer rating 1–5 + comment) — enforces "ratings only after `DELIVERED` order".
3. `idx_orders_created_at_paid` index (`created_at, payment_status`) to accelerate SQL `DATE_TRUNC` revenue charts in `/api/admin/metrics`.
4. `idx_refresh_tokens_expires` index (`expires_at`) for fast scheduled retention cleanup.

---

## 5. Security Hardening Summary

- **Already Strong:** Argon2id hashing, in-memory access JWT + rotating HttpOnly refresh cookies with reuse detection, HMAC-SHA256 raw-body verification + 300s replay tolerance + constant-time compare, strict CORS allowlist, security headers, 2 MB body cap, role guards, IDOR checks on orders/payments/offers/AI tools, no public `ADMIN` signup, SQLAlchemy parameterized queries.
- **Fixes Applied Next:**
  - Strict production secret & demo-mode startup rejection in `config.py` (P0).
  - Block demo payment settlement on `CANCELLED` orders (P0).
  - `ALLOW_DIRECT_RIDER_CLAIM` governance flag (P2).
  - Comprehensive security test matrix (`backend/tests/test_enterprise_hardening.py`).

---

## 6. Recommended Execution Order

1. **P0:** Production secret validator (`config.py`), block payment on cancelled orders (`demo.py`), payment ledger/refund safety checks.
2. **P1:** Monotonic GPS validation + jump guard (`location_service.py`), shared WS/SSE tracking snapshot (`tracking_service.py` + `ws.py` + `orders.py`), sequence-numbered WS events + frontend stale-event rejection, SQL-aggregated `get_admin_metrics()`, manual-restaurant `READY` demo sim trigger, Redis-backed simulation lock/state, `outbox_events` + `order_reviews` Alembic migration `0002_enterprise_upgrades.py`, retention cleanup Celery Beat task, explicit DB pool timeout, `/metrics` Prometheus endpoint.
3. **P2:** Admin Users/Restaurants/Dispatch/Queue endpoints & UI tabs + filters, Restaurant Analytics + Menu Edit + Categories UI, Rider History + Route Polyline UI, AI Support saved conversation history sidebar, Customer Post-Delivery Review endpoint & UI, upgraded multi-profile Load Simulator (`simulator/run_simulation.py`).
4. **DevOps & CI:** Nginx WebSocket-ready reverse proxy config (`deploy/nginx.conf`), updated `.github/workflows/ci.yml` with PostgreSQL 16/17 service + lint/migration checks.
5. **Docs & Final Report:** `ARCHITECTURE.md`, `DATABASE.md`, `API_DOCUMENTATION.md`, `SECURITY.md`, `SCALING_GUIDE.md`, `LOAD_TESTING.md`, `DEPLOYMENT.md`, updated `README.md`, and honest `FINAL_ENGINEERING_REPORT.md`.
