# TOMATO LIVE

## 1. What It Is
TOMATO LIVE is a real-time food delivery, rider dispatch, and live GPS tracking platform supporting four roles: Customer, Restaurant, Rider, and Admin.  
It is built as a modular FastAPI monolith backed by PostgreSQL, Redis 7, and asynchronous Celery workers, with a React + TypeScript frontend.  
Orders enforce server-side pricing, idempotent creation, verified payment webhooks, concurrency-safe dispatch, WebSocket/SSE tracking, and tool-grounded AI support.

---

## 2. Live URLs
- **Frontend (Vercel):** https://tomato-live-fawn.vercel.app
- **Backend API (Render):** https://tomato-live-api-7anr.onrender.com
- **OpenAPI / Swagger UI:** https://tomato-live-api-7anr.onrender.com/docs
- **Readiness Probe:** https://tomato-live-api-7anr.onrender.com/ready
- **Health Check:** https://tomato-live-api-7anr.onrender.com/health

---

## 3. Tech Stack
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS (Forest Green & Warm Ivory food-commerce theme: `#075B43`, `#064332`, `#032F26`, `#F4512A`, `#FF7655`, `#FFD84D`, `#FFFDF8`, `#F7F5EE`), Framer Motion, GSAP, TanStack Query v5, Zustand, React Router, React Hook Form, Zod, Recharts, Leaflet / OpenStreetMap, Axios, Lucide React.
- **Backend:** Python 3.12 (Docker) / 3.11+ local venv, FastAPI, Pydantic v2, SQLAlchemy 2.0 async, `asyncpg`, Alembic (`0001`–`0003`), PyJWT (`HS256`), Argon2id (`argon2-cffi`), HTTPX, Pytest.
- **Data & Async:** PostgreSQL 18.3 (native host locally; managed Postgres in deployment), Redis 7 (`redis-py` async: GEO, Pub/Sub, rate limiting, WS tickets, sampling locks, Celery broker/backend), Celery + Celery Beat.
- **AI Support:** Google Gemini (`gemini-3.8-flash` default) or Groq (`llama-3.3-70b-versatile` optional) via backend-only adapters, plus a grounded local database fallback when no API key is configured.
- **DevOps:** Docker Compose (`redis` default, `full` profile for backend/worker/beat), `backend/Dockerfile`, Nginx reverse proxy config (`deploy/nginx.conf`), GitHub Actions (`.github/workflows/ci.yml`).

---

## 4. Architecture Diagram & Folder Structure

```mermaid
flowchart LR
    C["Customer / Restaurant / Rider / Admin\nReact 18 + Vite (Vercel)"] -->|REST + JWT + HttpOnly Cookie| API["FastAPI API (Render / :8000)"]
    C <-->|WebSocket ?ticket=| WS["WS Manager (/ws/*)"]
    C -.->|SSE fallback| API
    API -->|ACID + Row Locks| PG[("PostgreSQL\n23 Tables")]
    API -->|GEO / PubSub / Rate Limit / Tickets| R0[("Redis 7 DB 0")]
    API -->|dispatch_order_task.delay| R1[("Redis 7 DB 1\nCelery Broker")]
    CW["Celery Worker\n(--pool=solo on Windows)"] -->|Consume| R1
    CB["Celery Beat\n(5s / 15s / 24h)"] -->|Schedule| R1
    CW -->|Results| R2[("Redis 7 DB 2")]
    CW -->|Dispatch & Outbox| PG
    R0 -->|Pub/Sub Broadcast| WS
    API -->|Tool Calls Only| AI["Gemini / Groq /\nLocal Grounded Fallback"]
```

