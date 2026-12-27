from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import UserRole

# Public registration strictly forbids ADMIN!
PublicRegisterRole = Literal["CUSTOMER", "RESTAURANT", "RIDER"]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    role: PublicRegisterRole = "CUSTOMER"
    # Optional restaurant fields
    restaurant_name: str | None = Field(default=None, max_length=200)
    restaurant_address: str | None = Field(default=None, max_length=500)
    cuisine_type: str | None = Field(default="Multi-Cuisine", max_length=100)
    lat: float | None = Field(default=25.5941, ge=-90, le=90)
    lng: float | None = Field(default=85.1376, ge=-180, le=180)
    # Optional rider fields
    vehicle_type: str | None = Field(default="BIKE", max_length=40)
    vehicle_number: str | None = Field(default=None, max_length=40)
    # Optional customer address
    default_address: str | None = Field(default=None, max_length=500)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    default_address: str | None = Field(default=None, max_length=500)
    default_lat: float | None = Field(default=None, ge=-90, le=90)
    default_lng: float | None = Field(default=None, ge=-180, le=180)


class UserProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    phone: str | None
    role: UserRole
    is_active: bool
    customer_id: uuid.UUID | None = None
    restaurant_id: uuid.UUID | None = None
    rider_id: uuid.UUID | None = None
    default_address: str | None = None
    default_lat: float | None = None
    default_lng: float | None = None
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserProfileResponse
