# TOMATO LIVE — Complete Feature Inventory (All 4 Roles)

**Audit Date:** 2026-12-27  
**Legend:** `VERIFIED WORKING` | `IMPLEMENTED BUT NOT VERIFIED` | `PARTIALLY WORKING` | `UI ONLY` | `BACKEND ONLY` | `MOCK/DEMO` | `BROKEN` | `MISSING`

---

## A. Customer Dashboard

| # | Feature | Frontend Component / Page | Backend API | DB Tables | Status | Evidence / Known Issue |
|---|---|---|---|---|---|---|
| 1 | Registration | `pages/auth/RegisterPage.tsx` | `POST /api/auth/register` | `users`, `customers` | VERIFIED WORKING | `test_auth.py` PASSED; blocks `ADMIN` signup |
| 2 | Login / Logout / Refresh | `LoginPage.tsx`, `useAuthStore.ts` | `POST /api/auth/login`, `/refresh`, `/logout` | `users`, `refresh_tokens` | VERIFIED WORKING | `test_auth.py` 4/4 PASSED; HttpOnly refresh cookie rotation |
| 3 | Password Reset | `PasswordResetPages.tsx` | `POST /api/auth/forgot-password`, `/reset-password` | `password_reset_tokens` | IMPLEMENTED BUT NOT VERIFIED | Raw dev token hidden behind `EXPOSE_DEV_RESET_TOKEN=false`; no real SMTP email adapter |
| 4 | Customer Dashboard | `CustomerDashboardPage.tsx` | `GET /api/restaurants`, `GET /api/orders` | `restaurants`, `orders` | IMPLEMENTED BUT NOT VERIFIED | Real KPIs (`Active`, `Total`, `Delivered`, `Cancelled`) |
| 5 | Restaurant Discovery & Search | `RestaurantsPage.tsx` | `GET /api/restaurants?search=&max_price=&veg_only=&sort=&include_eval=` | `restaurants`, `menu_items` | IMPLEMENTED BUT NOT VERIFIED | Searches dish names via `EXISTS`, budget, veg, sort low/high, hides `Eval Kitchen%` |
| 6 | Restaurant Details & Menu | `RestaurantDetailPage.tsx` | `GET /api/restaurants/{id}` | `restaurants`, `menu_categories`, `menu_items` | IMPLEMENTED BUT NOT VERIFIED | Category tabs, dish search, veg toggle, thumbnails |
| 7 | Cart & Quantity Mgmt | `CartCheckoutPages.tsx`, `useCartStore.ts` | *None (Client Zustand only)* | *None* | PARTIALLY WORKING (UI ONLY) | Works cleanly in session; **lost on hard page refresh**; single-restaurant cart |
| 8 | Delivery Address | `CustomerProfilePage`, `CheckoutPage` | `PATCH /api/auth/me` (profile default) / order payload | `customers` | PARTIALLY WORKING | Single `default_address` + lat/lng; no saved multi-address book |
| 9 | Checkout & Order Creation | `CartCheckoutPages.tsx` | `POST /api/orders` (`Idempotency-Key`) | `orders`, `order_items`, `idempotency_keys` | VERIFIED WORKING | `test_orders_and_webhooks.py` PASSED; server recalculates `NUMERIC(12,2)` totals |
| 10 | Demo Payment (UPI/Card/COD) | `DemoPaymentModal.tsx` | `POST /api/demo/payments/create`, `/simulate-success`, `/simulate-failure` | `payments`, `orders`, `delivery_events`, `outbox_events` | MOCK/DEMO (VERIFIED) | `test_demo_flow.py` 3/3 PASSED; clearly labeled `DEMO / SIMULATED`; blocked when `DEMO_MODE=false` |
| 11 | Signed Webhook Payment | *Backend / Eval* | `POST /api/payments/webhook` | `webhook_events`, `payments`, `orders`, `outbox_events` | VERIFIED WORKING | `test_orders_and_webhooks.py` & `test_challenge_compliance.py` PASSED |
| 12 | Order History & Details | `CustomerOrdersPages.tsx` | `GET /api/orders`, `GET /api/orders/{id}` | `orders`, `order_items`, `delivery_events` | IMPLEMENTED BUT NOT VERIFIED | Real DB history + timeline events |
| 13 | Live Order Tracking & Map | `CustomerOrderTrackPage`, `LiveTrackingMap.tsx`, `useOrderWebSocket.ts` | `WS /ws/orders/{id}/track`, `GET /api/orders/{id}/track` (SSE), `GET /api/orders/{id}/route` | `orders`, `riders` (+ Redis Pub/Sub) | PARTIALLY WORKING | Real WS + sequence dedup + OSRM route; `api.ts` sends `?token=` instead of `?ticket=`; Vite logged `ECONNABORTED` |
| 14 | Dynamic ETA | `CustomerOrderTrackPage` | `calculate_order_eta` in `eta_service.py` | `orders`, `riders` | PARTIALLY WORKING | Honest `Haversine × 1.32` estimate (no live traffic feed) |
| 15 | Notifications | `DashboardLayout.tsx` | `GET /api/notifications`, `POST /read-all` | `notifications` | PARTIALLY WORKING | Persisted in PG; **15s polling** (no WS push on UI) |
| 16 | Order Cancellation | `CustomerOrderDetailPage` | `POST /api/orders/{id}/status` (`CANCELLED`) | `orders`, `rider_offers`, `dispatch_assignments` | VERIFIED WORKING | Customers may cancel only while `PLACED` (`409` otherwise) |
| 17 | Refunds | *None* | *None* | `PaymentStatus.REFUNDED` enum only | MISSING | No refund API, gateway hook, or UI |
| 18 | Ratings & Reviews | `CustomerOrderDetailPage` | `POST/GET /api/orders/{id}/review` | `order_reviews`, `restaurants`, `riders` | VERIFIED WORKING | `test_enterprise_hardening.py` PASSED; recalculates SQL average ratings |
| 19 | AI Support + Food Buddy | `SupportPage.tsx` | `POST /api/support/ask`, `GET /health`, `POST /recommendations/search`, `DELETE /conversations/{id}` | `support_conversations`, `support_messages`, `menu_items` | PARTIALLY WORKING | Hinglish craving search, memory, recommendation cards, cart action; 2 minor tests patched awaiting re-run |