```text
d:\tomato_user\
├── backend\
│   ├── app\
│   │   ├── ai\          # intent parser, hybrid menu search, RBAC tools, providers
│   │   ├── api\         # auth, restaurants, orders, payments, demo, riders, support, admin, eval, health, notifications, ws
│   │   ├── core\        # config, database, redis, security, middleware, deps, exceptions, metrics
│   │   ├── models\      # SQLAlchemy entities (23 tables) & enums
│   │   ├── realtime\    # WebSocket connection manager
│   │   ├── schemas\     # Pydantic v2 request/response models
│   │   ├── services\    # auth, order, order_state_machine, payment, dispatch, location, eta, routing, outbox, tracking, surge
│   │   ├── workers\     # celery_app.py & tasks.py
│   │   └── main.py
│   ├── migrations\      # Alembic env.py & versions (0001–0003)
│   ├── tests\           # Pytest suite + conftest.py
│   ├── Dockerfile
│   ├── requirements.txt
│   └── .env.example
├── frontend\
│   ├── src\
│   │   ├── app\         # ProtectedRoute
│   │   ├── components\  # common (FoodMedia, ErrorBoundary), map, payments, ai, ui
│   │   ├── hooks\       # useOrderWebSocket, useNotificationsWebSocket
│   │   ├── layouts\     # DashboardLayout (sidebar + mobile bottom nav)
│   │   ├── pages\       # Landing, auth, customer, restaurant, rider, admin, support, developer
│   │   ├── services\    # Axios API client & React Query client
│   │   ├── store\       # Zustand auth & cart stores
│   │   └── styles\      # Tailwind global styles
│   ├── vite.config.ts
│   ├── tailwind.config.js
│   ├── package.json
│   └── .env.example
├── scripts\seed_demo.py
├── simulator\run_simulation.py
├── deploy\nginx.conf
├── .github\workflows\ci.yml
├── docker-compose.yml
├── .env.example
├── README.md
└── WALKTHROUGH.md
```

---

## 5. Order State Machine & Cancellation Rules
Defined in `backend/app/services/order_state_machine.py` (`LEGAL_TRANSITIONS` & `ALLOWED_ROLES_FOR_STATUS`):

- **Forward lifecycle:** `PLACED → ACCEPTED → READY → PICKED_UP → DELIVERED`
- **Terminal states:** `DELIVERED`, `CANCELLED`
- **Role permissions:**
  - `ACCEPTED`, `READY`: `RESTAURANT` (owner only), `ADMIN`
  - `PICKED_UP`, `DELIVERED`: `RIDER` (assigned rider only), `ADMIN`
  - `CANCELLED`: `CUSTOMER`, `RESTAURANT`, `ADMIN`
- **Guards (return HTTP `409`):**
  - Unpaid orders cannot move to `ACCEPTED` (`PAYMENT_REQUIRED`).
  - `PICKED_UP` requires an assigned rider (`NO_RIDER_ASSIGNED`).
  - `DELIVERED` by a rider enforces `DELIVERY_CONFIRM_RADIUS_METERS` (default `100m`) **before** mutating `order.status` (`OUTSIDE_DELIVERY_RADIUS`).
  - Customers can cancel only while `PLACED`.
  - Restaurants can cancel only while `PLACED` or `ACCEPTED`.
  - Admins can cancel from any non-terminal state (including `READY` and `PICKED_UP`).
  - Cancelling releases pending offers, reserved capacity, and active assignments atomically.

---

## 6. Dispatch Engine
Implemented in `backend/app/services/dispatch_service.py` and `backend/app/workers/tasks.py`:
- **Queue:** Marking an order `READY` calls `enqueue_dispatch_job()`, which enqueues `tomato.dispatch_order` to Celery (`CELERY_BROKER_URL`). The old inline asyncio fallback has been **removed**.
- **Proximity search:** Queries Redis GEO (`tomato:riders:geo`) starting at `DISPATCH_INITIAL_RADIUS_KM` (`3.0 km`), expanding by `DISPATCH_RADIUS_STEP_KM` (`3.0 km`) up to `DISPATCH_MAX_RADIUS_KM` (`15.0 km`). Falls back to a PostgreSQL online/fresh rider query if Redis GEO returns empty.
- **Offer TTL & capacity:** Reserves `1` capacity slot (`reserved_capacity_count += 1`) before creating a `PENDING` offer expiring in `OFFER_TTL_SECONDS` (`30 s`).
- **Two-order batching:** Allowed only when pickup restaurants are `≤ 1.5 km` apart and drop-offs are `≤ 3.0 km` apart.
- **Expiry cleanup:** Celery Beat runs `tomato.cleanup_stale_offers` every `5 s` to expire stale offers, release reservations, and redispatch the next untried rider up to `DISPATCH_MAX_ATTEMPTS` (`10`).
- **Offline detection:** Celery Beat runs `tomato.mark_stale_riders_offline` every `15 s`, removing riders silent for `> RIDER_OFFLINE_TIMEOUT_SECONDS` (`60 s`) from Redis GEO.
- **Outbox & retention:** `tomato.publish_outbox` runs every `5 s` (batch `100`); `tomato.cleanup_retention` runs every `24 h`.

