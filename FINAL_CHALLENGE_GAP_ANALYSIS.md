# TOMATO LIVE — Final Challenge Gap Analysis (`FINAL_CHALLENGE_GAP_ANALYSIS.md`)

> **Date:** 2026-12-26
> **Evaluation Priority:** Exact challenge API contracts, concurrency invariants, **100 riders / 300 orders / 2 minutes** evaluation scenario, GPS throughput optimization, payment/auth/AI correctness, and public-repo readiness.
> **Environment Note:** Shell execution (`run_command`) is blocked (`Access is denied.`). Statuses reflect verified prior runs by the repository owner vs current source inspection.

---

## 1. Mandatory API Contract & Requirement Matrix

| # | Requirement / Endpoint | Existing Files | Status | Gap / Fix Required | Automated Test |
|---|---|---|---|---|---|
| 2.1 | `POST /api/orders` (`Idempotency-Key`, Decimal total, `id`, `status`, `total`) | `api/orders.py`, `services/order_service.py` | **VERIFIED** (`pytest`, `smoke`, `small`) | None — exact contract preserved. | `test_order_idempotency_and_fsm_gates` |
| 2.2 | `POST /api/orders/{id}/status` (Strict FSM, `409`, paid-only accept) | `api/orders.py`, `services/order_state_machine.py` | **VERIFIED** (`pytest`) | Add cancelled-order webhook safety check? Handled cleanly in `payment_service.py`. | `test_order_idempotency_and_fsm_gates` |
| 2.3 | `POST /api/riders/{id}/location` (JWT, ownership, monotonic, jump guard, Redis GEO, 60s offline) | `api/riders.py`, `services/location_service.py` | **VERIFIED** (`pytest`, `gps_stress`) | **Perf Gap:** Idle riders still ran `SELECT Order` + `SELECT RiderLocation` every ping (36.27 req/s single worker). Skip `SELECT Order` when `active_orders_count == 0` and track last PG sample in Redis. | `test_stale_gps_and_impossible_jump_rejected`, `gps_stress` |
| 2.4 | `POST /api/riders/{id}/offers/{offerId}/accept` (Atomic, 30s TTL, capacity, idempotent retry) | `api/riders.py`, `services/dispatch_service.py` | **PARTIAL** | **Real Gap:** Retrying `accept` on an already-`ACCEPTED` offer by the **same rider** returned `409 OFFER_NOT_PENDING` instead of idempotent `200 OK`. Fix to return existing assignment idempotently for same rider. | `test_offer_accept_idempotent_retry` |
| 2.5 | `GET /api/orders/{id}` (accurate status, total, payment, rider, timeline, RBAC) | `api/orders.py`, `services/order_service.py` | **VERIFIED** (`pytest`, `smoke`, `small`) | None — exact contract & RBAC enforced. | `test_challenge_compliance.py` |
| 2.6 | `GET /api/orders/{id}/track` (SSE) & `WS /ws/orders/{id}/track` | `api/orders.py`, `api/ws.py`, `services/tracking_service.py` | **IMPLEMENTED** | **Security Gap:** Only `?token=<jwt>` query param supported (can leak in proxy logs). Add `POST /api/auth/ws-ticket` (30s single-use Redis ticket) while keeping `?token=<jwt>` backwards-compatible. | `test_ws_ticket_issuance_and_consumption` |
| 2.7 | `POST /api/eval/actors` (exact request/response shape, `EVAL_MODE` flag) | `api/eval.py`, `schemas/eval.py` | **VERIFIED** (`pytest`, `smoke`, `small`, `gps_stress`) | None — supports up to 2,000 riders/customers & 1,000 restaurants. | `test_eval_actors_counts_and_ai_isolation` |
| 2.8 | `GET /api/riders/{id}/offers` (`{"offers": [{"offer_id", "order_id"}]}`) | `api/riders.py`, `schemas/rider.py` | **VERIFIED** (`pytest`) | None — strict rider ownership enforced. | `test_dispatch_and_ai.py` |
| 2.9 | `POST /api/payments/webhook` (raw-body HMAC-SHA256, replay, Decimal amount, `whsec_aiopen_r2_test`) | `api/payments.py`, `services/payment_service.py` | **VERIFIED** (`pytest`, `smoke`, `small`) | Add regression tests for missing signature, wrong amount (`400`), wrong order (`404`), concurrent replay. | `test_payment_webhook_edge_cases` |
| 2.10 | `POST /api/support/ask` (tool-grounded, RBAC, no invented facts) | `api/support.py`, `ai/tools.py`, `ai/providers.py` | **VERIFIED** (`pytest`) | Add tests covering status/ETA/location/payment/insufficient-evidence delay responses. | `test_ai_support_grounded_answers` |
| 3.4 | Direct rider claim governance | `api/riders.py`, `services/dispatch_service.py` | **PARTIAL** | Add `ALLOW_DIRECT_RIDER_CLAIM_WITH_ACTIVE_OFFER` flag + `audit_logs` entry on every direct claim so fairness mode can be strictly enforced. | `test_direct_claim_and_post_delivery_review` |
| 4.0 | **Exact Evaluation Scenario: 100 riders, 300 orders in 2 minutes** | `simulator/run_simulation.py` | **MISSING** | Add `--profile eval_300` using real signed HMAC webhooks, real async dispatch queue, real `GET /offers` → `POST /offers/{id}/accept`, and concurrent 5s rider GPS pings. | Local simulator run |
| 12.0 | Readiness probe (`GET /ready`) | `api/health.py` | **MISSING** | Only `GET /health` existed (always returned `200`). Add `GET /ready` returning `503` when PG or Redis is down. | `test_readiness_endpoint` |
| 12.0 | `.env.example` & public repo hygiene | `.env.example`, `.gitignore` | **PARTIAL** | Document latest config flags in `.env.example` without any real secrets. | Static review |

---

## 2. Prioritized Fixes Executed Next

1. **Idempotent rider offer acceptance retry** (`services/dispatch_service.py`).
2. **Short-lived single-use WebSocket ticket** (`POST /api/auth/ws-ticket` in `api/auth.py` + `api/ws.py` + `core/redis.py`).
3. **Location ingestion fast-path** (`services/location_service.py`): skip `SELECT Order` when `active_orders_count == 0`, cache DB sample window timestamp in Redis.
4. **Readiness probe `GET /ready`** (`api/health.py`).
5. **Direct-claim fairness flag + audit trail** (`core/config.py`, `services/dispatch_service.py`).
6. **Exact `eval_300` challenge scenario in `simulator/run_simulation.py`** (100 riders, 300 orders, 120s target, real async queue + offer polling + 5s GPS pings + full required metrics).
7. **Comprehensive regression suite** (`backend/tests/test_challenge_compliance.py`).
8. **Public-repo `.env.example` hygiene & `FINAL_CHALLENGE_COMPLIANCE_REPORT.md`**.
