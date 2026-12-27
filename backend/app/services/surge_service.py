from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Order, Rider
from app.models.enums import OrderStatus


async def compute_surge_multiplier(db: AsyncSession) -> dict[str, Any]:
    """
    Transparent, demand/supply surge scoring formula:
      ratio = pending_ready_orders / max(available_riders, 1)
      - ratio <= 1.0  -> 1.00x (Normal)
      - ratio <= 1.5  -> 1.15x (Moderate demand)
      - ratio <= 2.5  -> 1.30x (High demand)
      - ratio >  2.5  -> 1.50x (Peak surge cap)
    """
    active_demand_stmt = select(func.count(Order.id)).where(
        Order.status.in_([OrderStatus.ACCEPTED, OrderStatus.READY])
    )
    active_orders = int((await db.execute(active_demand_stmt)).scalar() or 0)

    avail_riders_stmt = select(func.count(Rider.id)).where(
        Rider.is_online.is_(True),
        Rider.active_orders_count + Rider.reserved_capacity_count < Rider.capacity,
    )
    available_riders = int((await db.execute(avail_riders_stmt)).scalar() or 0)

    if active_orders == 0:
        ratio = 0.0
        multiplier = Decimal("1.00")
        tier = "NORMAL"
    else:
        ratio = active_orders / max(available_riders, 1)
        if ratio <= 1.0:
            multiplier = Decimal("1.00")
            tier = "NORMAL"
        elif ratio <= 1.5:
            multiplier = Decimal("1.15")
            tier = "MODERATE"
        elif ratio <= 2.5:
            multiplier = Decimal("1.30")
            tier = "HIGH"
        else:
            multiplier = Decimal("1.50")
            tier = "PEAK"

    return {
        "multiplier": multiplier.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        "tier": tier,
        "demand_supply_ratio": round(ratio, 2),
        "pending_demand_orders": active_orders,
        "available_riders": available_riders,
        "formula": "ratio = (ACCEPTED + READY orders) / max(available_riders, 1)",
    }
