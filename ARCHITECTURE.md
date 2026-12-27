# TOMATO LIVE — System Architecture

TOMATO LIVE is designed as a **modular monolith with independent asynchronous workers** targeting ~50,000 orders/day in a single city with horizontal scaling across FastAPI instances and Celery workers.

## 1. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Clients["Clients (React + TypeScript + Vite)"]
        C[Customer Web App]
        R[Restaurant Ops Portal]
        D[Rider Dispatch Hub]
        A[Admin Ops Center]
    end

    subgraph API["FastAPI Modular Monolith"]
        REST[REST API + OpenAPI /docs]
        WS[WebSocket Manager]
        SSE[SSE Tracking Fallback]
        AI[AI Tool-Calling Service]
    end

    subgraph Workers["Background Workers (Celery)"]
        DW[Dispatch Worker]
        BT[Celery Beat: Stale Offers & Offline Riders]
    end

    subgraph Data["Data & Messaging Layer"]
        PG[(PostgreSQL 18.3 - Host Machine)]
        RD[(Redis 7 - Docker: GEO, Pub/Sub, Rate Limit, Broker)]
    end

    subgraph External["External Providers"]
        LLM[Groq / Gemini LLM API]
        PAY[Signed Payment Webhook]
        OSM[OpenStreetMap Tiles]
    end

    Clients --> REST
    Clients <--> WS
    C --> SSE
    C --> OSM
    D --> OSM
    A --> OSM

    REST --> PG
    REST --> RD
    REST --> AI
    AI --> LLM
    PAY --> REST

    REST -.->|Enqueue READY order| RD
    RD --> DW
    BT --> RD
    DW --> PG
    DW --> RD
    RD -.->|Pub/Sub fanout| WS
