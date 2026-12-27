from __future__ import annotations

import uuid

from datetime import timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.deps import require_roles
from app.core.exceptions import AppError
from app.core.security import utc_now
from app.models.entities import MenuCategory, MenuItem, Order, OrderItem, Restaurant, User
from app.models.enums import OrderStatus, PaymentStatus, UserRole
from app.schemas.restaurant import (
    MenuCategoryCreate,
    MenuCategoryResponse,
    MenuItemCreate,
    MenuItemResponse,
    MenuItemUpdate,
    RestaurantDetailResponse,
    RestaurantSummaryResponse,
    RestaurantUpdate,
)

router = APIRouter(prefix="/api/restaurants", tags=["Restaurants"])


@router.get("", response_model=list[RestaurantSummaryResponse])
async def list_restaurants(
    search: str | None = Query(default=None, max_length=120),
    cuisine: str | None = Query(default=None, max_length=80),
    open_only: bool = Query(default=False),
    veg_only: bool = Query(default=False),
    max_price: Decimal | None = Query(default=None, ge=0),
    min_rating: Decimal | None = Query(default=None, ge=0, le=5),
    sort: str = Query(default="rating_desc", pattern="^(rating_desc|price_asc|price_desc|prep_asc)$"),
    include_eval: bool = Query(default=True),
    db: AsyncSession = Depends(get_db),
) -> list[RestaurantSummaryResponse]:
    """
    Search & filter restaurants by name, cuisine, description, OR menu item name/description,
    budget (max_price), rating, veg availability, and sort order (low-to-high / high-to-low).
    """
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.menu_items))
        .where(Restaurant.is_approved.is_(True))
    )
    if not include_eval:
        stmt = stmt.where(~Restaurant.name.ilike("Eval Kitchen%"))
    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine_type.ilike(f"%{cuisine}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if veg_only:
        veg_exists = (
            select(MenuItem.id)
            .where(
                MenuItem.restaurant_id == Restaurant.id,
                MenuItem.is_available.is_(True),
                MenuItem.is_veg.is_(True),
            )
            .exists()
        )
        stmt = stmt.where(veg_exists)
    if max_price is not None:
        price_exists = (
            select(MenuItem.id)
            .where(
                MenuItem.restaurant_id == Restaurant.id,
                MenuItem.is_available.is_(True),
                MenuItem.price <= max_price,
            )
            .exists()
        )
        stmt = stmt.where(price_exists)
    if search:
        pattern = f"%{search.strip()}%"
        item_match = (
            select(MenuItem.id)
            .where(
                MenuItem.restaurant_id == Restaurant.id,
                or_(
                    MenuItem.name.ilike(pattern),
                    MenuItem.description.ilike(pattern),
                ),
            )
            .exists()
        )
        stmt = stmt.where(
            or_(
                Restaurant.name.ilike(pattern),
                Restaurant.cuisine_type.ilike(pattern),
                Restaurant.description.ilike(pattern),
                item_match,
            )
        )

    rows = (await db.execute(stmt)).scalars().all()
    q_lower = search.strip().lower() if search and search.strip() else ""

    enriched: list[RestaurantSummaryResponse] = []
    for r in rows:
        avail_items = [mi for mi in r.menu_items if mi.is_available]
        min_p = min((mi.price for mi in avail_items), default=None)
        matches: list[dict[str, str]] = []
        if q_lower:
            for mi in r.menu_items:
                if q_lower in mi.name.lower() or (mi.description and q_lower in mi.description.lower()):
                    matches.append({"name": mi.name, "price": str(mi.price)})
                    if len(matches) >= 4:
                        break
        elif max_price is not None:
            budget_items = sorted((mi for mi in avail_items if mi.price <= max_price), key=lambda x: x.price)
            matches = [{"name": mi.name, "price": str(mi.price)} for mi in budget_items[:3]]

        resp = RestaurantSummaryResponse.model_validate(r)
        resp.min_item_price = min_p
        resp.matching_items = matches
        enriched.append(resp)

    if sort == "price_asc":
        enriched.sort(
            key=lambda x: (
                x.min_item_price is None,
                x.min_item_price if x.min_item_price is not None else Decimal("999999"),
                x.delivery_fee,
            )
        )
    elif sort == "price_desc":
        enriched.sort(
            key=lambda x: (
                x.min_item_price is None,
                -(x.min_item_price if x.min_item_price is not None else Decimal("0")),
            )
        )
    elif sort == "prep_asc":
        enriched.sort(key=lambda x: (x.avg_prep_minutes, -float(x.rating)))
    else:
        enriched.sort(key=lambda x: (-float(x.rating), x.name.lower()))

    return enriched


@router.get("/mine", response_model=RestaurantDetailResponse)
async def get_my_restaurant(
    user: User = Depends(require_roles(UserRole.RESTAURANT)),
    db: AsyncSession = Depends(get_db),
) -> RestaurantDetailResponse:
    if not user.restaurant_profile:
        raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.categories), selectinload(Restaurant.menu_items))
        .where(Restaurant.id == user.restaurant_profile.id)
    )
    restaurant = (await db.execute(stmt)).scalar_one()
    return RestaurantDetailResponse.model_validate(restaurant)