---

## 7. API Reference, Error Format & Idempotency

| Method | Path | Role / Auth | Purpose |
|---|---|---|---|
| `GET` | `/health`, `/ready`, `/metrics` | Public | Health, PG+Redis readiness, Prometheus metrics |
| `POST` | `/api/auth/register`, `/login`, `/refresh`, `/logout` | Public / Cookie | Auth with Argon2id + rotating HttpOnly refresh cookie |
| `GET`/`PATCH` | `/api/auth/me` | Authenticated | Profile read/update |
| `POST` | `/api/auth/ws-ticket` | Authenticated | Issue 30s single-use WebSocket ticket |
| `POST` | `/api/auth/forgot-password`, `/reset-password` | Public | Token generation & password reset |
| `GET` | `/api/restaurants`, `/api/restaurants/{id}` | Public | Search/filter restaurants & menu |
| `GET`/`PATCH` | `/api/restaurants/mine` | `RESTAURANT` | Kitchen profile & open/close toggle |
| `POST`/`PATCH`/`DELETE` | `/api/restaurants/mine/categories`, `/mine/menu`, `/mine/menu/{item_id}` | `RESTAURANT` | Category & menu CRUD |
| `GET` | `/api/restaurants/mine/analytics` | `RESTAURANT` | SQL-aggregated revenue & top items |
| `POST` | `/api/orders` | `CUSTOMER` (`Idempotency-Key` req.) | Create order with server-side Decimal totals |
| `GET` | `/api/orders`, `/api/orders/{id}` | Scoped / `ADMIN` | List & view authorized orders |
| `POST` | `/api/orders/{id}/status` | Role-scoped | Order state machine transition |
| `POST`/`GET` | `/api/orders/{id}/review` | `CUSTOMER` (owner) | One-time rating on `DELIVERED` order |
| `GET` | `/api/orders/{id}/route` | Scoped / `ADMIN` | OSRM road route or labeled approximate route |
| `GET` | `/api/orders/{id}/track` | Scoped / `ADMIN` | SSE live tracking fallback |
| `POST` | `/api/payments/webhook` | `X-Signature` HMAC | Raw-body verified payment webhook |
| `POST` | `/api/payments/simulate` | Owner / `ADMIN` (dev/eval) | Local signed webhook helper |
| `GET` | `/api/demo/status` | Public | Demo capability flags |
| `POST` | `/api/demo/payments/create`, `/{id}/simulate-success`, `/{id}/simulate-failure` | Owner / `ADMIN` (`DEMO_MODE`) | Mock UPI/Card/COD payment endpoints |
| `GET` | `/api/payments/{id}` | Owner / `ADMIN` | Payment record lookup |
| `GET`/`POST` | `/api/demo/simulations`, `/{order_id}/stop` | `ADMIN` | Active demo GPS simulations |
| `GET` | `/api/riders/me` | `RIDER` | Rider profile |
| `POST` | `/api/riders/{id}/status`, `/{id}/location` | Owner / `ADMIN` | Online toggle & GPS ingestion |
| `GET` | `/api/riders/{id}/offers` | Owner / `ADMIN` | Returns `{"offers":[{"offer_id","order_id",...}]}` |
| `POST` | `/api/riders/{id}/offers/{offerId}/accept`, `/reject` | Owner / `ADMIN` | Accept / reject offer |
| `GET` | `/api/riders/{id}/available-orders` | Owner / `ADMIN` | Unassigned paid `READY` orders |
| `POST` | `/api/riders/{id}/orders/{orderId}/accept` | Owner / `ADMIN` | Direct claim ready order |
| `GET` | `/api/riders/{id}/assignments`, `/{id}/history` | Owner / `ADMIN` | Active deliveries & history |
| `GET`/`POST` | `/api/notifications`, `/{id}/read`, `/read-all` | Authenticated | Notification inbox |
| `GET` | `/api/support/health` | Public | Safe AI provider status (no keys) |
| `POST` | `/api/support/ask`, `/recommendations/search` | Authenticated | AI support & hybrid food recommendation search |
| `GET`/`DELETE` | `/api/support/conversations`, `/{id}/messages`, `/{id}` | Owner | Chat history & deletion |
| `GET`/`PATCH` | `/api/admin/metrics`, `/dispatch-overview`, `/restaurants`, `/restaurants/{id}`, `/riders`, `/users`, `/users/{id}`, `/payments`, `/audit-logs` | `ADMIN` | Admin operations center |
| `POST` | `/api/eval/actors` | `EVAL_MODE=true` | Provisions test riders, restaurants, customers |

