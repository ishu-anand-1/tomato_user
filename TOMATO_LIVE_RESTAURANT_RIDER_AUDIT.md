# TOMATO LIVE — Restaurant, Rider & Real-Time Communication Audit

**Audit Date:** 2026-12-27

---

## 1. End-to-End Restaurant Workflow Trace

```text
Customer Payment Succeeds
  ──► payment_service.py:apply_payment_succeeded()
        • Sets orders.payment_status = 'SUCCEEDED'
        • Inserts DeliveryEvent('PAYMENT_SUCCEEDED')
        • Inserts Notification(user_id=restaurant.user_id, title='New Paid Order')
        • Inserts OutboxEvent(event_type='payment.succeeded', channel='tomato:ws:order:{id}')
  ──► RestaurantDashboardPage.tsx
        • Polls GET /api/orders?limit=100 every 6,000 ms (NO WebSocket listener!)
        • Polls GET /api/notifications?limit=15 every 15,000 ms via DashboardLayout.tsx
  ──► Restaurant clicks ACCEPT / REJECT / Mark READY
        • POST /api/orders/{id}/status
        • order_state_machine.py:transition_order_status() locks Order row (FOR UPDATE)
        • Rejects unpaid orders (409 PAYMENT_REQUIRED) & illegal transitions (409)
        • On READY -> returns should_dispatch=True -> orders.py calls enqueue_dispatch_job(order_id)
  ──► Customer sees updates
        • WebSocket /ws/orders/{id}/track receives sequence-numbered event via Redis Pub/Sub
        • Restaurant sees `order.assigned_rider_id != null` as text only ("Rider Assigned — Awaiting Pickup")
```

### Key Restaurant Findings
1. **Data Authenticity:** 100% real PostgreSQL orders (no hardcoded/mock orders in `RestaurantDashboardPage.tsx`).
2. **Delivery Latency:** Because the restaurant UI polls every **6s** instead of subscribing to `/ws/notifications`, new paid orders and rider assignments take 0–6s to appear.
3. **Missing Restaurant Visibility:** Queue cards do not display assigned rider name, vehicle number, distance to restaurant, or arrival status even though `OrderResponse.rider` already returns them!
4. **Missing Workflows:** No operating hours schedule (`opening_time`/`closing_time`), no sound/desktop incoming-order alert, no handover OTP, no UI fields for `menu_items` semantic tags (`flavor_tags`, `spice_level`, `ingredients`).
5. **Unpaid Order Protection:** Confirmed **enforced server-side** (`order_state_machine.py:134`).

---

## 2. End-to-End Rider Workflow Trace

```text
Order Marked READY
  ──► enqueue_dispatch_job(order_id) [Celery task tomato.dispatch_order OR inline fallback]
  ──► dispatch_service.py:dispatch_next_rider_for_order()
        • Redis GEOSEARCH tomato:riders:geo (3km -> 6km -> ... -> 15km)
        • Filters online, fresh GPS (<= 60s), remaining capacity > 0
        • Locks Rider row (FOR UPDATE), increments reserved_capacity_count
        • Creates RiderOffer (status=PENDING, expires_at=now+30s)
  ──► RiderDashboardPage.tsx
        • Polls GET /api/riders/{id}/offers every 3,000 ms
        • Polls GET /api/riders/{id}/available-orders every 4,000 ms (direct claim enabled)
        • Polls GET /api/riders/{id}/assignments every 3,000 ms
  ──► Rider Accepts Offer (OR Direct-Claims Ready Order)
        • POST /api/riders/{id}/offers/{offerId}/accept
        • BUG FOUND (2026-12-27 pytest): Line 586 raised NameError('other_pending_offers') — PATCHED to len(other_offers)
        • Inserts DispatchAssignment (uq_dispatch_active_order partial unique index)
        • Cancels competing pending offers & releases reservations
  ──► Rider Confirms Pickup
        • POST /api/orders/{id}/status {status: 'PICKED_UP'}
        • If DEMO_RIDER_SIMULATION=true -> orders.py launches schedule_pickup_to_delivery_drive()
        • RiderDashboardPage disables navigator.geolocation during simulation & shows amber banner
  ──► Live GPS & Arrival (<= 100m)
        • POST /api/riders/{id}/location -> monotonic guard -> jump guard (160 km/h) -> Redis GEO + PG sample (30s)
        • Publishes rider.location_updated to tomato:ws:order:{id} & tomato:ws:admin
        • RiderDashboardPage unlocks "Confirm Delivery Complete" ONLY when within_delivery_radius == true
  ──► Rider Confirms Delivery
        • POST /api/orders/{id}/status {status: 'DELIVERED'}
        • WARNING: Backend FSM does NOT enforce 100m geofence server-side!
        • Releases active_orders_count, increments total_deliveries & total_earnings (+max(delivery_fee, ₹25))
```

### Real GPS vs Demo Simulator GPS Distinction
- **Real GPS:** Browser `navigator.geolocation.getCurrentPosition()` every 5s when rider is online and NOT currently demo-driving an active order.
- **Simulated GPS:** Backend `demo_simulator_service.py` moves the rider smoothly along an OSRM route polyline (stops inside 100m awaiting manual rider confirmation when `DEMO_AUTO_COMPLETE_DELIVERY=false`). Snapshots explicitly carry `is_demo_simulation: true`.

---

## 3. Real-Time Communication Architecture & Answers

| Channel | Technology | Durable? | Consumers |
|---|---|---|---|
| **Customer Order Tracking** | WebSocket `/ws/orders/{id}/track` + SSE `/api/orders/{id}/track` | Snapshot from PG + Redis Pub/Sub (ephemeral live events) | `CustomerOrderTrackPage` |
| **Critical Payment Event** | Transactional `outbox_events` → Celery Beat (`publish-outbox-every-5s`) → Redis Pub/Sub | **YES (PG-backed outbox)** | All subscribers |
| **Order Status & Rider Assigned** | Direct `publish_event()` → Redis Pub/Sub | **NO (ephemeral if subscriber offline)** | Customer WS (recovered on reconnect via PG snapshot) |
| **Rider GPS Updates (5s)** | Direct `publish_order_tracking_event()` → Redis Pub/Sub (`sequence` via Redis `INCR`) | **NO (intentional; current lat/lng in PG)** | Customer WS & Admin channel |
| **Restaurant / Rider / Admin UIs** | HTTP Polling (`3s / 4s / 6s / 8s / 10s / 15s`) | **YES (reads PG directly)** | `RestaurantDashboardPage`, `RiderDashboardPage`, `AdminDashboardPage`, `DashboardLayout` |

### Key Communication Answers
1. **How does restaurant get a new order?** Polling `GET /api/orders` every 6s (+ DB notification polled every 15s).
2. **How does rider get an offer?** Polling `GET /api/riders/{id}/offers` every 3s.
3. **What if WebSocket disconnects?** `useOrderWebSocket.ts` reconnects every 3s and receives a fresh **canonical PG snapshot** on open (recovering missed status changes, though intermediate `eventsLog` entries are not replayed).
4. **What about multiple backend instances?** `ConnectionManager` subscribes via Redis Pub/Sub (`psubscribe tomato:ws:*`), so WS fan-out works horizontally across multiple FastAPI replicas! However, `demo_simulator_service.py` task registry (`_active_tasks`) is process-local (guarded by a Redis lock to avoid duplicate sims).
5. **Why did Vite print `write ECONNABORTED`?** Normal Vite dev proxy warning when either the browser closes a WS tab or Uvicorn `--reload` drops the upstream socket mid-write.
