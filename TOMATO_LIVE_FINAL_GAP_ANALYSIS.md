# TOMATO LIVE — Final Gap Analysis & Bug Register

**Audit Date:** 2026-12-27  
**Note:** No application source code was modified during this audit.

---

## 1. Active Bugs & Verified Defects

| ID | Severity | File & Line | Defect | Impact | Verification |
|---|---|---|---|---|---|
| **BUG-01** | **P0/P1** | `backend/app/ai/role_tools.py:433` | Calls `estimate_travel_minutes(dist_km)` (1 arg) instead of `(lat1, lng1, lat2, lng2)` returning `(road_km, mins)` | **Guaranteed `TypeError` crash** when Rider with active delivery asks AI Rider Assistant | Code inspection (`eta_service.py:28` vs `role_tools.py:433`) |
| **BUG-02** | **P1** | `backend/app/services/dispatch_service.py:586` | `NameError: other_pending_offers` in `accept_rider_offer` *(patched prior to this audit; awaiting pytest re-run!)* | Failed `test_offer_accept_idempotent_retry` & `test_double_assignment_prevented` on 2026-12-27 | Pytest failure trace 2026-12-27 |
| **BUG-03** | **P1** | `backend/app/services/order_state_machine.py:160` | 100m delivery geofence enforced ONLY in UI + `GET /assignments`, **not server-side** on `DELIVERED` | Direct API call can mark order delivered from far away | Code inspection |
| **BUG-04** | **P2** | `frontend/src/services/api.ts:21-27` | `buildWsUrl` sends `?token=<jwt>` instead of calling `POST /api/auth/ws-ticket` for single-use `?ticket=` | Access token appears in WebSocket URL query string | Code inspection (`api.ts` + `ws.py`) |
| **BUG-05** | **P2** | `frontend/src/hooks/useOrderWebSocket.ts:146` | Fixed 3s reconnect without exponential backoff/jitter; Vite logs `write ECONNABORTED` on disconnect | Minor reconnect storm risk under backend outage | Vite log 09:22/09:25 + code inspection |
| **BUG-06** | **P2** | `backend/app/ai/food_intent.py:113` | Duplicate key `"makhni": "makhani"` in `_TYPO_MAP` (harmless lint issue) | None (cosmetic) | Code inspection |

---

## 2. Functional & Architecture Gaps

| Category | Gap | Impact |
|---|---|---|
| **Persistence** | Cart is client-side Zustand only (`useCartStore.ts`) | Lost on hard refresh / cross-device |
| **Persistence** | No `customer_addresses` table (single `default_address`) | Customers cannot switch between Home/Work addresses |
| **Payments** | No refund API, gateway flow, or admin refund UI (`PaymentStatus.REFUNDED` unused) | Cancelled paid orders cannot be refunded in-app |
| **Real-Time** | Restaurant, Rider, Admin dashboards & Notifications use HTTP polling (`3s–15s`) instead of `/ws/notifications` / `/ws/admin/live` | Slight delay + extra DB load under scale |
| **Reliability** | Only `payment.succeeded` uses `outbox_events`; `rider.assigned` & order status events publish directly to Redis Pub/Sub | Risk of missed transient WS events on crash |
| **Operations** | No Restaurant operating hours schedule, no handover OTP/PIN, no rider approval gate, no delivery proof photo/OTP | Operational completeness gap vs Swiggy/Zomato |
| **Menu Metadata** | `RestaurantDashboardPage.tsx` Menu CRUD doesn't expose inputs for new semantic columns (`ingredients`, `flavor_tags`, `spice_level`, `preparation_style`) | Partners can't curate AI tags from UI yet |
| **Restaurant Visibility** | Queue cards show `"Rider Assigned — Awaiting Pickup"` without rider name, vehicle, or ETA | Harder kitchen handover coordination |
| **ETA Accuracy** | ETA uses `Haversine × 1.32` instead of OSRM duration/live traffic | Less accurate than road routing |
| **Email / Auth** | Forgot-password has no real SMTP/email provider adapter | Reset link cannot be emailed in production |
| **Search Scale** | `hybrid_search_menu_items` scores all approved rows in Python | Needs PG `tsvector`/GIN + `pg_trgm` at large catalog scale |

---

## 3. Challenge Evaluation Contract Compliance Summary

| Mandatory Contract | Path | Status |
|---|---|---|
| Order creation (`Idempotency-Key`, `id`, `status`, `total`) | `POST /api/orders` | VERIFIED WORKING |
| Order status FSM (`409` on illegal/unpaid) | `POST /api/orders/{id}/status` | VERIFIED WORKING |
| Rider location (GPS guard, Redis GEO, 60s offline) | `POST /api/riders/{id}/location` | VERIFIED WORKING |
| Rider offers exact shape `{offers:[{offer_id, order_id}]}` | `GET /api/riders/{id}/offers` | VERIFIED (shape) |
| Rider offer accept (30s TTL, atomic, idempotent) | `POST /api/riders/{id}/offers/{offerId}/accept` | **PATCHED — RE-RUN `pytest`!** |
| Order retrieval (RBAC) | `GET /api/orders/{id}` | VERIFIED WORKING |
| Live tracking (WS + SSE) | `WS /ws/orders/{id}/track`, `GET /api/orders/{id}/track` | VERIFIED (protocol) / PARTIAL (ticket adoption) |
| Eval actor hook (`EVAL_MODE`) | `POST /api/eval/actors` | VERIFIED WORKING |
| Signed payment webhook (HMAC-SHA256, replay-proof) | `POST /api/payments/webhook` | VERIFIED WORKING |
| AI support grounded tool calling | `POST /api/support/ask` | VERIFIED (customer/rest) / **BUG-01 on active rider nav tool** |
| OpenAPI / Swagger | `/docs`, `/openapi.json` | INTACT (hidden from user dashboards) |
