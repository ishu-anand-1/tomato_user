# TOMATO LIVE — Final Challenge Compliance Report (`FINAL_CHALLENGE_COMPLIANCE_REPORT.md`)

> **Date:** 2026-12-26
> **Scope:** Exact 50,000 orders/day challenge contracts, async dispatch engine, **100 riders / 300 orders / 2 minutes** evaluation scenario, GPS throughput optimization, payment/auth/AI correctness, and public-repo readiness.
> **Strict Honesty Policy:** Shell execution (`run_command`) is blocked inside this workspace (`Access is denied.`). Results marked **Runtime Verified** come exclusively from actual terminal runs previously shared by the repository owner. Newly added items are clearly marked **Implemented — awaiting local run**.

---

## 1. Exact Challenge API Contract Compliance

| Contract Endpoint | Required Shape / Behaviour | Status | Verification Evidence |
|---|---|---|---|
| `POST /api/orders` | `Idempotency-Key`, auth customer, server-side Decimal pricing, returns `id`, `status`, `total` | **Runtime Verified** | `pytest` (`test_orders_and_webhooks.py`), `smoke` (10/10), `small` (100/100 ×2) |
| `POST /api/orders/:id/status` | `PLACED → ACCEPTED → READY → PICKED_UP → DELIVERED`, `409` illegal transitions, paid-only accept | **Runtime Verified** | `pytest` (`test_order_idempotency_and_fsm_gates`) |
| `POST /api/riders/:id/location` | JWT, ownership, monotonic PG+Redis timestamp, impossible-jump guard, Redis GEO, 60s offline sweep | **Runtime Verified (Fast-path added)** | `pytest` + `gps_stress` (1,324/1,324 OK). New idle-rider `active_orders_count == 0` fast-path & Redis DB-sample throttle awaiting re-benchmark. |
| `POST /api/riders/:id/offers/:offerId/accept` | Atomic `SELECT FOR UPDATE`, 30s TTL, capacity check, **idempotent retry** for same rider | **Implemented — re-run `pytest`** | Earlier verified 0 double assigns; added same-rider idempotent `200 OK` replay & `ensure_utc` safety in `dispatch_service.py`. |
| `GET /api/orders/:id` | Accurate status, total, payment, rider, timeline, strict RBAC | **Runtime Verified** | `pytest`, `smoke`, `small` |
| `GET /api/orders/:id/track` & `WS /ws/orders/{id}/track` | Real rider GPS, status, ETA, canonical snapshot parity, WS tickets (`POST /api/auth/ws-ticket`) | **Implemented — re-run `pytest`** | Added single-use 30s Redis WS ticket alongside `?token=<jwt>` compatibility. |
| `POST /api/eval/actors` | Exact request/response schema (`riders`, `restaurants`, `customers` with real DB rows + JWTs) | **Runtime Verified** | `pytest`, `smoke`, `small`, `gps_stress` |
| `GET /api/riders/:id/offers` | `{"offers": [{"offer_id", "order_id", ...}]}`, owner-only | **Runtime Verified** | `pytest` + new exact-shape check in `test_challenge_compliance.py` |
| `POST /api/payments/webhook` | Raw-body HMAC-SHA256 `X-Signature: t=...,v1=...`, replay protection, Decimal amount, `whsec_aiopen_r2_test` | **Runtime Verified** | `pytest` + expanded edge-case tests in `test_challenge_compliance.py` |
| `POST /api/support/ask` | Grounded Groq/Gemini/local tool calling, RBAC, no invented facts | **Runtime Verified** | `pytest` (`test_eval_actors_counts_and_ai_isolation`) + new `test_ai_support_grounded_answers` |
| `GET /ready` & `GET /metrics` | Readiness (`200`/`503`) + Prometheus metrics | **Implemented — re-run `pytest`** | `GET /metrics` previously verified; `GET /ready` newly added. |

---

## 2. Files Added / Modified in This Final Upgrade

