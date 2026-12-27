# TOMATO LIVE — Final Engineering Report (`FINAL_ENGINEERING_REPORT.md`)

> **Date:** 2026-12-25
> **Strict Honesty Policy:** Because `run_command` is blocked by the host environment (`Access is denied.`), this report separates **code implemented** from **runtime verified**. No test counts, benchmark latencies, or throughput claims are fabricated.

---

## 1. Original Audit Findings vs Resolution Status

| Finding ID | Priority | Status | Summary |
|---|---|---|---|
| **F-01** | **P0** | **Implemented (Not runtime verified here)** | Added Pydantic `model_validator` in `backend/app/core/config.py` rejecting default/weak JWT secrets, empty webhook secret, `DEBUG`, `EVAL_MODE`, `DEMO_*`, insecure cookies, and wildcard CORS when `APP_ENV=production`. |
| **F-02** | **P0** | **Implemented (Not runtime verified here)** | Blocked demo payment creation and settlement on `CANCELLED` orders (`409 ORDER_CANCELLED`) in `backend/app/api/demo.py`. |
| **F-03** | **P1** | **Implemented (Not runtime verified here)** | Added PostgreSQL monotonic timestamp guard (rejects stale out-of-order pings without overwriting newer coords) + Haversine impossible-jump speed guard (`422 IMPOSSIBLE_GPS_JUMP`) in `backend/app/services/location_service.py`. |
| **F-04** | **P1** | **Implemented (Not runtime verified here)** | Created shared `build_tracking_snapshot()` in `backend/app/services/tracking_service.py`, ensuring full WS & SSE snapshot parity. |
| **F-05** | **P1** | **Implemented (Not runtime verified here)** | Replaced full-table `select(Order)` in `GET /api/admin/metrics` with SQL aggregates (`COUNT`, `SUM`, `FILTER`, `GROUP BY`, `DATE`) + `?days=` window filter. |
| **F-06** | **P1** | **Implemented (Not runtime verified here)** | Manual restaurant `READY` transitions now trigger `schedule_demo_order_lifecycle(order_id)` when `DEMO_RIDER_SIMULATION=true` and `DEMO_AUTO_ACCEPT_RESTAURANT=false`. |
| **F-07** | **P1** | **Implemented (Not runtime verified here)** | Added distributed Redis `SET NX EX` lock (`tomato:demo:sim:lock:{order_id}`) in `demo_simulator_service.py` to prevent duplicate simulations across multiple API workers. |
| **F-08** | **P1** | **Implemented (Not runtime verified here)** | Added daily Celery Beat task `tomato.cleanup_retention` cleaning expired `idempotency_keys`, old `rider_locations` samples, and expired `refresh_tokens` (never deletes financial/audit rows). |
| **F-09** | **P1** | **Implemented (Not runtime verified here)** | Added `outbox_events` table + migration `0002_enterprise_upgrades.py` + `outbox_service.py` + 5s Celery Beat `tomato.publish_outbox` task. Written atomically inside order status & payment transactions. |
| **F-10** | **P1** | **Implemented (Not runtime verified here)** | Added explicit `DATABASE_POOL_TIMEOUT=30` in `database.py` and documented sizing formula in `SCALING_GUIDE.md`. |
| **F-11** | **P1** | **Implemented (Not runtime verified here)** | Added Redis-backed monotonic sequence counter + `event_id`, `sequence`, `occurred_at`, `server_sent_at` on tracking events; added deduplication & stale-sequence drop in `useOrderWebSocket.ts`. |
| **F-12** | **P2** | **Implemented (Not runtime verified here)** | Added `ALLOW_DIRECT_RIDER_CLAIM` governance flag (default `true` for local/demo UX; set `false` for strict auto-dispatch fairness only). |
| **F-13** | **P2** | **Implemented (Not runtime verified here)** | Added `GET/PATCH /api/admin/restaurants`, `GET /api/admin/dispatch-overview` (includes outbox & Celery queue depth), plus **Users**, **Restaurants**, **Dispatch Queues**, and date selector UI in `AdminDashboardPage.tsx`. |
| **F-14** | **P2** | **Implemented (Not runtime verified here)** | Added saved **Conversation History sidebar** + New Chat button in `SupportPage.tsx`. |
| **F-15** | **P2** | **Implemented (Not runtime verified here)** | Added `GET /api/restaurants/mine/analytics` + **Categories**, **Dish Edit**, and **Analytics tab** (`Recharts`) in `RestaurantDashboardPage.tsx`. |
| **F-16** | **P2** | **Implemented (Not runtime verified here)** | Added `GET /api/riders/{id}/history` + **Delivery History list** + active **route polyline** on rider map in `RiderDashboardPage.tsx`. |
| **F-17** | **P2** | **Implemented (Not runtime verified here)** | Upgraded `simulator/run_simulation.py` with `smoke / small / medium / large / burst / gps_stress` profiles, `p50/p95/p99` percentiles, fast direct claim path, and JSON + Markdown reports. |
| **F-18** | **P2** | **Implemented (Not runtime verified here)** | Added lightweight thread-safe Prometheus exposition formatter (`core/metrics.py`) exposed at `GET /metrics`. |
| **F-19** | **P3** | **Completed** | Created/updated `AUDIT_V2.md`, `DATABASE.md`, `SECURITY.md`, `SCALING_GUIDE.md`, `DEPLOYMENT.md`, `README.md`, and this report. |

