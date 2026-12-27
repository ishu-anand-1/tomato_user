# TOMATO LIVE — Security & Performance Audit

**Audit Date:** 2026-12-27  
**Note:** Zero secrets, passwords, JWT keys, or personal data are exposed in this report.

---

## 1. Security Audit Matrix

| Area | Implementation | Status | Finding / Recommendation |
|---|---|---|---|
| **Password Hashing** | Argon2id (`argon2-cffi`) via `security.py` | STRONG | Good default |
| **JWT & Token Storage** | Short-lived access token in JS memory (`api.ts`), refresh token in HttpOnly cookie, hashed in `refresh_tokens` with rotation | STRONG | Refresh token never in `localStorage` |
| **WebSocket Auth** | `ws_track_order` accepts single-use `?ticket=` OR `?token=` | **PARTIAL** | `frontend/src/services/api.ts:21-27` still passes `?token=<jwt>` in WS query string (logged by proxies/access logs). Wire `POST /api/auth/ws-ticket` on frontend! Also add `?ticket=` support to `/ws/notifications` & `/ws/admin/live` |
| **RBAC & Data Isolation** | `require_roles`, `check_order_access`, `execute_tool` role sets | STRONG | Cross-customer order/chat isolation verified by pytest |
| **100m Delivery Geofence** | Checked in `RiderDashboardPage.tsx` + `riders.py:380` | **P1 GAP** | `order_state_machine.py` does NOT verify `<= 100m` server-side on `DELIVERED` transition — direct API calls bypass geofence! |
| **Webhook Security** | Constant-time HMAC-SHA256 over `t.<raw_body>`, timestamp tolerance (`300s`), replay table `webhook_events`, `Decimal` exact match | STRONG | Verified by `test_orders_and_webhooks.py` & `test_challenge_compliance.py` |
| **AI Key & Prompt Safety** | Backend-only `GEMINI_API_KEY`; sanitized error codes; zero SQL/shell/Python tools; server-side RBAC on every tool | STRONG | No `VITE_GEMINI_API_KEY` anywhere in `frontend/` |
| **Rate Limiting** | Redis-backed sliding limits keyed by `rider_id` (location) and `user_id` (orders, AI) | STRONG | Fixed earlier `429` NAT/localhost collision |
| **Production Fail-Closed** | `validate_production_safety()` rejects default JWT secrets, empty webhook secret, `DEBUG`, `EVAL_MODE`, `DEMO_MODE`, `COOKIE_SECURE=false`, wildcard CORS | STRONG | Verified by `test_production_config_rejects_unsafe_defaults` |
| **Public Dev Hooks** | `POST /api/eval/actors` (`EVAL_MODE`), `/api/demo/payments/*` (`DEMO_MODE`), reset token (`EXPOSE_DEV_RESET_TOKEN=false`) | STRONG | Properly gated |
| **SQL Injection / XSS** | Parameterized SQLAlchemy 2 ORM queries; React escapes JSX text (`renderFormattedText` splits bold/italic safely without `dangerouslySetInnerHTML`) | STRONG | No raw SQL string concatenation found |
| **Admin Docs Surface** | `API Docs` removed from all 4 role dashboards (`DashboardLayout.tsx`) & `LandingPage.tsx`; backend `/docs` kept intact | DONE | Matches requirement |

---

## 2. Testing Evidence (Actual Recorded Runs — Zero Fabricated Numbers)

### Latest Run Reported by User (2026-12-27 08:55 IST)
- `alembic upgrade head` (`0002_enterprise_upgrades → 0003_food_recommendation_fields`): **SUCCEEDED**
- `npm run typecheck` (`tsc --noEmit`): **0 errors**
- `npm run build` (`vite build`): **BUILT in 16.49s** *(note: `ErrorBoundary.tsx` relative import fix applied afterwards at `09:04`)*
- `pytest`: **28 / 33 PASSED, 5 FAILED**
  - Failed then **patched** (awaiting re-run):
    1. `test_offer_accept_idempotent_retry_and_exact_offers_shape` (`dispatch_service.py:586` `NameError`)
    2. `test_double_assignment_prevented_and_capacity_enforced` (same `dispatch_service.py:586` `NameError`)
    3. `test_all_12_customer_food_intents_local_parser` (`food_intent.py` `veg[eta]rian` substring bug)
    4. `test_readiness_ws_ticket_and_ai_grounding` (`providers.py` lowercase `"placed"`)
    5. `test_ai_support_hinglish_hindi_and_general_queries` (`test_ai_support.py` outdated assertion `"general"` vs `"food_recommendation"`)

### Newly Uncovered Bug (Not Yet Caught by Existing Tests!)
- **`backend/app/ai/role_tools.py:433` — `tool_get_navigation_details` calls `estimate_travel_minutes(dist_km)`**
  - `eta_service.py:28` signature is `estimate_travel_minutes(lat1, lng1, lat2, lng2) -> tuple[float, int]`.
  - **Impact:** Guaranteed `TypeError` whenever a Rider with an active delivery asks the AI Rider Assistant for navigation details! (Not covered by `test_rider_assistant_and_rbac_blocking` because that test had no active delivery.)

---

## 3. Performance & Scalability Analysis

### Previously Executed Load Simulator Reports (`simulator/reports/`)
| Profile | Actors / Scope | Result | Throughput | Latency (p50 / p95 / p99) | Invariants |
|---|---|---|---|---|---|
| `smoke` | 10 / 10 / 10 | `10/10` orders (`70/70` OK) | `14.02 rps` | `280.5ms` / `549.47ms` / `967.8ms` | `0` double / `0` capacity violations |
| `small` (Run 1) | 100 / 100 / 100 | `100/100` orders (`700/700` OK) | `30.16 rps` | `631.67ms` / `974.26ms` / `1352.37ms` | `0` double / `0` capacity violations |
| `small` (Run 2) | 100 / 100 / 100 | `100/100` orders (`700/700` OK) | `22.72 rps` | `847.66ms` / `1287.43ms` / `1992.06ms` | `0` double / `0` capacity violations |
| `gps_stress` | 1,000 riders (15s) | `1,324/1,324` pings OK | `36.27 rps` | `2324.12ms` / `2940.73ms` / `3700.25ms` | Single-worker uvicorn saturated CPU |

*(Profiles `medium`, `large`, `burst`, and `eval_300` were NOT executed in recorded outputs.)*

### Key Bottlenecks Identified
1. **Single-worker Windows Uvicorn:** GPS stress p95 reached `2.94s` on 1 worker; horizontal workers (`--workers 4` behind Nginx) + DB pool tuning required for 1,000+ concurrent riders.
2. **Polling Amplification:** Restaurant (6s), Rider (3–4s), Admin (5–12s), and Layout Notifs (15s) poll REST endpoints instead of reusing WebSockets (`/ws/notifications`, `/ws/admin/live`).
3. **Hybrid Food Search Scans Approved Menu Rows:** `food_search.py` loads approved available `MenuItem` + `Restaurant` rows into Python for concept/fuzzy scoring — fast for hundreds/low thousands of items, but will need PostgreSQL `tsvector` GIN index + `pg_trgm` or `pgvector` beyond ~20,000 menu items.
4. **Synchronous Dispatch Inline Fallback:** `DISPATCH_WORKER_INLINE_FALLBACK=true` helps local single-process demos but can spike `POST /api/orders/{id}/status` latency under load if Celery stops.
5. **Ephemeral Redis Pub/Sub for Non-Payment Events:** `rider.assigned` and `ORDER_READY` aren't queued via `outbox_events` yet (only `payment.succeeded` uses the durable outbox).
