# TOMATO LIVE — Full Project Audit (Peach & Cream Product Edition)

**Date:** 2026-12-27  
**Tagline:** *Every Order. Every Moment. Live.*  
**Scope:** End-to-end audit covering React/Vite frontend, FastAPI backend, PostgreSQL 18.3 (23 tables, Alembic `0001–0003`), Redis 7, Celery + Beat, WebSockets, payments, AI (Gemini 3.8 Flash + Smart Food Buddy), and security.

---

## Summary
- **Backend Architecture:** Clean modular FastAPI monolith (`app/api/`, `app/services/`, `app/models/`, `app/ai/`, `app/workers/`, `app/realtime/`).
- **Database Source of Truth:** 23 SQLAlchemy tables with row locks (`SELECT ... FOR UPDATE`), `uq_dispatch_active_order` partial unique index, `idempotency_keys`, `webhook_events`, `outbox_events`, and `order_reviews`.
- **Frontend Architecture:** React 18 + TypeScript + Vite + Tailwind CSS **Peach & Cream Design System** (`#F46A24`, `#EF4B16`, `#FFE0C9`, `#FFF0E5`, `#FFFAF5`, `#FFFFFF`, `#262326`) with mobile-first bottom nav bar for Customer & Rider, Kitchen Display stage tabs, dish detail modal, and role-specific AI assistants.
- **Verified Defects Fixed:**
  1. `BUG-01`: `role_tools.py:tool_get_navigation_details` fixed (4-arg `estimate_travel_minutes` + regression test added in `test_ai_support.py`).
  2. `BUG-02`: `dispatch_service.py:accept_rider_offer` `NameError: other_pending_offers` fixed.
  3. `BUG-03`: Server-side `100m` delivery geofence enforced in `order_state_machine.py` for riders.
  4. `BUG-04`/`05`: Single-use `?ticket=` WS auth on all 3 channels + exponential backoff with jitter + live push `useNotificationsWebSocket.ts`.
  5. `outbox_events` verified duplicate-free across both payments and all order lifecycle transitions.
- **Transparent Remaining Gaps:** PG-backed `carts`/`cart_items`, `customer_addresses` multi-address book, `refunds` API/UI, operating hours schedule, handover/delivery OTP, rider approval gate, SMTP password reset adapter, Playwright E2E suite, and live Gemini API key round-trip verification.