**Standard error envelope (`backend/app/core/exceptions.py`):**
```json
{
  "error": {
    "code": "INVALID_STATE_TRANSITION",
    "message": "Cannot transition order from PLACED to PICKED_UP",
    "details": null,
    "request_id": "550e8400-e29b-41d4-a716-446655440000"
  }
}
```

**Order creation idempotency (`backend/app/services/order_service.py`):**
- `Idempotency-Key` header is required (minimum 4 chars; else `400`).
- Same `(scope, key)` + same request hash replays the stored `response_body` (`200`, `X-Idempotency-Replayed: true`).
- Same `(scope, key)` + different payload hash returns `409 IDEMPOTENCY_CONFLICT`.
- Concurrent duplicates race on the unique constraint `(scope, key)` and replay the winner.

---

## 8. WebSocket Channels & SSE
Defined in `backend/app/api/ws.py` and `backend/app/api/orders.py`:
- **Channels:**
  - `WS /ws/orders/{order_id}/track` — order customer, restaurant owner, assigned rider, or admin
  - `WS /ws/notifications` — authenticated user's own notifications
  - `WS /ws/admin/live` — `ADMIN` only
  - `GET /api/orders/{order_id}/track` — SSE fallback (`text/event-stream`, sends initial snapshot + Redis Pub/Sub events + heartbeats)
- **Actual authentication method:** Single-use 30-second ticket preferred (`?ticket=<ticket>` issued by `POST /api/auth/ws-ticket`, consumed atomically via Redis `GETDEL`). For compatibility, `?token=<jwt>` and `Authorization: Bearer <jwt>` headers are also accepted.
- **Example:**
  ```text
  1. POST /api/auth/ws-ticket   (Header: Authorization: Bearer <access_jwt>)
     -> { "ticket": "<one_time_ticket>", "expires_in": 30 }
  2. Connect: wss://tomato-live-api-7anr.onrender.com/ws/orders/<order_id>/track?ticket=<one_time_ticket>
  ```
- Both WS and SSE send an immediate current snapshot on connect/reconnect.

---

## 9. Payments Webhook & Mock Payment Provider
- **Webhook endpoint:** `POST /api/payments/webhook` (`backend/app/api/payments.py`, `backend/app/services/payment_service.py`, `backend/app/core/security.py`).
- **Header:** `X-Signature: t=<unix_seconds>,v1=<hex_hmac_sha256>`
- **Signature formula:** `HMAC-SHA256(PAYMENT_WEBHOOK_SECRET, "<t>.<raw_request_body_bytes>")` verified with `hmac.compare_digest` over the raw body; rejects skew `> WEBHOOK_TOLERANCE_SECONDS` (`300 s`); enforces unique `WebhookEvent.event_id` and exact `Decimal` amount match against `order.total`.
- **Example payload:**
  ```json
  {
    "id": "evt_123456",
    "type": "payment.succeeded",
    "data": { "order_id": "<uuid>", "amount": "420.00" }
  }
  ```
