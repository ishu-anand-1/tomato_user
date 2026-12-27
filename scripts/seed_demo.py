"""
Idempotent demo data seeder for TOMATO LIVE.
Creates realistic sample accounts, restaurants, menu categories/items, and online riders
centered around Patna (25.5941, 85.1376).

Usage (from backend/ directory with venv active):
    python ../scripts/seed_demo.py
"""
from __future__ import annotations

import asyncio
import os
import sys
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.redis import update_rider_geo
from app.core.security import hash_password, utc_now
from app.models.entities import (
    Customer,
    MenuCategory,
    MenuItem,
    Restaurant,
    Rider,
    User,
)
from app.models.enums import UserRole

DEMO_PASSWORD = os.getenv("SEED_DEMO_PASSWORD", "")

RESTAURANTS = [
    {
        "email": "kitchen.saffron@tomatolive.dev",
        "owner": "Arjun Mehta",
        "name": "Saffron Hearth",
        "slug": "saffron-hearth",
        "cuisine": "North Indian",
        "description": "Slow-cooked curries, charcoal tandoor classics, and warm saffron biryanis.",
        "address": "Boring Road Crossing, Patna",
        "lat": 25.6119,
        "lng": 85.1172,
        "fee": Decimal("35.00"),
        "prep": 18,
        "image": "https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=800&q=80",
        "menu": [
            ("Mains", "Smoked Butter Chicken", "Char-grilled chicken simmered in rich tomato butter gravy.", Decimal("340.00"), False, 20),
            ("Mains", "Paneer Lababdar", "Cottage cheese cubes in velvety spiced cashew-tomato masala.", Decimal("290.00"), True, 16),
            ("Rice", "Awadhi Dum Biryani", "Layered basmati rice with saffron, fried onions, and raita.", Decimal("320.00"), False, 22),
            ("Breads", "Garlic Butter Naan", "Blistered tandoor naan brushed with roasted garlic butter.", Decimal("65.00"), True, 8),
        ],
    },
    {
        "email": "kitchen.tomato@tomatolive.dev",
        "owner": "Elena Rossi",
        "name": "Napoli Woodfire",
        "slug": "napoli-woodfire",
        "cuisine": "Italian & Pizza",
        "description": "72-hour fermented sourdough pizzas fired at 480°C with San Marzano tomatoes.",
        "address": "Fraser Road, Patna",
        "lat": 25.6093,
        "lng": 85.1376,
        "fee": Decimal("40.00"),
        "prep": 15,
        "image": "https://images.unsplash.com/photo-1513104890138-7c749659a591?w=800&q=80",
        "menu": [
            ("Pizzas", "Margherita Classica", "San Marzano tomato sauce, fior di latte, fresh basil.", Decimal("360.00"), True, 14),
            ("Pizzas", "Spicy Diavola", "Hot salami, chili oil, roasted garlic, and mozzarella.", Decimal("460.00"), False, 15),
            ("Pasta", "Truffle Mushroom Tagliatelle", "Silky ribbon pasta with wild mushrooms and parmesan.", Decimal("390.00"), True, 16),
            ("Sides", "Tiramisu Cup", "Espresso-soaked savoiardi with whipped mascarpone.", Decimal("210.00"), True, 5),
        ],
    },
    {
        "email": "kitchen.wabi@tomatolive.dev",
        "owner": "Kenji Sato",
        "name": "Miso & Flame",
        "slug": "miso-and-flame",
        "cuisine": "Asian & Bowls",
        "description": "Hand-pulled ramen, wok-tossed rice bowls, and crisp gyoza built for fast delivery.",
        "address": "Kankarbagh Main Road, Patna",
        "lat": 25.5941,
        "lng": 85.1610,
        "fee": Decimal("30.00"),
        "prep": 14,
        "image": "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?w=800&q=80",
        "menu": [
            ("Bowls", "Spicy Miso Ramen", "Rich roasted miso broth, marinated egg, corn, scallions.", Decimal("350.00"), True, 14),
            ("Bowls", "Teriyaki Chicken Donburi", "Glazed grilled chicken over steamed jasmine rice.", Decimal("330.00"), False, 12),
            ("Starters", "Crispy Veg Gyoza (6 pcs)", "Pan-seared dumplings with house chili-soy dip.", Decimal("220.00"), True, 10),
        ],
    },
    {
        "email": "kitchen.smash@tomatolive.dev",
        "owner": "Rohan Kapoor",
        "name": "Crust & Smash",
        "slug": "crust-and-smash",
        "cuisine": "Burgers & Cafe",
        "description": "Double-seared smash burgers, loaded peri-peri fries, and craft cold brews.",
        "address": "Bailey Road, Patna",
        "lat": 25.6050,
        "lng": 85.0990,
        "fee": Decimal("25.00"),
        "prep": 12,
        "image": "https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=800&q=80",
        "menu": [
            ("Burgers", "Double Tomato Smash", "Crispy smashed patties, aged cheddar, house tomato jam.", Decimal("280.00"), False, 12),
            ("Burgers", "Crispy Halloumi Burger", "Golden fried halloumi, pickled slaw, smoked mayo.", Decimal("260.00"), True, 11),
            ("Sides", "Peri-Peri Crinkle Fries", "Double-fried potatoes tossed in tangy spice blend.", Decimal("140.00"), True, 8),
        ],
    },
]

