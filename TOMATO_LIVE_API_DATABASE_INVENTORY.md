# TOMATO LIVE — API & Database Inventory

**Audit Date:** 2026-12-27  
**Database Engine:** Native PostgreSQL 18.3 (`localhost:5432/tomato_live`) — Migrations head: `0003_food_recommendation_fields`  
**Total SQLAlchemy Tables:** **22**

---

## 1. PostgreSQL Database Inventory

| # | Table | Purpose | Key Constraints / Indexes | Retention / Notes |
|---|---|---|---|---|
| 1 | `users` | Auth identity & role (`CUSTOMER`, `RESTAURANT`, `RIDER`, `ADMIN`) | Unique `email`, Argon2id `password_hash`, `is_active` | Soft deactivate via Admin |
| 2 | `customers` | Customer profile & single default delivery address/lat/lng | FK `user_id` unique | Missing multi-address table |
| 3 | `restaurants` | Kitchen profile, coords, fee, rating, `is_open`, `is_approved` | FK `user_id`, lat/lng checks | Missing operating hours schedule |
| 4 | `riders` | Fleet profile, vehicle, capacity, active/reserved counts, live coords, `last_seen_at`, earnings | FK `user_id`, capacity check constraints | Monotonic GPS guard in `location_service.py` |
| 5 | `menu_categories` | Menu sections per restaurant | `uq_category_restaurant_name` | Cascade delete with restaurant |
| 6 | `menu_items` | Dishes, price, veg, avail, prep time + **new nullable semantic cols** (`ingredients`, `flavor_tags`, `cuisine_tag`, `food_category`, `preparation_style`, `spice_level`, `dietary_tags`) | `ck_menu_item_price_nonneg`, `ix_menu_items_food_category`, `ix_menu_items_spice_level` | Legacy rows have `NULL` semantic cols |
| 7 | `orders` | Authoritative order state, payment state, `NUMERIC(12,2)` money, pickup/drop coords, lifecycle timestamps | Unique `order_number`, composite indexes `status_created`, `restaurant_status`, `customer_created`, `created_payment` | Restrict delete on customer/restaurant |
| 8 | `order_items` | Immutable dish/price snapshots per order | FK `order_id` cascade, `menu_item_id` set null | Safe historical pricing |
| 9 | `payments` | Payment transactions & provider event IDs | `ck_payment_amount_nonneg`, index on `status`, `order_id` | No refunds table yet |
| 10 | `rider_locations` | Sampled GPS history (every `30s` via Redis slot gate) | `ix_rider_locations_rider_time` | Daily retention (`14d` default) |
| 11 | `rider_offers` | 30s dispatch offers & capacity reservation tracking | `uq_offer_order_rider_attempt`, `ix_rider_offers_status_expires` | Swept every 5s by Celery Beat |
| 12 | `dispatch_assignments` | Active/completed rider assignments | **Partial unique index `uq_dispatch_active_order` (`WHERE is_active = true`)** | DB-enforced single active rider per order! |
| 13 | `delivery_events` | Immutable order lifecycle timeline | FK `order_id` cascade | Powers Live Event Stream & timeline |
| 14 | `notifications` | In-app notifications per user | FK `user_id` cascade | Polled every 15s by UI |
| 15 | `refresh_tokens` | Hashed JWT refresh tokens for rotation/revocation | Unique token hash | Daily retention (`30d`) |
| 16 | `password_reset_tokens` | Hashed one-time reset tokens | Unique `token_hash` | Expiry enforced |
| 17 | `idempotency_keys` | Duplicate `POST /api/orders` protection | `uq_idempotency_scope_key`, `ix_idempotency_expires` | Daily retention (`7d`) |
| 18 | `webhook_events` | Replay-proof processed webhook IDs | Unique `event_id` | Prevents duplicate payment events |
| 19 | `support_conversations` | Persisted AI chats + **`context_metadata` JSON** (food preferences & last recommendations) | FK `user_id` cascade | Scoped strictly to owning user |
| 20 | `support_messages` | Individual chat messages, `tool_calls`, `provider`, `delay_classification` | FK `conversation_id` cascade | Ordered by `created_at` |
| 21 | `audit_logs` | Admin/status/dispatch security audit trail | Indexes on `actor_user_id`, `action`, `created_at` | Append-only audit evidence |
| 22 | `outbox_events` | Transactional outbox for durable critical event publishing | Partial index `ix_outbox_pending` (`WHERE status = 'PENDING'`) | Published every 5s by Celery Beat |
| 23 | `order_reviews` | One post-delivery review per order | `uq_order_reviews_order_id`, rating checks `1..5` | Recomputes SQL avg ratings |

*(Note: 23 tables total including `password_reset_tokens`, `outbox_events`, and `order_reviews`.)*  
**Missing expected tables:** `carts`, `cart_items`, `customer_addresses`, `refunds`, `delivery_proofs`.

---

## 2. REST & WebSocket API Inventory

### Health & Observability
- `GET /` — Public service info
- `GET /health` — Public PG + Redis + AI config status (no secrets)
- `GET /ready` — K8s/Nginx readiness probe (`200` / `503`)
- `GET /metrics` — Prometheus metrics (excluded from OpenAPI)