- **Mock / Demo Payment Provider (Challenge Only):**
  - Endpoints under `/api/demo/payments/*` simulate UPI, Card, and COD (no real money).
  - Requires login, enforces order ownership, reads authoritative `order.total` from PostgreSQL, rejects cancelled orders, and calls the exact same `apply_payment_succeeded()` handler as the signed webhook.
  - **Production flag:** In `APP_ENV=production`, demo payment is rejected unless `ALLOW_DEMO_PAYMENT_IN_PRODUCTION=true` (along with `DEMO_MODE=true` and `DEMO_PAYMENT_ENABLED=true`). `DEMO_AUTO_ACCEPT_RESTAURANT`, `DEMO_RIDER_SIMULATION`, and `DEMO_AUTO_COMPLETE_DELIVERY` remain **always rejected** in production.

---

## 10. AI Support & Delay Reason Values
- Endpoint: `POST /api/support/ask` (`backend/app/api/support.py`, `backend/app/ai/tools.py`, `backend/app/ai/providers.py`).
- Uses strict RBAC-scoped tool calls only (no raw SQL execution). Works without an external LLM key via grounded local fallback.
- **Actual `DelayReason` enum values in code (`backend/app/models/enums.py`):**
  `NONE`, `RESTAURANT_PREPARATION_DELAY`, `RIDER_UNAVAILABLE`, `RIDER_ASSIGNMENT_DELAY`, `TRAFFIC_OR_ROUTE_DELAY`, `CUSTOMER_LOCATION_ISSUE`, `PAYMENT_DELAY`, `UNKNOWN` (plus `"RIDER_GPS_STALE"` returned by `tool_classify_delivery_delay` when `last_seen_at > 60s`).

---

## 11. Security Measures Actually Present
- Argon2id password hashing (`time_cost=2, memory_cost=65536, parallelism=2`).
- Short-lived access JWTs (`HS256`, 15 min) stored in browser memory + rotating, SHA-256-hashed, revocable HttpOnly refresh cookies with reuse detection.
- Public registration strictly restricted to `CUSTOMER`, `RESTAURANT`, `RIDER` (cannot create `ADMIN`).
- Required env vars fail fast at startup if missing; `validate_production_safety()` rejects placeholders, weak/matching JWT secrets, wildcard CORS, `DEBUG=true`, `COOKIE_SECURE=false`, unauthorized `EVAL_MODE`, and unauthorized demo flags in production.
- `2 MB` request body size limit (`MAX_REQUEST_BODY_BYTES`), strict Pydantic bounds, server-side `Decimal` pricing.
- Security headers (`X-Request-ID`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, HSTS in production).
- Single-use Redis WebSocket tickets (`GETDEL`).
- Redis fixed-window rate limits on `login`, `register`, `POST /api/orders` (per user), `POST /api/riders/{id}/location` (per rider), and `POST /api/support/ask` (per user).
- Object-level authorization on orders, offers, location, SSE, WS, payments, reviews, and support conversations.
- Sanitized error envelope (no stack traces returned to clients).

---

## 12. Local Setup (Windows PowerShell)
```powershell
# 1. Start Redis 7 via Docker (PostgreSQL 18.3 runs natively on host localhost:5432)
cd d:\tomato_user
docker compose up -d redis

# 2. Configure env files (never commit real .env files)
# Copy .env.example -> .env and fill real local DB URL, generated JWT secrets, etc.
# Generate two distinct JWT secrets:
python -c "import secrets; print(secrets.token_hex(32))"

# 3. Backend migrations + demo seed (SEED_DEMO_PASSWORD required, min 8 chars)
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
$env:SEED_DEMO_PASSWORD="<choose-local-password>"
python ..\scripts\seed_demo.py

# 4. Terminal A — FastAPI API
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 5. Terminal B — Celery Worker (Windows requires --pool=solo)
celery -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo

# 6. Terminal C — Celery Beat
celery -A app.workers.celery_app:celery_app beat --loglevel=info

# 7. Terminal D — Frontend
cd d:\tomato_user\frontend
npm install
npm run dev
```

---

## 13. Environment Variables (Names Only)