@router.patch("/mine", response_model=RestaurantSummaryResponse)
async def update_my_restaurant(
    payload: RestaurantUpdate,
    user: User = Depends(require_roles(UserRole.RESTAURANT)),
    db: AsyncSession = Depends(get_db),
) -> RestaurantSummaryResponse:
    if not user.restaurant_profile:
        raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
    rest = (
        await db.execute(select(Restaurant).where(Restaurant.id == user.restaurant_profile.id))
    ).scalar_one()
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(rest, field, value)
    await db.commit()
    await db.refresh(rest)
    return RestaurantSummaryResponse.model_validate(rest)


@router.get("/{restaurant_id}", response_model=RestaurantDetailResponse)
async def get_restaurant(
    restaurant_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> RestaurantDetailResponse:
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.categories), selectinload(Restaurant.menu_items))
        .where(Restaurant.id == restaurant_id)
    )
    restaurant = (await db.execute(stmt)).scalar_one_or_none()
    if not restaurant:
        raise AppError(code="RESTAURANT_NOT_FOUND", message="Restaurant not found", status_code=404)
    return RestaurantDetailResponse.model_validate(restaurant)


@router.post("/mine/categories", response_model=MenuCategoryResponse, status_code=status.HTTP_201_CREATED)
async def create_category(
    payload: MenuCategoryCreate,
    user: User = Depends(require_roles(UserRole.RESTAURANT)),
    db: AsyncSession = Depends(get_db),
) -> MenuCategoryResponse:
    if not user.restaurant_profile:
        raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
    cat = MenuCategory(
        restaurant_id=user.restaurant_profile.id,
        name=payload.name.strip(),
        sort_order=payload.sort_order,
    )
    db.add(cat)
    await db.commit()
    await db.refresh(cat)
    return MenuCategoryResponse.model_validate(cat)


@router.post("/mine/menu", response_model=MenuItemResponse, status_code=status.HTTP_201_CREATED)
async def create_menu_item(
    payload: MenuItemCreate,
    user: User = Depends(require_roles(UserRole.RESTAURANT)),
    db: AsyncSession = Depends(get_db),
) -> MenuItemResponse:
    if not user.restaurant_profile:
        raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
    item = MenuItem(
        restaurant_id=user.restaurant_profile.id,
        **payload.model_dump(),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return MenuItemResponse.model_validate(item)


@router.patch("/mine/menu/{item_id}", response_model=MenuItemResponse)
async def update_menu_item(
    item_id: uuid.UUID,
    payload: MenuItemUpdate,
    user: User = Depends(require_roles(UserRole.RESTAURANT)),
    db: AsyncSession = Depends(get_db),
) -> MenuItemResponse:
    if not user.restaurant_profile:
        raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
    item = (
        await db.execute(
            select(MenuItem).where(
                MenuItem.id == item_id,
                MenuItem.restaurant_id == user.restaurant_profile.id,
            )
        )
    ).scalar_one_or_none()
    if not item:
        raise AppError(code="NOT_FOUND", message="Menu item not found", status_code=404)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await db.commit()
    await db.refresh(item)
    return MenuItemResponse.model_validate(item)


@router.delete("/mine/menu/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_menu_item(
    item_id: uuid.UUID,
    user: User = Depends(require_roles(UserRole.RESTAURANT)),
    db: AsyncSession = Depends(get_db),
) -> None:
    if not user.restaurant_profile:
        raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
    item = (
        await db.execute(
            select(MenuItem).where(
                MenuItem.id == item_id,
                MenuItem.restaurant_id == user.restaurant_profile.id,
            )
        )
    ).scalar_one_or_none()
    if not item:
        raise AppError(code="NOT_FOUND", message="Menu item not found", status_code=404)
    await db.delete(item)
    await db.commit()


@router.get("/mine/analytics")
async def get_my_restaurant_analytics(
    days: int = Query(default=30, ge=1, le=365),
    user: User = Depends(require_roles(UserRole.RESTAURANT)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """SQL-aggregated revenue, status counts, and top dishes for the authenticated restaurant."""
    if not user.restaurant_profile:
        raise AppError(code="NOT_FOUND", message="Restaurant profile not found", status_code=404)
    rid = user.restaurant_profile.id
    cutoff = utc_now() - timedelta(days=days)

    day_expr = func.date(Order.created_at)
    daily_rows = (
        await db.execute(
            select(
                day_expr.label("day"),
                func.count(Order.id).label("orders"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                (Order.payment_status == PaymentStatus.SUCCEEDED)
                                & (Order.status != OrderStatus.CANCELLED),
                                Order.total,
                            ),
                            else_=Decimal("0.00"),
                        )
                    ),
                    Decimal("0.00"),
                ).label("revenue"),
            )
            .where(Order.restaurant_id == rid, Order.created_at >= cutoff)
            .group_by(day_expr)
            .order_by(day_expr)
        )
    ).all()

    top_items = (
        await db.execute(
            select(
                OrderItem.item_name_snapshot,
                func.sum(OrderItem.quantity).label("qty_sold"),
                func.sum(OrderItem.line_total).label("revenue"),
            )
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.restaurant_id == rid,
                Order.created_at >= cutoff,
                Order.status != OrderStatus.CANCELLED,
            )
            .group_by(OrderItem.item_name_snapshot)
            .order_by(func.sum(OrderItem.quantity).desc())
            .limit(8)
        )
    ).all()

    return {
        "days": days,
        "daily": [{"date": str(d), "orders": int(o), "revenue": float(r)} for d, o, r in daily_rows],
        "top_items": [
            {"name": n, "quantity_sold": int(q), "revenue": float(rev)} for n, q, rev in top_items
        ],
    }