---

## B. Restaurant Dashboard

| # | Feature | Frontend | Backend API | DB Tables | Status | Evidence / Known Issue |
|---|---|---|---|---|---|---|
| 1 | Registration / Login / Profile | `RegisterPage`, `LoginPage`, `RestaurantDashboardPage` | `POST /api/auth/register`, `GET/PATCH /api/restaurants/mine` | `users`, `restaurants` | IMPLEMENTED BUT NOT VERIFIED | Profile editable; `is_open` toggle persisted |
| 2 | Approval / Activation | Admin toggle | `PATCH /api/admin/restaurants/{id}` | `restaurants.is_approved` | IMPLEMENTED BUT NOT VERIFIED | Persisted + audited in `audit_logs` |
| 3 | Incoming Order Notifications | `DashboardLayout.tsx` | `GET /api/notifications` | `notifications` | PARTIALLY WORKING | Created by `apply_payment_succeeded`; **15s polling** only (no WS/sound alert) |
| 4 | Order Queue & Status (`ACCEPTED`/`READY`/`REJECT`) | `RestaurantDashboardPage.tsx` | `GET /api/orders`, `POST /api/orders/{id}/status` | `orders`, `delivery_events`, `notifications` | IMPLEMENTED BUT NOT VERIFIED | Real PG orders; **6s polling**; payment gate returns `409 PAYMENT_REQUIRED` |
| 5 | Assigned Rider Visibility | `RestaurantDashboardPage.tsx` | `GET /api/orders` (`assigned_rider_id`) | `orders`, `riders` | PARTIALLY WORKING | Shows text `"Rider Assigned — Awaiting Pickup"`, does **not** render rider name/phone/ETA/arrival status on queue card |
| 6 | Handover Verification (PIN/OTP) | *None* | *None* | *None* | MISSING | Rider marks `PICKED_UP` directly without handover OTP |
| 7 | Menu CRUD & Categories | `RestaurantDashboardPage.tsx` | `POST /mine/categories`, `POST/PATCH/DELETE /mine/menu` | `menu_categories`, `menu_items` | PARTIALLY WORKING | Name/price/desc/veg/avail supported; **no UI inputs yet for new semantic columns** (`flavor_tags`, `spice_level`, `ingredients`) |
| 8 | Operating Hours Schedule | *None* | *None* | `restaurants.is_open` only | MISSING | Manual toggle only, no open/close hours schedule |
| 9 | Revenue Analytics | `RestaurantDashboardPage.tsx` (`Analytics` tab) | `GET /api/restaurants/mine/analytics?days=30` | `orders`, `order_items` | IMPLEMENTED BUT NOT VERIFIED | SQL-aggregated daily revenue + top-selling dishes |
| 10 | AI Kitchen Assistant | `RoleAssistantPanel.tsx` (`AI Kitchen` tab) | `POST /api/support/ask` (`RESTAURANT` role) | `support_conversations`, `orders`, `order_items` | VERIFIED (test PASSED) | `test_restaurant_assistant_and_confirmed_ready_action` PASSED (pending_action + FSM confirmation) |

---

## C. Rider Dashboard