| Scope | Variable Names |
|---|---|
| **Backend required (no code default)** | `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `JWT_SECRET_KEY`, `JWT_REFRESH_SECRET_KEY`, `PAYMENT_WEBHOOK_SECRET`, `FRONTEND_URL`, `CORS_ORIGINS`, `OSRM_BASE_URL` |
| **Backend core / pool / auth** | `APP_ENV`, `APP_NAME`, `DEBUG`, `LOG_LEVEL`, `DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`, `DATABASE_POOL_TIMEOUT`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `REFRESH_TOKEN_EXPIRE_DAYS`, `COOKIE_SECURE`, `COOKIE_SAMESITE`, `COOKIE_DOMAIN`, `MAX_REQUEST_BODY_BYTES`, `WEBHOOK_TOLERANCE_SECONDS`, `EXPOSE_DEV_RESET_TOKEN` |
| **AI (backend-only; keys may be blank)** | `AI_PROVIDER`, `AI_ENABLED`, `AI_FALLBACK_ENABLED`, `AI_REQUEST_TIMEOUT`, `AI_MAX_RETRIES`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL` |
| **Dispatch / GPS / outbox / retention** | `RIDER_OFFLINE_TIMEOUT_SECONDS`, `OFFER_TTL_SECONDS`, `DISPATCH_INITIAL_RADIUS_KM`, `DISPATCH_MAX_RADIUS_KM`, `DISPATCH_RADIUS_STEP_KM`, `DISPATCH_MAX_ATTEMPTS`, `ALLOW_DIRECT_RIDER_CLAIM`, `ALLOW_DIRECT_RIDER_CLAIM_WITH_ACTIVE_OFFER`, `DELIVERY_CONFIRM_RADIUS_METERS`, `AVG_RIDER_SPEED_KMH`, `LOCATION_DB_SAMPLE_SECONDS`, `MAX_RIDER_JUMP_SPEED_KMH`, `OUTBOX_PUBLISH_BATCH_SIZE`, `RIDER_LOCATION_RETENTION_DAYS`, `IDEMPOTENCY_RETENTION_DAYS`, `REFRESH_TOKEN_RETENTION_DAYS` |
| **Rate limits** | `RATE_LIMIT_AUTH_PER_MIN`, `RATE_LIMIT_ORDER_PER_MIN`, `RATE_LIMIT_LOCATION_PER_MIN`, `RATE_LIMIT_AI_PER_MIN` |
| **Eval & demo flags** | `EVAL_MODE`, `ALLOW_EVAL_IN_PRODUCTION`, `DEMO_MODE`, `DEMO_PAYMENT_ENABLED`, `ALLOW_DEMO_PAYMENT_IN_PRODUCTION`, `DEMO_AUTO_ACCEPT_RESTAURANT`, `DEMO_AUTO_READY_AFTER_SECONDS`, `DEMO_RIDER_SIMULATION`, `DEMO_AUTO_COMPLETE_DELIVERY`, `DEMO_DRIVE_STEP_SECONDS`, `DEMO_GPS_INTERVAL_SECONDS`, `DEMO_RIDER_SPEED_KMH`, `DEMO_ROUTE_PROVIDER` |
| **Docker / scripts / tests** | `DOCKER_DATABASE_URL`, `DOCKER_REDIS_URL`, `DOCKER_CELERY_BROKER_URL`, `DOCKER_CELERY_RESULT_BACKEND`, `REDIS_PORT`, `BACKEND_PORT`, `SEED_DEMO_PASSWORD`, `SIMULATOR_BASE_URL`, `TEST_DATABASE_URL` |
| **Frontend (`VITE_*` only, no secrets)** | `VITE_API_BASE_URL`, `VITE_WS_BASE_URL`, `VITE_DEV_PROXY_TARGET` |

---

## 14. Deployment (Render & Vercel)
- **Backend / Worker / Beat (Render):** `backend/Dockerfile` (`python:3.12-slim`, port `8000`) runs `uvicorn app.main:app --host 0.0.0.0 --port 8000`. Configure Managed PostgreSQL (`postgresql+asyncpg://...`), Redis/Key Value (`/0`, `/1`, `/2`), `APP_ENV=production`, `DEBUG=false`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=none`, and `FRONTEND_URL`/`CORS_ORIGINS` set to `https://tomato-live-fawn.vercel.app`. Run `alembic upgrade head` on release. Run Celery worker and Celery Beat as separate always-on services.
- **Frontend (Vercel):** Set `VITE_API_BASE_URL=https://tomato-live-api-7anr.onrender.com` and `VITE_WS_BASE_URL=wss://tomato-live-api-7anr.onrender.com`. Build command `npm run build`, output `dist`.

