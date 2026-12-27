# TOMATO LIVE — Technical Walkthrough (From Source Code)

Every answer below is traced directly to the current source files and line numbers in `d:\tomato_user`.

---

## 1. How is double assignment prevented?

Double assignment is prevented using **two independent layers**: PostgreSQL row-level locking inside the transaction, and a database-level partial unique index as a hard backstop.

1. **Application check + row locks (`SELECT ... FOR UPDATE`):**
   - In `accept_rider_offer()` (`backend/app/services/dispatch_service.py:368-475`), the transaction locks the `RiderOffer` (`line 369`), then locks the `Order` (`line 436`), checks `order.status == OrderStatus.READY` (`line 441`), queries for any active `DispatchAssignment` (`lines 449-455`), and rejects with `409 ORDER_ALREADY_ASSIGNED` if `order.assigned_rider_id is not None or existing_assign is not None` (`lines 456-475`).
   - It then locks the `Rider` (`line 480`), verifies `is_online` and carrying capacity (`lines 483-505`), sets `order.assigned_rider_id = rider.id`, creates the active `DispatchAssignment`, and cancels any other `PENDING` offers for the order while releasing their reservations (`lines 527-545`).
   - The direct-claim path `claim_ready_order()` (`backend/app/services/dispatch_service.py:673-775`) performs the same active-assignment check under `SELECT ... FOR UPDATE`.
2. **PostgreSQL partial unique index (hard safety net):**
   - `DispatchAssignment` defines `uq_dispatch_active_order` on `order_id WHERE is_active = true` (`backend/app/models/entities.py:456-464`, SQLite variant `is_active = 1`).
   - Even if two concurrent transactions somehow bypassed the SELECT checks, PostgreSQL raises `IntegrityError` on commit; both `accept_rider_offer()` (`dispatch_service.py:579-585`) and `claim_ready_order()` (`dispatch_service.py:834-840`) roll back and return HTTP `409 ORDER_ALREADY_ASSIGNED`.
3. **Capacity enforcement:**
   - The `riders` table enforces `CHECK (active_orders_count + reserved_capacity_count <= capacity)` (`backend/app/models/entities.py:172-175`).

---

## 2. What happens when a rider accepts after the timeout?

Even if Celery Beat (`tomato.cleanup_stale_offers`) has **not** swept the expired offer yet, `accept_rider_offer()` validates freshness inside the locked database transaction:

1. The offer row is locked (`backend/app/services/dispatch_service.py:369`).
2. Ownership and `offer.status` are checked (`lines 377-410`). If the same rider repeats an already-`ACCEPTED` offer, it returns an idempotent `200` replay (`lines 385-405`).
3. Expiry is checked inside the lock: `if ensure_utc(offer.expires_at) <= now:` (`line 412`).
4. On expiry:
   - `offer.status` is set to `OfferStatus.EXPIRED` and `offer.responded_at = now` (`lines 413-414`).
   - If `not offer.reservation_released`, `_release_rider_reservation(db, rider_id)` decrements `reserved_capacity_count` by 1 and recalculates `is_available`, sets `offer.reservation_released = True`, commits, and syncs capacity back to Redis (`lines 415-426`).
   - It **never** creates a `DispatchAssignment` or modifies `order.assigned_rider_id`.
   - It raises `AppError(code="OFFER_EXPIRED", status_code=409)` (`lines 429-433`).

---

## 3. How do location writes scale?

Hot GPS pings (`POST /api/riders/{id}/location`) are decoupled from heavy PostgreSQL write amplification through Redis:

1. **Per-rider rate limiting:** Limited per `rider_id` (not per IP) via `rate_limit("rider_location", settings.RATE_LIMIT_LOCATION_PER_MIN, key_by_path_param="rider_id")` (`backend/app/api/riders.py:117-125`).
2. **Validation & monotonicity guards:**
   - Rejects stale out-of-order pings (`effective_ts < last_seen_utc`) without overwriting coordinates (`backend/app/services/location_service.py:66-79`).
   - Rejects impossible jumps (`jump_km > 2.0` and implied speed `> MAX_RIDER_JUMP_SPEED_KMH`) with HTTP `422` (`location_service.py:81-98`).
3. **Sampled PostgreSQL history (Redis `SET NX EX` gate):**
   - Instead of inserting every 5-second ping into `rider_locations` or running `SELECT MAX(recorded_at)` on every ping, `ingest_rider_location()` calls `claim_location_db_sample_slot(str(rider.id), settings.LOCATION_DB_SAMPLE_SECONDS)` (`backend/app/services/location_service.py:113`, implemented in `backend/app/core/redis.py:305-322`).
   - Only one insert per rider occurs every `LOCATION_DB_SAMPLE_SECONDS` (`30 s` default) — cutting historical table inserts by ~6× at a 5-second ping cadence. It falls back to a DB `LIMIT 1` timestamp check only if Redis is unavailable (`location_service.py:114-125`).
4. **Redis GEO hot store & pipeline:**
   - `update_rider_geo()` (`backend/app/core/redis.py:78-137`) pipelines `GEOADD tomato:riders:geo`, `SADD tomato:riders:online`, `HSET tomato:rider:meta:{id}`, and `EXPIRE` in a single Redis transaction.
5. **Idle-rider fast path & live fan-out:**
   - If `rider.active_orders_count == 0`, `ingest_rider_location()` skips the active `Order` lookup completely (`backend/app/services/location_service.py:159-170`), saving a DB round-trip per ping.
   - Only riders with active orders publish ETA updates to `tomato:ws:order:{id}`, and admin fleet updates publish to `tomato:ws:admin` via Redis Pub/Sub (`location_service.py:172-212`).
6. **Automatic retention & offline sweep:**
   - Celery Beat marks silent riders (`> 60 s`) offline and removes them from Redis GEO every `15 s` (`mark_stale_riders_offline`, `location_service.py:280-301`).
   - `tomato.cleanup_retention` prunes `rider_locations` older than `RIDER_LOCATION_RETENTION_DAYS` (`14 days`) daily (`backend/app/workers/tasks.py:77-94`).
