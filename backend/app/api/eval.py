from __future__ import annotations

import math
import random
import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.redis import update_rider_geo
from app.core.security import create_access_token, hash_password, utc_now
from app.models.entities import (
    Customer,
    MenuCategory,
    MenuItem,
    Restaurant,
    Rider,
    User,
)
from app.models.enums import UserRole
from app.schemas.eval import (
    EvalActorsRequest,
    EvalActorsResponse,
    EvalRiderActor,
    EvalSimpleActor,
)

router = APIRouter(prefix="/api/eval", tags=["Evaluation Hooks"])


def _jitter_coords(lat: float, lng: float, max_km: float = 1.5) -> tuple[float, float]:
    angle = random.uniform(0, 2 * math.pi)
    dist_km = random.uniform(0.05, max_km)
    dlat = (dist_km / 111.0) * math.cos(angle)
    dlng = (dist_km / (111.0 * max(math.cos(math.radians(lat)), 0.1))) * math.sin(angle)
    return round(lat + dlat, 6), round(lng + dlng, 6)


@router.post("/actors", response_model=EvalActorsResponse)
async def create_eval_actors(
    payload: EvalActorsRequest,
    db: AsyncSession = Depends(get_db),
) -> EvalActorsResponse:
    """
    Challenge evaluation provisioning hook.
    STRICTLY enabled only when EVAL_MODE=true. Disabled by default in production.
    Creates real PostgreSQL records + JWT access tokens + seeds Redis GEO for riders.
    """
    if not settings.EVAL_MODE:
        raise AppError(
            code="EVAL_MODE_DISABLED",
            message="Evaluation endpoint is disabled in this environment",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    batch_tag = uuid.uuid4().hex[:8]
    # Pre-hash one password for fast batch actor provisioning
    shared_pw_hash = hash_password(f"EvalPass_{batch_tag}!")
    now = utc_now()

    riders_out: list[EvalRiderActor] = []
    restaurants_out: list[EvalSimpleActor] = []
    customers_out: list[EvalSimpleActor] = []
    rider_geo_batch: list[tuple[str, float, float, int]] = []

    for i in range(payload.riders):
        lat, lng = _jitter_coords(payload.near.lat, payload.near.lng, max_km=1.8)
        user = User(
            email=f"eval_rider_{batch_tag}_{i}@tomato.local",
            password_hash=shared_pw_hash,
            full_name=f"Eval Rider {i + 1}",
            role=UserRole.RIDER,
            is_active=True,
        )
        db.add(user)
        await db.flush()
        rider = Rider(
            user_id=user.id,
            vehicle_type="BIKE",
            capacity=payload.rider_capacity,
            is_online=True,
            is_available=True,
            current_lat=lat,
            current_lng=lng,
            last_seen_at=now,
        )
        db.add(rider)
        await db.flush()
        token = create_access_token(
            str(user.id),
            UserRole.RIDER.value,
            extra_claims={"rider_id": str(rider.id)},
        )
        riders_out.append(EvalRiderActor(id=str(rider.id), token=token, capacity=payload.rider_capacity))
        rider_geo_batch.append((str(rider.id), lat, lng, payload.rider_capacity))

    for i in range(payload.restaurants):
        lat, lng = _jitter_coords(payload.near.lat, payload.near.lng, max_km=1.2)
        user = User(
            email=f"eval_rest_{batch_tag}_{i}@tomato.local",
            password_hash=shared_pw_hash,
            full_name=f"Eval Restaurant Owner {i + 1}",
            role=UserRole.RESTAURANT,
            is_active=True,
        )
        db.add(user)
        await db.flush()
        rest = Restaurant(
            user_id=user.id,
            name=f"Eval Kitchen {batch_tag}-{i + 1}",
            slug=f"eval-kitchen-{batch_tag}-{i + 1}",
            cuisine_type="Fast Food",
            address=f"Sector {i + 1}, Evaluation Zone",
            lat=lat,
            lng=lng,
            delivery_fee=Decimal("40.00"),
            is_open=True,
            is_approved=True,
        )
        db.add(rest)
        await db.flush()
        cat = MenuCategory(restaurant_id=rest.id, name="Signature", sort_order=1)
        db.add(cat)
        await db.flush()
        db.add(
            MenuItem(
                restaurant_id=rest.id,
                category_id=cat.id,
                name="Eval Signature Bowl",
                price=Decimal("400.00"),
                is_veg=True,
                is_available=True,
                prep_minutes=10,
            )
        )
        token = create_access_token(
            str(user.id),
            UserRole.RESTAURANT.value,
            extra_claims={"restaurant_id": str(rest.id)},
        )
        restaurants_out.append(EvalSimpleActor(id=str(rest.id), token=token))

    for i in range(payload.customers):
        lat, lng = _jitter_coords(payload.near.lat, payload.near.lng, max_km=1.8)
        user = User(
            email=f"eval_cust_{batch_tag}_{i}@tomato.local",
            password_hash=shared_pw_hash,
            full_name=f"Eval Customer {i + 1}",
            role=UserRole.CUSTOMER,
            is_active=True,
        )
        db.add(user)
        await db.flush()
        cust = Customer(
            user_id=user.id,
            default_address=f"Flat {i + 1}, Evaluation Heights",
            default_lat=lat,
            default_lng=lng,
        )
        db.add(cust)
        await db.flush()
        token = create_access_token(
            str(user.id),
            UserRole.CUSTOMER.value,
            extra_claims={"customer_id": str(cust.id)},
        )
        customers_out.append(EvalSimpleActor(id=str(cust.id), token=token))

    await db.commit()

    # Register riders into Redis GEO right away so dispatch tests work immediately
    for rid, lat, lng, cap in rider_geo_batch:
        try:
            await update_rider_geo(
                rid,
                lat,
                lng,
                is_online=True,
                is_available=True,
                active_orders=0,
                reserved_capacity=0,
                capacity=cap,
                ts_unix=now.timestamp(),
            )
        except Exception:
            pass

    return EvalActorsResponse(
        riders=riders_out,
        restaurants=restaurants_out,
        customers=customers_out,
    )
