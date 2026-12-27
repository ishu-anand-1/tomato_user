# TOMATO LIVE — Scaling & Operations Guide (`SCALING_GUIDE.md`)

## Horizontal Scaling Architecture
```
Clients -> Nginx (deploy/nginx.conf) -> FastAPI Replicas (stateless)
                                          ├── PostgreSQL 18.3 (source of truth)
                                          ├── Redis 7 (GEO, Pub/Sub, rate limit, sim locks)
                                          └── Celery Workers + Beat (dispatch, outbox, cleanup)
```

## Connection Pool Budgeting
Per FastAPI/Celery replica:
- `DATABASE_POOL_SIZE = 15`
- `DATABASE_MAX_OVERFLOW = 25`
- `DATABASE_POOL_TIMEOUT = 30`
- Max connections per process = `40`.

Formula for total DB connections:
`(api_replicas × 40) + (celery_workers × celery_concurrency)`

Keep PostgreSQL `max_connections` above that sum (plus ~20 headroom for admin/migrations). Introduce **PgBouncer** in transaction pooling mode when scaling beyond ~6–8 API replicas.

## Redis Key Strategy
- `tomato:riders:geo` — GEO sorted set (`lng, lat, rider_id`).
- `tomato:rider:meta:{rider_id}` — hash (`lat, lng, last_seen, is_online, is_available, capacity, active_orders, reserved_capacity`).
- `tomato:ws:order:{order_id}`, `tomato:ws:user:{user_id}`, `tomato:ws:admin` — Pub/Sub channels.
- `tomato:ws:seq:{order_id}` — monotonic sequence counter (`INCR`).
- `tomato:demo:sim:lock:{order_id}` — distributed simulation lock (`SET NX EX`).
- `tomato:rl:{scope}:{ip}:{window}` — atomic fixed-window rate limiter.

## Observability
- `GET /metrics` exposes Prometheus format (`tomato_http_requests_total`, duration sum/count, `tomato_ws_connections_active`, GPS accepted/stale/jump counters).
- `GET /api/admin/dispatch-overview` exposes live awaiting orders, active offers, outbox pending/failed counts, and Celery queue depth.