| # | Feature | Frontend | Backend API | DB Tables | Status | Evidence / Known Issue |
|---|---|---|---|---|---|---|
| 1 | Registration / Login / Profile | `RegisterPage`, `RiderDashboardPage` | `POST /api/auth/register`, `GET /api/riders/me` | `users`, `riders` | IMPLEMENTED BUT NOT VERIFIED | Real DB profile, vehicle type/number, capacity |
| 2 | Rider Approval | *None* | *None* | *None* | MISSING | Newly registered riders can go online immediately |
| 3 | Online / Offline Toggle | `RiderDashboardPage.tsx` | `POST /api/riders/{id}/status` | `riders` (+ Redis GEO) | IMPLEMENTED BUT NOT VERIFIED | Celery Beat sweeps riders offline after `60s` without pings |
| 4 | GPS Updates | `RiderDashboardPage.tsx` | `POST /api/riders/{id}/location` | `riders`, `rider_locations` (+ Redis GEO) | PARTIALLY WORKING | Browser `navigator.geolocation` (5s) OR Demo Simulator when `PICKED_UP`; PG monotonic + jump guard verified |
| 5 | Incoming 30s Offers | `RiderDashboardPage.tsx` | `GET /api/riders/{id}/offers` | `rider_offers` | IMPLEMENTED BUT NOT VERIFIED | Exact eval contract `{offers: [{offer_id, order_id}]}`; **3s polling** |
| 6 | Offer Accept / Reject | `RiderDashboardPage.tsx` | `POST /api/riders/{id}/offers/{offerId}/accept`, `/reject` | `rider_offers`, `dispatch_assignments`, `riders`, `orders` | **BROKEN → PATCHED (awaiting re-run)** | **`NameError: other_pending_offers`** hit in `dispatch_service.py:586` during `pytest` on 2026-12-27; fix applied |
| 7 | Direct Claim Ready Orders | `RiderDashboardPage.tsx` | `GET /available-orders`, `POST /orders/{orderId}/accept` | `orders`, `dispatch_assignments`, `riders` | VERIFIED WORKING | `test_enterprise_hardening.py::test_direct_claim_and_post_delivery_review` PASSED |
| 8 | Assigned Deliveries & Nav Map | `RiderDashboardPage.tsx`, `LiveTrackingMap.tsx` | `GET /api/riders/{id}/assignments`, `GET /api/orders/{id}/route` | `orders`, `riders` | IMPLEMENTED BUT NOT VERIFIED | Real pickup/drop + OSRM polyline |
| 9 | Pickup & Delivery Confirmation | `RiderDashboardPage.tsx` | `POST /api/orders/{id}/status` | `orders`, `dispatch_assignments`, `riders` | PARTIALLY WORKING | **100m geofence lock is UI-only**; backend `order_state_machine.py` does NOT reject API calls outside 100m! |
| 10 | Delivery Proof (OTP/Photo) | *None* | *None* | *None* | MISSING | No OTP or photo proof upload |
| 11 | Earnings & History | `RiderDashboardPage.tsx` | `GET /api/riders/{id}/history`, `GET /api/riders/me` | `riders`, `orders` | IMPLEMENTED BUT NOT VERIFIED | Flat `max(delivery_fee, ₹25.00)` payout per completed trip |
| 12 | AI Rider Assistant | `RoleAssistantPanel.tsx` | `POST /api/support/ask` (`RIDER` role) | `support_conversations`, `orders`, `riders` | **PARTIALLY BROKEN** | Status/earnings PASSED; **`tool_get_navigation_details` in `role_tools.py:433` calls `estimate_travel_minutes(dist_km)` with wrong arg count → `TypeError` on active delivery!** |

---

## D. Admin Dashboard

| # | Feature | Frontend | Backend API | DB Tables | Status | Evidence / Known Issue |
|---|---|---|---|---|---|---|
| 1 | Platform Overview & Surge | `AdminDashboardPage.tsx` | `GET /api/admin/metrics?days=` | SQL-aggregated `orders`, `riders`, `restaurants`, `customers`, `rider_offers` | IMPLEMENTED BUT NOT VERIFIED | Real Recharts charts + surge calculation |
| 2 | Dispatch / Outbox / Celery Queue | `AdminDashboardPage.tsx` | `GET /api/admin/dispatch-overview` | `orders`, `rider_offers`, `outbox_events` + Redis `LLEN celery` | IMPLEMENTED BUT NOT VERIFIED | Real DB/Redis queue metrics |
| 3 | User / Restaurant Management | `AdminDashboardPage.tsx` | `GET/PATCH /api/admin/users`, `/restaurants` | `users`, `restaurants`, `audit_logs` | IMPLEMENTED BUT NOT VERIFIED | Suspend/activate & approve/revoke audited |
| 4 | Live Fleet Map & Demo Sim Control | `AdminDashboardPage.tsx` | `GET /api/admin/riders`, `GET /api/demo/simulations`, `POST /stop` | `riders` | IMPLEMENTED BUT NOT VERIFIED | Shows online fleet pins (10s poll; does not use `/ws/admin/live`) |
| 5 | Payments & Audit Logs | `AdminDashboardPage.tsx` | `GET /api/admin/payments`, `GET /api/admin/audit-logs` | `payments`, `audit_logs` | IMPLEMENTED BUT NOT VERIFIED | Read-only tables |
| 6 | Refunds Management | *None* | *None* | *None* | MISSING | No refund workflow |
| 7 | AI Ops Copilot | `RoleAssistantPanel.tsx` (`AI Copilot` tab) | `POST /api/support/ask` (`ADMIN` role) | SQL-aggregated tables | IMPLEMENTED BUT NOT VERIFIED | 11 read-only admin tools registered |
