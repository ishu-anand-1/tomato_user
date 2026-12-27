# TOMATO LIVE — Database Audit Summary

**Date:** 2026-12-27  
**Engine:** Native PostgreSQL 18.3 (`localhost:5432/tomato_live`) — Migrations head: `0003_food_recommendation_fields`

## Table Count Reconciliation
**23 SQLAlchemy tables total** in `backend/app/models/entities.py`:
`users`, `customers`, `restaurants`, `riders`, `menu_categories`, `menu_items`, `orders`, `order_items`, `payments`, `rider_locations`, `rider_offers`, `dispatch_assignments`, `delivery_events`, `notifications`, `refresh_tokens`, `password_reset_tokens`, `idempotency_keys`, `webhook_events`, `support_conversations`, `support_messages`, `audit_logs`, `outbox_events`, `order_reviews`.

## Key Integrity Guarantees
- Partial unique index `uq_dispatch_active_order` (`WHERE is_active = true`) prevents double rider assignment.
- `uq_idempotency_scope_key` prevents duplicate orders on retries.
- `webhook_events.event_id` unique constraint prevents webhook replay.
- `menu_items` optional semantic columns (`ingredients`, `flavor_tags`, `cuisine_tag`, `food_category`, `preparation_style`, `spice_level`, `dietary_tags`) + `support_conversations.context_metadata` added safely via additive migration `0003`.
- Missing future tables: `carts`, `cart_items`, `customer_addresses`, `refunds`, `delivery_proofs`.
