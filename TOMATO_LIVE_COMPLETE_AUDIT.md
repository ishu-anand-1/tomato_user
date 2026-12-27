# TOMATO LIVE — Complete Product Audit & Status Matrix

**Date:** 2026-12-27  
**Tagline:** *Every Order. Every Moment. Live.*  
**Design Palette:** Peach & Cream (`#F46A24` / `#EF4B16` / `#FFE0C9` / `#FFF0E5` / `#FFFAF5` / `#FFFFFF` / `#262326`)

| Area | Status | Evidence / Notes |
|---|---|---|
| **Design System (Peach & Cream)** | IMPLEMENTED BUT NOT VERIFIED | `tailwind.config.js`, `index.html`, `styles/index.css`, `Primitives.tsx`, `DesignSystem.tsx` |
| **Customer Home & Discovery** | IMPLEMENTED BUT NOT VERIFIED | Greeting, address, search bar → URL `?search=`, peach hero banner, horizontal category chips, real restaurants & active deliveries |
| **Restaurant Details & Dish Sheet** | IMPLEMENTED BUT NOT VERIFIED | Category tabs, dish search, veg toggle, thumbnails, **Food Detail modal/bottom sheet** with qty picker & ingredients |
| **Cart & Checkout** | PARTIALLY WORKING (MOCK/DEMO payment) | Zustand client-side cart (no PG `carts` table); idempotent `POST /api/orders`; demo UPI/Card/COD clearly labeled |
| **Signed Webhook Payments** | VERIFIED WORKING | `test_orders_and_webhooks.py` & `test_challenge_compliance.py` PASSED (HMAC-SHA256, replay-proof) |
| **Live Tracking & ETA** | PARTIALLY WORKING | Real WS + SSE snapshot, single-use `?ticket=`, exponential backoff, OSRM route; ETA uses `Haversine × 1.32` |
| **Restaurant Kitchen Display** | IMPLEMENTED BUT NOT VERIFIED | Stage filter pills (`All`, `New`, `Preparing`, `Ready`, `Picked Up`, `Completed`), order age timer, assigned rider name/vehicle card, semantic menu tags, SQL analytics, `AI Kitchen` |
| **Rider Delivery App** | PARTIALLY WORKING | Mobile-first peach hub, online toggle, 30s offers, direct claim, **server-side 100m geofence** enforced in FSM, history, `AI Rider` (`BUG-01` fixed!) |
| **Admin Operations Center** | IMPLEMENTED BUT NOT VERIFIED | SQL KPIs, dispatch/outbox/Celery queue depth, fleet map, users/restaurants toggles, audit logs, `AI Copilot` |
| **AI Assistant (Gemini 3.8 Flash)** | PARTIALLY WORKING | Hinglish/English/Hindi craving parser, hybrid menu search, recommendation cards + Add to Cart, 4 role assistants; live Gemini key check awaiting local run |
| **Transactional Outbox** | IMPLEMENTED BUT NOT VERIFIED | Now persists **both** `payment.succeeded` AND order lifecycle events (`ACCEPTED`, `READY`, `PICKED_UP`, `DELIVERED`, `CANCELLED`) |
| **Missing Modules** | MISSING | PG-backed cart, multi-address book, refunds API/UI, operating hours schedule, handover/delivery OTP, rider approval gate, Playwright E2E |
