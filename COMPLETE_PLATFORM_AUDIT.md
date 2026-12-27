# TOMATO LIVE — Complete Platform Audit (`COMPLETE_PLATFORM_AUDIT.md`)

> **Date:** 2026-12-26
> **Scope:** Full-stack inspection of Customer, Restaurant, Rider, Admin portals, AI Support, API Docs, Backend services, PostgreSQL, Redis, Celery, WebSockets/SSE, Security, and Deployment.
> **Classification Key:** `WORKING` (runtime verified in previous owner terminal runs) • `PARTIALLY WORKING` • `BROKEN` • `MISSING` • `BLOCKED` (external provider or blocked shell).

---

## 1. Platform Feature Audit Matrix

| Module / Feature | Status | Details & Action Taken |
|---|---|---|
| **Auth (`/register`, `/login`, `/refresh`, `/logout`)** | `WORKING` | Verified by `pytest` (`4/4`). Argon2id, in-memory JWT, rotating HttpOnly refresh cookies, reuse detection, public `ADMIN` signup blocked. |
| **Forgot / Reset Password** | `PARTIALLY WORKING` | Token flow works; raw `dev_reset_token` hidden by default (`EXPOSE_DEV_RESET_TOKEN=false`). External SMTP email sending is `BLOCKED` (no credentials configured). |
| **AI Support — Backend Order Context & Fallback** | `BROKEN` → **Fixing now** | Previously failed to detect `TL-XXXX` order numbers in chat, showed raw `[Local Grounded Fallback — no external LLM API key configured]` text inside user answers, missed tools (`check_cancellation_eligibility`, `get_payment_status`, `get_restaurant_status`, `get_rider_assignment`, `get_customer_orders`), and didn't surface multiple-active-order cards. |
| **AI Support — Frontend UI** | `PARTIALLY WORKING` → **Fixing now** | Had saved history sidebar + chips, but lacked separate `AI Provider` / `Data Source` / `Order Context` badges, retry-failed button, clear-conversation button, timestamps, and compact multi-order disambiguation cards. |
| **Customer Dashboard (`/customer/dashboard`)** | `PARTIALLY WORKING` → **Fixing now** | Uses real APIs; adding explicit `Delivered` & `Cancelled` KPIs alongside `Active` & `Total` + image fallback component. |
| **Discover Restaurants (`/customer/restaurants`)** | `WORKING` (source upgraded) | Dish (`chicken lolipop`), restaurant, cuisine, budget (`max_price`), sort (`rating_desc / price_asc / price_desc / prep_asc`), veg, open-now, hide eval kitchens. Adding graceful `onError` image fallback on cards & detail banner. |
| **Cart & Checkout (`/customer/cart`, `/checkout`)** | `WORKING` | Verified by `pytest`, `smoke`, `small`. Server-side Decimal pricing, `Idempotency-Key`, Demo UPI/Card/COD with failure/retry, cancelled-order payment guard. |
| **Orders & Live Tracking (`/customer/orders/:id/track`)** | `WORKING` | WebSocket primary + SSE fallback sharing `build_tracking_snapshot()`, sequence dedupe, stage-accurate ETA, post-delivery 1–5 rating widget. Adding explicit `"Rider location is currently unavailable."` banner when GPS is missing/stale (>60s). |
| **Restaurant Portal (`/restaurant/dashboard`)** | `WORKING` | Separate sidebar, kitchen open/close, menu categories/add/edit/pause/delete, accept/reject/mark READY (async dispatch + outbox), SQL-aggregated Analytics tab. |
| **Rider Portal (`/rider/dashboard`)** | `WORKING` | Separate sidebar, online/offline, 5s browser GPS, 30s offer countdown, direct claim (`available-orders`), 100m geofenced delivery unlock button with smooth OSRM bike drive, route map, delivery history. |
| **Admin Portal (`/admin/dashboard`)** | `WORKING` | SQL-aggregated KPIs (7/30/90d), dispatch/outbox/Celery queue cards, live fleet map, active demo simulations + stop, Users/Restaurants/Riders/Orders/Payments/Audit tabs. |
| **Developer API Docs (`/developer/docs`)** | `PARTIALLY WORKING` → **Fixing now** | Only listed endpoint names without full request/response examples, auth/role tags, copy buttons, or WS/SSE snippets. Upgrading completely. |
| **PostgreSQL 18.3 Schema (22 tables)** | `WORKING` | Verified via `alembic upgrade head` (`0001_initial_schema` → `0002_enterprise_upgrades`). |
| **Redis 7 GEO / PubSub / Locks / Rate Limits** | `WORKING` | Verified via `gps_stress` (`1,324/1,324 OK`) and live WS tracking. |
| **Celery Worker & Beat** | `WORKING` | Verified in user logs (5s offer cleanup, 5s outbox publisher, 15s offline sweep, daily retention cleanup). |
| **Load Simulator (`eval_300`, `small`, `smoke`, `gps_stress`)** | `WORKING` | `smoke` (10/10), `small` (100/100 ×2), `gps_stress` (1,324/1,324) verified; `eval_300` implemented awaiting local run. |
| **External Razorpay / SMTP / Push** | `BLOCKED` | Requires external merchant/SMTP/FCM credentials; adapters/safe notices in place. |

---

## 2. Shell Verification Note
`run_command` is blocked in this environment (`Access is denied.`). Local verification commands are provided at the end of the final reply.