RIDER_COORDS = [
    ("rider.rahul@tomatolive.dev", "Rahul Kumar", "MOTORCYCLE", "BR-01-TL-2026", 25.6095, 85.1370),
    ("rider1@tomatolive.dev", "Vikram Singh", "BIKE", "BR-01-TL-1001", 25.6020, 85.1340),
    ("rider2@tomatolive.dev", "Aman Verma", "SCOOTER", "BR-01-TL-1002", 25.6105, 85.1250),
    ("rider3@tomatolive.dev", "Priya Das", "EV_BIKE", "BR-01-TL-1003", 25.5960, 85.1500),
    ("rider4@tomatolive.dev", "Kabir Khan", "BIKE", "BR-01-TL-1004", 25.6075, 85.1080),
    ("rider5@tomatolive.dev", "Neha Roy", "SCOOTER", "BR-01-TL-1005", 25.5990, 85.1410),
]


async def seed() -> None:
    if not DEMO_PASSWORD or len(DEMO_PASSWORD) < 8:
        raise RuntimeError(
            "SEED_DEMO_PASSWORD environment variable (min 8 characters) is required to run seed_demo.py."
        )
    pw_hash = hash_password(DEMO_PASSWORD)
    now = utc_now()

    async with AsyncSessionLocal() as db:
        # 1. Admin
        admin_email = "admin@tomatolive.dev"
        admin = (await db.execute(select(User).where(User.email == admin_email))).scalar_one_or_none()
        if not admin:
            admin = User(
                email=admin_email,
                password_hash=pw_hash,
                full_name="TOMATO LIVE Ops Admin",
                phone="+91-9000000001",
                role=UserRole.ADMIN,
                is_active=True,
                is_email_verified=True,
            )
            db.add(admin)

        # 2. Demo Customer
        cust_email = "customer@tomatolive.dev"
        cust_user = (await db.execute(select(User).where(User.email == cust_email))).scalar_one_or_none()
        if not cust_user:
            cust_user = User(
                email=cust_email,
                password_hash=pw_hash,
                full_name="Ananya Sharma",
                phone="+91-9000000002",
                role=UserRole.CUSTOMER,
                is_active=True,
                is_email_verified=True,
            )
            db.add(cust_user)
            await db.flush()
            db.add(
                Customer(
                    user_id=cust_user.id,
                    default_address="Dakbunglow Chauraha, Patna",
                    default_lat=25.6090,
                    default_lng=85.1380,
                )
            )

        # 3. Restaurants & menus
        for spec in RESTAURANTS:
            existing = (await db.execute(select(User).where(User.email == spec["email"]))).scalar_one_or_none()
            if existing:
                continue
            owner = User(
                email=spec["email"],
                password_hash=pw_hash,
                full_name=spec["owner"],
                role=UserRole.RESTAURANT,
                is_active=True,
                is_email_verified=True,
            )
            db.add(owner)
            await db.flush()
            rest = Restaurant(
                user_id=owner.id,
                name=spec["name"],
                slug=spec["slug"],
                description=spec["description"],
                cuisine_type=spec["cuisine"],
                address=spec["address"],
                lat=spec["lat"],
                lng=spec["lng"],
                image_url=spec["image"],
                delivery_fee=spec["fee"],
                avg_prep_minutes=spec["prep"],
                is_open=True,
                is_approved=True,
            )
            db.add(rest)
            await db.flush()

            cat_cache: dict[str, MenuCategory] = {}
            for idx, (cat_name, item_name, desc, price, is_veg, prep) in enumerate(spec["menu"]):
                if cat_name not in cat_cache:
                    cat = MenuCategory(restaurant_id=rest.id, name=cat_name, sort_order=len(cat_cache) + 1)
                    db.add(cat)
                    await db.flush()
                    cat_cache[cat_name] = cat
                db.add(
                    MenuItem(
                        restaurant_id=rest.id,
                        category_id=cat_cache[cat_name].id,
                        name=item_name,
                        description=desc,
                        price=price,
                        is_veg=is_veg,
                        is_available=True,
                        prep_minutes=prep,
                    )
                )

        # 4. Riders
        geo_updates = []
        for email, name, vtype, vnum, lat, lng in RIDER_COORDS:
            existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
            if existing:
                continue
            ru = User(
                email=email,
                password_hash=pw_hash,
                full_name=name,
                role=UserRole.RIDER,
                is_active=True,
                is_email_verified=True,
            )
            db.add(ru)
            await db.flush()
            rider = Rider(
                user_id=ru.id,
                vehicle_type=vtype,
                vehicle_number=vnum,
                capacity=2,
                is_online=True,
                is_available=True,
                current_lat=lat,
                current_lng=lng,
                last_seen_at=now,
            )
            db.add(rider)
            await db.flush()
            geo_updates.append((str(rider.id), lat, lng))

        await db.commit()

    for rid, lat, lng in geo_updates:
        try:
            await update_rider_geo(rid, lat, lng, is_online=True, is_available=True, capacity=2)
        except Exception as exc:
            print(f"Warning: could not register rider {rid} in Redis GEO: {exc}")

    print("TOMATO LIVE demo seed complete.")
    print("Demo password was loaded from SEED_DEMO_PASSWORD (not printed for security).")
    print("  Admin:      admin@tomatolive.dev")
    print("  Customer:   customer@tomatolive.dev")
    print("  Restaurant: kitchen.saffron@tomatolive.dev")
    print("  Rider:      rider1@tomatolive.dev")


if __name__ == "__main__":
    asyncio.run(seed())