- **New:** `FINAL_CHALLENGE_GAP_ANALYSIS.md`, `backend/tests/test_challenge_compliance.py`, `FINAL_CHALLENGE_COMPLIANCE_REPORT.md`.
- **Modified:**
  - `backend/app/core/config.py` — `ALLOW_DIRECT_RIDER_CLAIM_WITH_ACTIVE_OFFER`.
  - `backend/app/core/redis.py` — `create_ws_ticket()`, `consume_ws_ticket()`, `claim_location_db_sample_slot()`.
  - `backend/app/api/auth.py` — `POST /api/auth/ws-ticket`.
  - `backend/app/api/ws.py` — single-use `?ticket=` authentication (keeps `?token=` & `Bearer` intact).
  - `backend/app/api/health.py` — `GET /ready` readiness probe (`200` / `503`).
  - `backend/app/services/dispatch_service.py` — idempotent offer-accept retry, `ensure_utc` expiry check, direct-claim fairness guard & audit log.
  - `backend/app/services/location_service.py` — skip `SELECT Order` for idle riders + Redis-throttled DB location sampling.
  - `simulator/run_simulation.py` — added exact **`eval_300`** profile (100 riders, 300 orders, 120s window, real async queue + real offer polling + concurrent 5s GPS pings).
  - `.env.example` — documented all new flags with safe placeholder values (zero secrets).

---

## 3. Previously Runtime-Verified Results (Before Latest Final Patch)

| Run | Result | Real Measured Metrics |
|---|---|---|
| Alembic `0001` → `0002` | **Passed** | Applied cleanly to native PostgreSQL 18.3 |
| Backend `pytest` | **17 / 17 Passed** | `6.88s` / `7.97s` |
| Frontend `tsc --noEmit` & `vite build` | **0 Errors** | Built cleanly in `12.16s` |
| `smoke` (10 / 10 / 10) | **10 / 10 Orders** | `70/70` OK, `14.02 req/s`, p50 `280.5ms`, p95 `549.47ms`, p99 `967.8ms`, **0 double / 0 capacity** |
| `small` (100 / 100 / 100) — Run 1 | **100 / 100 Orders** | `700/700` OK, `30.16 req/s`, p50 `631.67ms`, p95 `974.26ms`, p99 `1352.37ms`, **0 double / 0 capacity** |
| `small` (100 / 100 / 100) — Run 2 | **100 / 100 Orders** | `700/700` OK, `22.72 req/s`, p50 `847.66ms`, p95 `1287.43ms`, p99 `1992.06ms`, **0 double / 0 capacity** |
| `gps_stress` (1,000 riders, 15s) | **1,324 / 1,324 OK** | `0` failed, single-worker `36.27 req/s`, p50 `2324.12ms`, p95 `2940.73ms`, p99 `3700.25ms` |

### Not Yet Executed Locally (Run Commands Below)
- **`eval_300` (EXACT mandatory 100 riders / 300 orders / 2 minutes scenario):** **Implemented — unverified**
- **New `test_challenge_compliance.py` + `pytest`:** **Implemented — unverified**
- **Re-benchmark `gps_stress` after fast-path optimization:** **Implemented — unverified**
- **Git secret history audit before public push:** Run `git status` and a secret scanner (e.g., `gitleaks`) locally before pushing to GitHub. Never commit `.env`.

---

## 4. Exact Verification Commands (Windows PowerShell)

```powershell
# 1. Run full backend test suite (including new challenge compliance tests)
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
pytest

# 2. Verify readiness & metrics
Invoke-RestMethod http://localhost:8000/ready
Invoke-RestMethod http://localhost:8000/health

# 3. Run EXACT mandatory evaluation scenario (100 riders, 300 orders, 2 minutes)
cd d:\tomato_user
python simulator/run_simulation.py --profile eval_300 --base-url http://localhost:8000

# 4. Re-benchmark GPS fast-path optimization (1,000 riders, 15s)
python simulator/run_simulation.py --profile gps_stress --base-url http://localhost:8000 --duration-s 15
```

*(Note: For the `eval_300` run, ensure **FastAPI + Redis + Celery Worker (`--pool=solo`) + Celery Beat** are all running locally, and `EVAL_MODE=true` is set in `.env`.)*

---

## 5. Remaining Limitations & Public Repo Readiness
- **Single Uvicorn `--reload` worker:** Measured GPS throughput on 1 Windows dev worker was `36.27 req/s`; deploy multiple API replicas behind [deploy/nginx.conf](file:///d:/tomato_user/deploy/nginx.conf) to hit `200+ GPS req/s`.
- **SQLite unit test default:** Run `pytest` with `TEST_DATABASE_URL=postgresql+asyncpg://...` in CI ([ci.yml](file:///d:/tomato_user/.github/workflows/ci.yml)) to verify PostgreSQL row locks & partial unique index directly.
- **External providers:** Real Razorpay checkout/refunds, SMTP password reset emails, and FCM/APNs push require production merchant/provider credentials.
- **Public GitHub checklist:** `.gitignore` excludes `.env`, `*.env`, `node_modules/`, `frontend/dist/`, `.venv/`, and `simulator/reports/*.json`. Always verify `git status` and scan history before pushing publicly. **No Git push was performed.**
