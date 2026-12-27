# TOMATO LIVE — Backend Integration & Defect Fix Report

**Date:** 2026-12-27

---

## 1. Real Defects Fixed in This Phase

| ID | File | Fix Applied |
|---|---|---|
| **`BUG-01` (P0)** | `backend/app/ai/role_tools.py` | Fixed `tool_get_navigation_details()` calling `estimate_travel_minutes(dist_km)` (wrong arity) → now calls `estimate_travel_minutes(rider.current_lat, rider.current_lng, target_lat, target_lng)` unpacking `(road_km, eta_min)`. |
| **`BUG-02` (P1)** | `backend/app/services/dispatch_service.py` | Previously fixed `NameError: other_pending_offers` → `len(other_offers)` inside `accept_rider_offer()`. |
| **`BUG-03` (P1)** | `backend/app/services/order_state_machine.py` | Added **server-side `100m` delivery geofence check** on `DELIVERED` transition for `UserRole.RIDER` (returns `409 OUTSIDE_DELIVERY_RADIUS` when rider has live coords > 100m away; `ADMIN` retains override). Updated `backend/tests/test_enterprise_hardening.py` to test both rejection & arrival success! |
| **`BUG-04` (P2)** | `backend/app/api/ws.py`, `frontend/src/services/api.ts`, `useOrderWebSocket.ts`, `useNotificationsWebSocket.ts` | Added single-use `?ticket=` support on `/ws/notifications` and `/ws/admin/live`; frontend now calls `POST /api/auth/ws-ticket` before opening sockets so JWTs stay out of WS query URLs! |
| **`BUG-05` (P2)** | `frontend/src/hooks/useOrderWebSocket.ts` | Added **exponential backoff with random jitter** (`1.5s → 30s`) to prevent reconnect storms on backend restart. |

---

## 2. Database Table Reconciliation (22 vs 23)
Reconciled against `backend/app/models/entities.py`: **23 SQLAlchemy tables total** (`users`, `customers`, `restaurants`, `riders`, `menu_categories`, `menu_items`, `orders`, `order_items`, `payments`, `rider_locations`, `rider_offers`, `dispatch_assignments`, `delivery_events`, `notifications`, `refresh_tokens`, `password_reset_tokens`, `idempotency_keys`, `webhook_events`, `support_conversations`, `support_messages`, `audit_logs`, `outbox_events`, `order_reviews`).  
*No destructive schema changes made; migrations `0001–0003` remain intact.*

---

## 3. Preserved Mandatory API Contracts
Unchanged: `POST /api/orders`, `POST /api/orders/{id}/status`, `POST /api/riders/{id}/location`, `GET /api/riders/{id}/offers`, `POST /api/riders/{id}/offers/{offerId}/accept`, `GET /api/orders/{id}`, `GET /api/orders/{id}/track`, `WS /ws/orders/{id}/track`, `POST /api/payments/webhook`, `POST /api/support/ask`, `POST /api/eval/actors`.
