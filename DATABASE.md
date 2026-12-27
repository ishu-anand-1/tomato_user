# TOMATO LIVE — Database Architecture (`DATABASE.md`)

- **Source of Truth:** Local PostgreSQL 18.3 (`localhost:5432/tomato_live`) via SQLAlchemy 2.0 async + `asyncpg`.
- **Migrations:** Managed strictly through Alembic (`backend/migrations/versions/`).
  - `0001_initial_schema.py`: 20 core tables + `password_reset_tokens`.
  - `0002_enterprise_upgrades.py`: Adds `outbox_events`, `order_reviews`, `ix_orders_created_payment`, and `ix_refresh_tokens_expires_at`.

## Core Table Groups
1. **Identity & Auth:** `users`, `customers`, `restaurants`, `riders`, `refresh_tokens`, `password_reset_tokens`, `audit_logs`.
2. **Catalog & Orders:** `menu_categories`, `menu_items`, `orders`, `order_items` (immutable price/name snapshots), `order_reviews` (unique per order, 1–5 ratings).
3. **Payments & Idempotency:** `payments` (`NUMERIC(12,2)`, unique `provider_event_id`), `webhook_events` (unique `event_id`), `idempotency_keys` (unique `(scope, key)`).
4. **Dispatch & Tracking:** `rider_locations` (sampled history only), `rider_offers`, `dispatch_assignments` (partial unique index `uq_dispatch_active_order` on `order_id WHERE is_active = true`), `delivery_events`.
5. **Realtime, Notifications & AI:** `outbox_events` (partial index `ix_outbox_pending`), `notifications`, `support_conversations`, `support_messages`.

## Key Integrity Constraints
- `CHECK (active_orders_count + reserved_capacity_count <= capacity)` on `riders`.
- Partial unique index `uq_dispatch_active_order` guarantees **zero double assignments** at the database engine level.
- Monetary values use `NUMERIC(12,2)` (never float).

## Retention Policy (Celery Beat Daily Task `tomato.cleanup_retention`)
- `rider_locations`: `RIDER_LOCATION_RETENTION_DAYS` (default 14 days).
- `idempotency_keys`: `IDEMPOTENCY_RETENTION_DAYS` (default 7 days past expiry).
- `refresh_tokens`: `REFRESH_TOKEN_RETENTION_DAYS` (default 30 days past expiry).
- **Never auto-deleted:** `orders`, `order_items`, `payments`, `webhook_events`, `delivery_events`, `audit_logs`.