### Authentication (`/api/auth`)
- `POST /api/auth/register` — Public (`CUSTOMER`/`RESTAURANT`/`RIDER` only; blocks `ADMIN`)
- `POST /api/auth/login` — Public (rate limited)
- `POST /api/auth/refresh` — HttpOnly cookie refresh rotation
- `POST /api/auth/logout` — Revokes refresh token
- `GET /api/auth/me`, `PATCH /api/auth/me` — Authenticated profile
- `POST /api/auth/forgot-password`, `POST /api/auth/reset-password` — Reset token flow (raw token hidden unless `EXPOSE_DEV_RESET_TOKEN=true`)
- `POST /api/auth/ws-ticket` — Generates single-use WebSocket ticket (**unused by `api.ts` today!**)

### Restaurants (`/api/restaurants`)
- `GET /api/restaurants` — Public dish/restaurant/budget/veg/sort search (`include_eval` param)
- `GET /api/restaurants/{id}` — Public menu & categories
- `GET /api/restaurants/mine`, `PATCH /api/restaurants/mine` — `RESTAURANT`
- `POST /api/restaurants/mine/categories` — `RESTAURANT`
- `POST /api/restaurants/mine/menu`, `PATCH /api/restaurants/mine/menu/{item_id}`, `DELETE /api/restaurants/mine/menu/{item_id}` — `RESTAURANT`
- `GET /api/restaurants/mine/analytics?days=30` — `RESTAURANT` (SQL-aggregated)

### Orders & Tracking (`/api/orders`)
- `POST /api/orders` — `CUSTOMER` (`Idempotency-Key` required, user-keyed rate limit) — **Eval Contract**
- `GET /api/orders` — Role-scoped list
- `GET /api/orders/{order_id}` — Authorized full order + timeline — **Eval Contract**
- `POST /api/orders/{order_id}/status` — Role/FSM-gated state transitions — **Eval Contract**
- `POST /api/orders/{order_id}/review`, `GET /api/orders/{order_id}/review` — Customer post-delivery review
- `GET /api/orders/{order_id}/route` — OSRM road route (or labeled approximate fallback)
- `GET /api/orders/{order_id}/track` — SSE live tracking fallback — **Eval Contract**

### Payments & Demo (`/api/payments`, `/api/demo`)
- `POST /api/payments/webhook` — Raw-body HMAC-SHA256 verified webhook — **Eval Contract**
- `POST /api/payments/simulate` — Dev-only signed webhook simulator
- `GET /api/demo/status` — Public demo capability flags
- `POST /api/demo/payments/create`, `POST /api/demo/payments/{id}/simulate-success`, `simulate-failure` — Gated by `DEMO_MODE`
- `GET /api/demo/simulations`, `POST /api/demo/simulations/{order_id}/stop` — Admin simulation controls

### Riders & Dispatch (`/api/riders`)
- `GET /api/riders/me` — `RIDER`
- `POST /api/riders/{id}/status` — Online/offline toggle
- `POST /api/riders/{id}/location` — GPS ingest (rider-keyed rate limit, monotonic + jump guard) — **Eval Contract**
- `GET /api/riders/{id}/offers` — `{offers: [{offer_id, order_id}]}` — **Eval Contract**
- `POST /api/riders/{id}/offers/{offerId}/accept`, `/reject` — Atomic offer acceptance — **Eval Contract**
- `GET /api/riders/{id}/available-orders`, `POST /api/riders/{id}/orders/{orderId}/accept` — Direct claim
- `GET /api/riders/{id}/assignments` — Active orders with `distance_to_drop_m` & `within_delivery_radius`
- `GET /api/riders/{id}/history` — Completed trips & payouts

### AI Support & Smart Food Buddy (`/api/support`)
- `GET /api/support/health` — Public sanitized AI provider readiness
- `POST /api/support/ask` — Role-aware AI + Gemini Food Buddy + safe confirmed actions — **Eval Contract**
- `POST /api/support/recommendations/search` — Hybrid semantic menu search
- `GET /api/support/conversations?limit=&offset=` — Paginated user chats
- `GET /api/support/conversations/{id}/messages` — Owned messages
- `DELETE /api/support/conversations/{id}` — Owned chat deletion (`204`)

### Admin (`/api/admin`, all `ADMIN` only)
- `GET /api/admin/metrics?days=`, `GET /api/admin/dispatch-overview`
- `GET /api/admin/restaurants`, `PATCH /api/admin/restaurants/{id}`
- `GET /api/admin/riders`, `GET /api/admin/users`, `PATCH /api/admin/users/{id}`
- `GET /api/admin/payments`, `GET /api/admin/audit-logs`

### Notifications & Evaluation
- `GET /api/notifications`, `POST /api/notifications/read-all`
- `POST /api/eval/actors` — Gated by `EVAL_MODE=true` — **Eval Contract**

### WebSockets
- `WS /ws/orders/{order_id}/track` — Supports `?ticket=`, `?token=`, or header
- `WS /ws/notifications` — Supports `?token=` only (not wired in UI yet!)
- `WS /ws/admin/live` — Supports `?token=` only (not wired in UI yet!)
