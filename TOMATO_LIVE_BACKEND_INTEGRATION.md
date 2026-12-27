# TOMATO LIVE — Backend Integration Report

**Date:** 2026-12-27

## Core Architecture
- **FastAPI modular monolith** + **PostgreSQL 18.3** (23 tables, Alembic `0001–0003`) + **Redis 7** (GEO, locks, rate limits, Pub/Sub, Celery broker/result) + **Celery Worker & Beat**.
- **Single-use WS tickets** supported on `/ws/orders/{id}/track`, `/ws/notifications`, and `/ws/admin/live`; frontend uses `POST /api/auth/ws-ticket` + exponential backoff with jitter.
- **Transactional Outbox:** Both `payment.succeeded` (`payment_service.py`) and ALL order status transitions (`order_state_machine.py:373`) write durable `outbox_events` inside the same PostgreSQL commit (zero duplicate entries).
- **Server-side 100m Delivery Geofence:** `order_state_machine.py` enforces `DELIVERY_CONFIRM_RADIUS_METERS` on `DELIVERED` for riders (`409 OUTSIDE_DELIVERY_RADIUS`; Admin override preserved).
- **Rider AI Navigation Fix:** `role_tools.py:tool_get_navigation_details` passes all 4 coordinates to `estimate_travel_minutes(...)` and unpacks `(road_km, eta_min)`.
- **Dispatch Fix:** `dispatch_service.py:accept_rider_offer` uses `len(other_offers)` (`OFFER_ACCEPTED` audit action).
- **Evaluation Contracts Preserved:** `POST /api/orders`, `POST /api/orders/{id}/status`, `POST /api/riders/{id}/location`, `GET /api/riders/{id}/offers`, `POST /api/riders/{id}/offers/{offerId}/accept`, `GET /api/orders/{id}`, `GET /api/orders/{id}/track`, `WS /ws/orders/{id}/track`, `POST /api/payments/webhook`, `POST /api/support/ask`, `POST /api/eval/actors`.