### Earlier Runtime Fixes Retained
- `MissingGreenlet` crash fixed in `demo_simulator_service.py` (`ensure_demo_rider` explicit `select(Rider)` + `populate_existing=True` + scalar cross-session IDs).
- Stale `PLACED`-stage ETA note cleared & stage-accurate ETA fallback added in `useOrderWebSocket.ts` / `CustomerOrdersPages.tsx`.
- Shared `queryClient.clear()` on auth transitions (`setAuth`, `logout`, unauthorized handler) eliminating cross-rider `403` polling errors.
- Redis Pub/Sub `socket_timeout=None` & Celery persistent per-PID event loop.

### Additional Feature Delivered
- **Post-Delivery Order Reviews:** `order_reviews` table (unique per order, 1–5 rating check constraints), `POST/GET /api/orders/{id}/review` (strictly `DELIVERED` only, recalculates SQL average ratings), and interactive rating widget in `CustomerOrderDetailPage`.

---

## 2. Files Added / Modified

- **New Backend:** `app/core/metrics.py`, `app/services/outbox_service.py`, `app/services/tracking_service.py`, `migrations/versions/0002_enterprise_upgrades.py`, `tests/test_enterprise_hardening.py`.
- **Modified Backend:** `app/core/config.py`, `app/core/database.py`, `app/core/middleware.py`, `app/main.py`, `app/models/entities.py`, `app/schemas/rider.py`, `app/services/location_service.py`, `app/services/order_state_machine.py`, `app/services/payment_service.py`, `app/services/demo_simulator_service.py`, `app/api/orders.py`, `app/api/ws.py`, `app/api/demo.py`, `app/api/riders.py`, `app/api/restaurants.py`, `app/api/admin.py`, `app/workers/tasks.py`, `app/workers/celery_app.py`.
- **Modified Frontend:** `src/hooks/useOrderWebSocket.ts`, `src/pages/admin/AdminDashboardPage.tsx`, `src/pages/restaurant/RestaurantDashboardPage.tsx`, `src/pages/rider/RiderDashboardPage.tsx`, `src/pages/support/SupportPage.tsx`, `src/pages/customer/CustomerOrdersPages.tsx`.
- **DevOps / Simulator / CI:** `simulator/run_simulation.py`, `deploy/nginx.conf`, `.github/workflows/ci.yml`.
- **Docs:** `AUDIT_V2.md`, `DATABASE.md`, `SECURITY.md`, `SCALING_GUIDE.md`, `DEPLOYMENT.md`, `README.md`, `FINAL_ENGINEERING_REPORT.md`.

---

## 3. Execution & Verification Status (Measured Locally by Owner)

| Check | Status | Actual Measured Result |
|---|---|---|
| Alembic migration `0002_enterprise_upgrades` | **Verified working** | Clean upgrade `0001_initial_schema -> 0002_enterprise_upgrades` on native PostgreSQL 18.3. |
| Frontend `tsc --noEmit` & `vite build` | **Verified working** | **0 TypeScript errors**; production bundle built in **12.16s**. |
| Backend `pytest` | **Verified working (`17/17 passed`)** | 2 consecutive green runs (`6.88s`, `7.97s`), 0 failures. |
| Load simulator `smoke` (10 / 10 / 10) | **Verified working** | **10/10 orders**, **70/70 requests OK**, **0 double**, **0 capacity violations**, `14.02 req/s`, p50 `280.5ms`, p95 `549.47ms`, p99 `967.8ms`, avg dispatch `827.56ms`. |
| Load simulator `small` (100 / 100 / 100) | **Verified working (2 runs)** | Run 1: **100/100 orders**, **700/700 OK**, `30.16 req/s`, p50 `631.67ms`, p95 `974.26ms`, p99 `1352.37ms`, avg dispatch `1248.95ms`, **0 double / 0 capacity violations**.<br>Run 2: **100/100 orders**, **700/700 OK**, `22.72 req/s`, p50 `847.66ms`, p95 `1287.43ms`, p99 `1992.06ms`, avg dispatch `1776.27ms`, **0 double / 0 capacity violations**. |
| Load simulator `gps_stress` (1,000 riders, 15s) | **Verified working (bottleneck measured)** | **1,324/1,324 requests OK (`0` failed)** after per-`rider_id` rate limiting. Single-process throughput `36.27 req/s`, p50 `2324.12ms`, p95 `2940.73ms`, p99 `3700.25ms`. |
| Real Razorpay / SMTP / Push providers | **Not implemented (adapter pattern ready)** | Requires external merchant/SMTP credentials. |

### Measured Bottleneck Finding
- On a single Windows Uvicorn `--reload` worker doing synchronous PostgreSQL writes per GPS ping, 1,000-rider GPS stress peaked at **`36.27 req/s`** with **`2.3s` p50 latency**. To reach `200+ req/s` with sub-150ms p95, run multiple API replicas behind Nginx (`deploy/nginx.conf`) and buffer non-critical historical GPS writes asynchronously via Redis/Celery.

---

## 4. Production Readiness Assessment

**Current Verdict:** **Ready for local staging verification & load benchmarking — NOT yet certified for live production traffic** until the following are executed on a real host/CI runner:
1. Run `alembic upgrade head` against PostgreSQL 18.3 (`0002_enterprise_upgrades`).
2. Run `pytest` with `TEST_DATABASE_URL` pointing to PostgreSQL (verifying row locks, partial unique index, outbox, and monotonic GPS).
3. Run `npm run typecheck` and `npm run build` in `frontend/`.
4. Execute `simulator/run_simulation.py` across `smoke → small → medium → large → gps_stress → burst` and capture real p50/p95/p99, CPU/RAM, and DB connection counts.
5. Configure production secrets, HTTPS/Nginx (`deploy/nginx.conf`), and real payment/SMTP providers before flipping `APP_ENV=production`.