---

## 15. Demo Account Emails (No Passwords)
Created by `scripts/seed_demo.py` using `SEED_DEMO_PASSWORD`:
- **Admin:** `admin@tomatolive.dev`
- **Customer:** `customer@tomatolive.dev`
- **Restaurants:** `kitchen.saffron@tomatolive.dev`, `kitchen.tomato@tomatolive.dev`, `kitchen.wabi@tomatolive.dev`, `kitchen.smash@tomatolive.dev`
- **Riders:** `rider.rahul@tomatolive.dev`, `rider1@tomatolive.dev`, `rider2@tomatolive.dev`, `rider3@tomatolive.dev`, `rider4@tomatolive.dev`, `rider5@tomatolive.dev`

---

## 16. Tests & Load Simulator Commands
```powershell
# Backend tests (defaults to isolated in-memory SQLite; TEST_DATABASE_URL must differ from DATABASE_URL)
cd d:\tomato_user\backend
.\.venv\Scripts\Activate.ps1
pytest -v

# Frontend checks
cd d:\tomato_user\frontend
npm run typecheck
npm run build

# Load simulator (requires running backend, Celery worker, beat & PAYMENT_WEBHOOK_SECRET)
cd d:\tomato_user
$env:PAYMENT_WEBHOOK_SECRET="<secret>"
python simulator/run_simulation.py --profile eval_300 --base-url http://localhost:8000
```

**Recorded load report on disk (`simulator/reports/sim_eval_300_1798351786.json`, `2026-12-27T06:09:46Z`):**
- `100` riders, `20` restaurants, `300` orders, `120s` window (`elapsed: 136.77s`)
- `orders_created: 300`, `orders_paid: 300`, `orders_ready: 300`, `total_requests: 5030`, `failed_requests: 0`, `throughput_rps: 36.78`, `p50_ms: 2957.59`, `p95_ms: 5295.59`, `p99_ms: 6004.08`
- `offers_created_observed: 0`, `orders_assigned: 0`, `orders_delivered: 0` *(no Celery worker was consuming DB 1 during that run).*
- **Celery-active `eval_300` benchmark:** *not yet measured.*

---

## 17. Known Limitations & Challenge-Rule Caveats (Honest)
1. **Dispatch inside HTTP request:** `POST /api/riders/{id}/offers/{offerId}/reject` (`backend/app/api/riders.py:217-224`) currently calls `await dispatch_next_rider_for_order(db, order_id)` directly instead of enqueueing a Celery job.
2. **Inconsistent lock order across paths:** `accept_rider_offer` locks `Offer → Order → Rider`, `claim_ready_order` locks `Order → Rider → Offers`, and `transition_order_status(CANCELLED)` locks `Order → Offers → Rider`.
3. **No backoff retry when no rider is free:** `dispatch_next_rider_for_order` marks `RIDER_UNAVAILABLE` and returns `None` without scheduling a Celery Beat retry sweep.
4. **No radius/freshness filter on manual claim:** `GET /api/riders/{id}/available-orders` and `claim_ready_order` do not currently restrict distance or `last_seen_at` freshness.
5. **Readiness & metrics gaps:** `/ready` checks PostgreSQL & Redis only (no Celery worker/beat heartbeat or queue depth yet).
6. **Forgot password:** `POST /api/auth/forgot-password` currently lacks a `rate_limit(...)` dependency and does not yet deliver email over SMTP.
7. **Menu category ownership:** `create_menu_item()` does not verify `payload.category_id` belongs to the caller's restaurant.
8. **Late accept behaviour:** `accept_rider_offer()` returns `409 OFFER_EXPIRED` and never assigns, and marks the offer `EXPIRED` + releases its reservation once.
9. **Other missing product features:** No DB-persisted carts/addresses table, no refunds ledger, no handover OTP, no Playwright E2E test run verified here.
