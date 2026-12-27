from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class MenuCategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    sort_order: int = Field(default=0, ge=0, le=1000)


class MenuCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    restaurant_id: uuid.UUID
    name: str
    sort_order: int


class MenuItemCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    category_id: uuid.UUID | None = None
    price: Decimal = Field(..., ge=0, le=100000)
    image_url: str | None = Field(default=None, max_length=500)
    is_veg: bool = False
    is_available: bool = True
    prep_minutes: int = Field(default=15, ge=1, le=180)
    ingredients: str | None = Field(default=None, max_length=1000)
    flavor_tags: list[str] | None = None
    cuisine_tag: str | None = Field(default=None, max_length=80)
    food_category: str | None = Field(default=None, max_length=80)
    preparation_style: str | None = Field(default=None, max_length=80)
    spice_level: str | None = Field(default=None, max_length=32)
    dietary_tags: list[str] | None = None


class MenuItemUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    category_id: uuid.UUID | None = None
    price: Decimal | None = Field(default=None, ge=0, le=100000)
    image_url: str | None = Field(default=None, max_length=500)
    is_veg: bool | None = None
    is_available: bool | None = None
    prep_minutes: int | None = Field(default=None, ge=1, le=180)
    ingredients: str | None = Field(default=None, max_length=1000)
    flavor_tags: list[str] | None = None
    cuisine_tag: str | None = Field(default=None, max_length=80)
    food_category: str | None = Field(default=None, max_length=80)
    preparation_style: str | None = Field(default=None, max_length=80)
    spice_level: str | None = Field(default=None, max_length=32)
    dietary_tags: list[str] | None = None


class MenuItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    restaurant_id: uuid.UUID
    category_id: uuid.UUID | None
    name: str
    description: str | None
    price: Decimal
    image_url: str | None
    is_veg: bool
    is_available: bool
    prep_minutes: int
    ingredients: str | None = None
    flavor_tags: list[str] | None = None
    cuisine_tag: str | None = None
    food_category: str | None = None
    preparation_style: str | None = None
    spice_level: str | None = None
    dietary_tags: list[str] | None = None


class RestaurantUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=1000)
    cuisine_type: str | None = Field(default=None, max_length=100)
    address: str | None = Field(default=None, max_length=500)
    avg_prep_minutes: int | None = Field(default=None, ge=1, le=180)
    delivery_fee: Decimal | None = Field(default=None, ge=0, le=1000)
    is_open: bool | None = None
    image_url: str | None = Field(default=None, max_length=500)


class RestaurantSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    cuisine_type: str
    address: str
    lat: float
    lng: float
    image_url: str | None
    rating: Decimal
    avg_prep_minutes: int
    delivery_fee: Decimal
    is_open: bool
    created_at: datetime
    min_item_price: Decimal | None = None
    matching_items: list[dict[str, str]] = []


class RestaurantDetailResponse(RestaurantSummaryResponse):
    categories: list[MenuCategoryResponse] = []
    menu_items: list[MenuItemResponse] = []
