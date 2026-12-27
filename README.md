# TOMATO LIVE

Production-style real-time food delivery dispatch, live GPS tracking, signed payment webhooks, transactional outbox, and **Gemini-powered smart food recommendation & AI support** platform built with **FastAPI**, **PostgreSQL 18.3**, **Redis 7**, **Celery**, **React + TypeScript + Vite**, and **Leaflet**.

> **PostgreSQL Requirement:** Connects directly to your existing local PostgreSQL 18.3 (`localhost:5432/tomato_live`). Redis 7 runs via Docker (`docker compose up -d redis`).

## Key Capabilities
- **4 Complete Role Portals (Midnight Dark SaaS UI):** Customer, Restaurant, Rider, and Admin Operations Center with floating glass navbar, global ErrorBoundary, custom 404 page, and responsive layouts.
- **Smart AI Food Recommendation Engine (Gemini + Hybrid Search):** Understands English, Hindi, Hinglish, and typos (e.g. `"bhai mujhe chicken khane ka man hea thora buttry type"`), preserves conversation memory (`"under 250"` → `"first wala dikhao"` → `"isko cart mein add kar do"`), performs hybrid PostgreSQL semantic/synonym/fuzzy menu search, and renders interactive **Add-to-Cart** recommendation cards using **only real database dishes**.
- **Role-Specific AI Assistants (Strict RBAC):**
  - **Customer:** Orders, status, rider GPS, ETA, delays, cancellation, dish discovery & cart integration.
  - **Restaurant (`AI Kitchen`):** Pending/preparing/ready queues, prep delays, SQL revenue/top dishes, and confirmation-gated `READY` updates.
  - **Rider (`AI Rider`):** Active deliveries, 100m geofence readiness, online/capacity/GPS checks, earnings, and confirmation-gated pickup updates.
  - **Admin (`AI Ops Copilot`):** SQL-aggregated platform KPIs, dispatch/outbox metrics, unassigned/delayed orders, payment failures, and system health.
- **Idempotent Checkout & Signed Payments:** `Idempotency-Key` orders, `NUMERIC(12,2)` totals, HMAC-SHA256 raw-body webhooks (`POST /api/payments/webhook`), plus a **mock/simulated demo payment provider for the challenge** (Demo UPI/Card/COD — no real money) sharing the exact same `apply_payment_succeeded()` handler. In production, demo payment is disabled by default and requires explicit `ALLOW_DEMO_PAYMENT_IN_PRODUCTION=true` (demo auto-accept, rider simulation, and auto-complete remain rejected in production).
- **Concurrency-Safe Dispatch:** Redis GEO progressive radius search, PostgreSQL `SELECT ... FOR UPDATE`, 30s offer TTL, 2-order batch compatibility, partial unique index (`uq_dispatch_active_order`), and 100m geofence delivery confirmation.
- **Live Tracking & Honest ETA:** Shared canonical snapshot for **WebSocket** (`/ws/orders/{id}/track`) and **SSE** (`/api/orders/{id}/track`), OSRM routing with labeled fallback, monotonic GPS guard, and jump rejection.
- **Transactional Outbox & Observability:** `outbox_events`, Celery Beat publisher, daily retention cleanup, `/health`, `/ready`, `/api/support/health`, and Prometheus `GET /metrics`.

## Documentation Map
- [SUBMISSION_CHECKLIST.md](SUBMISSION_CHECKLIST.md) — **Submission-day runbook & live demo walkthrough**
- [FOOD_RECOMMENDATION_IMPLEMENTATION.md](FOOD_RECOMMENDATION_IMPLEMENTATION.md) — Craving-aware AI food buddy architecture
- [MENU_SEARCH_IMPLEMENTATION.md](MENU_SEARCH_IMPLEMENTATION.md) — Hybrid semantic menu search & ranking weights
- [GEMINI_INTENT_TEST_REPORT.md](GEMINI_INTENT_TEST_REPORT.md) — 12-case Hinglish/English intent & memory tests
- [GEMINI_INTEGRATION_REPORT.md](GEMINI_INTEGRATION_REPORT.md) — Backend-only Gemini 3.8 Flash setup & fallback
- [AI_SUPPORT_API_DOCUMENTATION.md](AI_SUPPORT_API_DOCUMENTATION.md) — Complete `/api/support/*` API reference
- [SECURITY.md](SECURITY.md) | [DATABASE.md](DATABASE.md) | [SCALING_GUIDE.md](SCALING_GUIDE.md) | [DEPLOYMENT.md](DEPLOYMENT.md)

## Quick Start (Windows PowerShell)
```powershell
# 1. Start Redis 7 via Docker
docker compose up -d redis

# 2. Backend migrations (0001 -> 0003) + seed + server
cd backend
.\.venv\Scripts\Activate.ps1
alembic upgrade head
python ..\scripts\seed_demo.py
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 3. Celery Worker & Beat (separate terminals with venv active)
celery -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo
celery -A app.workers.celery_app:celery_app beat --loglevel=info

# 4. Frontend
cd frontend
npm run dev
```

## Demo Accounts (after `seed_demo.py`, password loaded from `SEED_DEMO_PASSWORD`)
- Admin: `admin@tomatolive.dev`
- Customer: `customer@tomatolive.dev`
- Restaurant: `kitchen.saffron@tomatolive.dev`
- Rider: `rider1@tomatolive.dev` (plus auto-demo `rider.rahul@tomatolive.dev`)

## Exact Evaluation API Contract (Unchanged)
`POST /api/orders`, `POST /api/orders/{id}/status`, `POST /api/riders/{id}/location`, `GET /api/riders/{id}/offers`, `POST /api/riders/{id}/offers/{offerId}/accept`, `GET /api/orders/{id}`, `GET /api/orders/{id}/track`, `WS /ws/orders/{id}/track?token=<jwt>`, `POST /api/payments/webhook`, `POST /api/support/ask`, `POST /api/eval/actors`.
Backend Swagger UI remains available at `http://localhost:8000/docs` (`API Docs` link removed from user-facing role dashboards).
