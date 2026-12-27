# TOMATO LIVE — Implementation Roadmap

**Date:** 2026-12-27

## Completed in Current Codebase
- [x] **Phase 1:** Full project audit & 23-table reconciliation
- [x] **Phase 2:** Peach & Cream design tokens (`#F46A24` / `#FFE0C9` / `#FFFAF5`) + reusable component library (`Primitives.tsx`, `DesignSystem.tsx`, `ErrorBoundary.tsx`)
- [x] **Phase 3:** Customer Home (greeting, address, search bar, peach hero, horizontal category chips), `?search=` discovery, dish detail bottom sheet/modal, mobile bottom nav bar
- [x] **Phase 4:** Restaurant Kitchen Display stage tabs, order age timer, assigned rider name/vehicle badge, semantic menu tag inputs, SQL analytics, `AI Kitchen`
- [x] **Phase 5:** Rider mobile-first hub, 4-step delivery progress bar, server-side `100m` geofence, mobile bottom nav, fixed `AI Rider` navigation tool + regression test
- [x] **Phase 6:** Admin Ops Center, SQL KPIs, dispatch/outbox/Celery counts, live fleet map, `AI Copilot`
- [x] **Phase 7:** Gemini 3.8 Flash + Hinglish/English/Hindi Smart Food Buddy + hybrid semantic menu search + recommendation cards + Add to Cart
- [x] **Phase 8 & 9:** Single-use `?ticket=` WS auth, exponential backoff, live push notifications across all 4 roles, duplicate-free transactional outbox

## Next Recommended Phases (Post-Submission)
- [ ] **Phase 10:** Persistent PostgreSQL `carts` / `cart_items` & multi-address `customer_addresses`
- [ ] **Phase 11:** Refunds lifecycle (`refunds` table, Admin refund action, webhook reconciliation) & handover/delivery OTP
- [ ] **Phase 12:** Restaurant operating hours schedule + rider approval workflow + SMTP email adapter
- [ ] **Phase 13:** Playwright browser E2E suite + multi-worker `eval_300` / `medium` / `large` load benchmark + pgvector/`pg_trgm` menu search scaling
