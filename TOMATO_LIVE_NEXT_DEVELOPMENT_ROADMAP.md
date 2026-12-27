# TOMATO LIVE — Prioritized Next Development Roadmap

**Audit Date:** 2026-12-27  
**Rule:** Fix P0/P1 business & runtime defects **before** adding cosmetic polish.

---

## P0 — Immediate Critical Fixes (Do First!)

1. **Fix `TypeError` in Rider AI Navigation Tool (`BUG-01`)**
   - **Problem:** `backend/app/ai/role_tools.py:433` calls `estimate_travel_minutes(dist_km)` instead of `(rider.current_lat, rider.current_lng, target_lat, target_lng)`.
   - **Fix:** Pass all 4 coordinates and unpack `(road_km, eta_min)`. Add a pytest covering a rider WITH an active `READY`/`PICKED_UP` delivery asking `"My active delivery"`.
   - **Complexity:** Low (10 min).

2. **Re-Run Full `pytest` + `npm run build` + `eval_300` Simulator**
   - **Problem:** Confirm `BUG-02` (`dispatch_service.py:586` `NameError` patch) and `food_intent.py`/`providers.py`/`ErrorBoundary.tsx` patches pass **33/33** backend tests and **0** frontend build errors.
   - **Complexity:** Low.

---

## P1 — Core Order, Restaurant, Rider & Payment Integrity

3. **Enforce 100m Delivery Geofence Server-Side (`BUG-03`)**
   - **Affected:** `backend/app/services/order_state_machine.py` (`DELIVERED` transition).
   - **Fix:** Check `haversine_km(rider, order.delivery) * 1000 <= settings.DELIVERY_CONFIRM_RADIUS_METERS` for `UserRole.RIDER` (allow `ADMIN` override + optional `DEMO_BYPASS_GEOFENCE` flag for tests).
   - **Complexity:** Low.

4. **Refunds Lifecycle (API + DB + Admin UI)**
   - **Affected:** `payments` / new `refunds` table, `POST /api/admin/orders/{id}/refund`, `AdminDashboardPage.tsx`, `CustomerOrderDetailPage`.
   - **Fix:** Track refund amount, reason, status, and audit entry when paid orders are cancelled/rejected.
   - **Complexity:** Medium.

5. **Restaurant Rider-Assignment Card & Handover OTP**
   - **Affected:** `RestaurantDashboardPage.tsx`, `orders` (`handover_otp`), `order_state_machine.py`.
   - **Fix:** Display assigned rider name/vehicle/distance on kitchen queue cards; optionally require 4-digit handover PIN on `PICKED_UP` and delivery OTP on `DELIVERED`.
   - **Complexity:** Medium.

6. **Persistent PostgreSQL Cart + Multi-Address Book**
   - **Affected:** New `carts`, `cart_items`, `customer_addresses` tables + sync endpoints + `useCartStore.ts`.
   - **Complexity:** Medium.

---

## P2 — Real-Time Communication, Tracking & Security Hardening

7. **Switch Frontend WebSocket Client to Single-Use `?ticket=` (`BUG-04`)**
   - **Affected:** `frontend/src/services/api.ts`, `frontend/src/hooks/useOrderWebSocket.ts`, `backend/app/api/ws.py`.
   - **Fix:** Fetch `POST /api/auth/ws-ticket` before opening socket; add exponential backoff with jitter (`BUG-05`); enable `?ticket=` on `/ws/notifications` and `/ws/admin/live`.
   - **Complexity:** Low–Medium.

8. **Replace Dashboard Polling with WebSocket Push**
   - **Affected:** `RestaurantDashboardPage.tsx`, `RiderDashboardPage.tsx`, `AdminDashboardPage.tsx`, `DashboardLayout.tsx`.
   - **Fix:** Subscribe to `/ws/notifications` (kitchen/rider alerts + sound) and `/ws/admin/live` (live fleet map), keeping 30s slow polling strictly as fallback.
   - **Complexity:** Medium.

9. **Expand Transactional Outbox to `rider.assigned` & Order Status Transitions**
   - **Affected:** `dispatch_service.py`, `order_state_machine.py`.
   - **Complexity:** Medium.

10. **OSRM Duration-Based ETA + Restaurant Operating Hours**
    - **Affected:** `eta_service.py`, `routing_service.py`, `restaurants` (`opening_time`, `closing_time`).
    - **Complexity:** Medium.

---

## P3 — AI & Search Scalability

11. **Expose Semantic Menu Tag Inputs in Restaurant Menu UI**
    - **Affected:** `RestaurantDashboardPage.tsx`.
    - **Fix:** Add optional `ingredients`, `flavor_tags`, `spice_level`, `preparation_style` inputs so restaurants boost AI Food Buddy accuracy directly.
    - **Complexity:** Low.

12. **PostgreSQL Full-Text (`tsvector` + GIN) & `pg_trgm` Fuzzy Menu Search**
    - **Affected:** `migrations/`, `backend/app/ai/food_search.py`.
    - **Fix:** Move scoring pre-filter into SQL before Python ranking once catalogs exceed ~10k items.
    - **Complexity:** Medium–High.

13. **Verify Live Gemini 3.8 Flash API Key + SMTP Password Reset Adapter**
    - **Affected:** Local `.env` (`GEMINI_API_KEY`), `auth_service.py`.
    - **Complexity:** Low.

---

## P4 — Polish & Production Operations

14. **Rider Approval Gate, Delivery Proof Photo, Admin CSV Export, Multi-Worker Production Load Benchmarks (`medium` / `large` / `eval_300`), Prometheus/Grafana Dashboard.**
    - **Complexity:** Medium–High.