```

## 2. Database Entity-Relationship Diagram (20 Core Tables + Password Reset)

```mermaid
erDiagram
    users ||--o| customers : has
    users ||--o| restaurants : owns
    users ||--o| riders : operates
    users ||--o{ refresh_tokens : holds
    users ||--o{ notifications : receives
    users ||--o{ support_conversations : starts
    users ||--o{ audit_logs : triggers

    restaurants ||--o{ menu_categories : defines
    restaurants ||--o{ menu_items : serves
    menu_categories ||--o{ menu_items : groups

    customers ||--o{ orders : places
    restaurants ||--o{ orders : fulfills
    riders ||--o{ orders : assigned_to

    orders ||--o{ order_items : snapshots
    orders ||--o{ payments : settled_by
    orders ||--o{ rider_offers : offered_via
    orders ||--o{ dispatch_assignments : locked_by
    orders ||--o{ delivery_events : audited_by

    riders ||--o{ rider_locations : sampled_in
    riders ||--o{ rider_offers : receives
    riders ||--o{ dispatch_assignments : accepts

    support_conversations ||--o{ support_messages : contains
```

## 3. Strict Order State Machine

```mermaid
stateDiagram-v2
    [*] --> PLACED : Customer POST /api/orders (Idempotency-Key)
    PLACED --> ACCEPTED : Restaurant (requires payment_status = SUCCEEDED)
    PLACED --> CANCELLED : Customer / Restaurant / Admin
    ACCEPTED --> READY : Restaurant (enqueues async Celery dispatch)
    ACCEPTED --> CANCELLED : Restaurant / Admin
    READY --> PICKED_UP : Assigned Rider (after transactional offer accept)
    READY --> CANCELLED : Admin
    PICKED_UP --> DELIVERED : Assigned Rider (releases capacity, updates earnings)
    PICKED_UP --> CANCELLED : Admin
    DELIVERED --> [*]
    CANCELLED --> [*]
```

Any invalid transition returns **HTTP 409 Conflict**. Every transition is executed inside `app/services/order_state_machine.py` with `SELECT ... FOR UPDATE` and appended to `delivery_events`.

## 4. Concurrency-Safe Dispatch & Capacity Reservation Strategy

1. When an order becomes `READY`, FastAPI enqueues `tomato.dispatch_order` to Celery (never dispatching synchronously inside the HTTP request).
2. The worker runs `GEOSEARCH` on `tomato:riders:geo` with progressive radius expansion (`3 km → 6 km → 9 km → 12 km → 15 km`).
3. Freshness gate: riders silent longer than `60 seconds` are excluded and swept offline by Celery Beat every 15s.
4. Candidate riders are locked in PostgreSQL with `SELECT ... FOR UPDATE`.
5. **Capacity Reservation**: `reserved_capacity_count` is incremented *before* creating the `30-second` `PENDING` offer. DB check constraint enforces:
   ```sql
   active_orders_count + reserved_capacity_count <= capacity
   ```
6. **Two-Order Batching**: if a rider already carries 1 active order and has capacity ≥ 2, batching is allowed only when pickup points are ≤ 1.5 km apart and drop-offs are ≤ 3.0 km apart.
7. **Offer Acceptance (`POST /api/riders/{id}/offers/{offerId}/accept`)**:
   - Deterministic lock ordering: `rider_offers` → `orders` → `riders`.
   - Rejects expired offers with `HTTP 409 OFFER_EXPIRED` and releases the reservation.
   - Partial unique index `uq_dispatch_active_order` on `dispatch_assignments(order_id) WHERE is_active = true` makes double assignment mathematically impossible even across concurrent workers.
   - Converts `reserved_capacity_count -= 1` into `active_orders_count += 1` atomically.
8. On rejection or timeout, Beat (`cleanup_stale_offers_task`) expires the offer, releases capacity, and dispatches the next nearest eligible rider.

## 5. Redis GEO & Retention Strategy

- **Hot path (Redis)**:
  - `tomato:riders:geo`: `GEOADD` with `(lng, lat, rider_id)`.
  - `tomato:rider:meta:{rider_id}`: Hash storing `last_seen`, `is_online`, `is_available`, `active_orders`, `reserved_capacity`, `capacity`, `heading`, `speed`.
  - Stale pings older than stored `last_seen` are ignored.
- **Cold path (PostgreSQL)**:
  - Latest coordinates on `riders` table.
  - Sampled history in `rider_locations` at most once every `LOCATION_DB_SAMPLE_SECONDS` (default 30s) so 5-second pings do not bloat PostgreSQL.

## 6. WebSocket Real-Time Architecture

- Primary channel: `/ws/orders/{order_id}/track?token=<jwt>`
- Admin fleet channel: `/ws/admin/live?token=<admin-jwt>`
- Notifications channel: `/ws/notifications?token=<jwt>`
- All sockets authenticate before `websocket.accept()`, enforce strict resource ownership, send an immediate state snapshot, support 25s heartbeat ping/pong, cap per-channel and total connections, and fan out across horizontally scaled FastAPI nodes via **Redis Pub/Sub**.

## 7. Payment Webhook Security

- Signature header: `X-Signature: t=<unix-seconds>,v1=<hex-hmac>`
- Computed over **raw request body bytes**: `HMAC-SHA256(PAYMENT_WEBHOOK_SECRET, "<t>.<raw_body>")`
- Constant-time comparison (`hmac.compare_digest`).
- Timestamp freshness check (`±300s`).
- Replay protection via `webhook_events.event_id` unique constraint.
- Amount verification against PostgreSQL `orders.total` using exact `Decimal` arithmetic.

## 8. Grounded AI Tool-Calling Architecture

- Provider adapter supports **Groq** (`LLM_PROVIDER=groq`) and **Google Gemini** (`LLM_PROVIDER=gemini`).
- 6 read-only tools: `get_order_details`, `get_order_status`, `get_rider_location`, `get_order_eta`, `get_delivery_timeline`, `classify_delivery_delay`.
- Every tool call re-runs `check_order_access(order, current_user)` on the backend.
- Zero SQL execution capability exposed to the LLM.
- If no external API key is configured, a clearly labeled local grounded fallback answers using the exact same backend tools without pretending an LLM responded.

## 9. Scaling Considerations & Trade-Offs

- **Why modular monolith + Celery?** Lower operational overhead than microservices while cleanly isolating dispatch CPU/IO retries from low-latency API/WebSocket serving.
- **Approximate ETA honesty**: Uses Haversine × urban road factor (1.32) with clamped urban speed (`8–45 km/h`). Explicitly flagged as approximate when no external routing/traffic API is configured.
- **Horizontal scale path**: Add stateless FastAPI replicas behind a load balancer, scale Celery worker concurrency, partition PostgreSQL `delivery_events` / `rider_locations` by month when volume grows past millions of rows, and move Redis to Sentinel/Cluster.
