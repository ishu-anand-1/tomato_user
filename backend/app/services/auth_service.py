from __future__ import annotations

import re
import uuid
from datetime import timedelta

import jwt
from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_refresh_token,
    ensure_utc,
    generate_secure_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.models.entities import (
    Customer,
    PasswordResetToken,
    RefreshToken,
    Restaurant,
    Rider,
    User,
)
from app.models.enums import UserRole
from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    UserProfileResponse,
)
from app.services.audit_service import record_audit


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "restaurant"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def build_user_profile(user: User) -> UserProfileResponse:
    customer = user.customer_profile
    restaurant = user.restaurant_profile
    rider = user.rider_profile
    return UserProfileResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        role=user.role,
        is_active=user.is_active,
        customer_id=customer.id if customer else None,
        restaurant_id=restaurant.id if restaurant else None,
        rider_id=rider.id if rider else None,
        default_address=customer.default_address if customer else None,
        default_lat=customer.default_lat if customer else None,
        default_lng=customer.default_lng if customer else None,
        created_at=user.created_at,
    )


async def _load_user_with_profiles(db: AsyncSession, user_id: uuid.UUID) -> User:
    stmt = (
        select(User)
        .options(
            selectinload(User.customer_profile),
            selectinload(User.restaurant_profile),
            selectinload(User.rider_profile),
        )
        .where(User.id == user_id)
    )
    return (await db.execute(stmt)).scalar_one()


async def _issue_token_pair(
    db: AsyncSession,
    user: User,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[str, str, str]:
    """Create access JWT, refresh JWT, and persist hashed refresh token row."""
    extra_claims = {}
    if user.customer_profile:
        extra_claims["customer_id"] = str(user.customer_profile.id)
    if user.restaurant_profile:
        extra_claims["restaurant_id"] = str(user.restaurant_profile.id)
    if user.rider_profile:
        extra_claims["rider_id"] = str(user.rider_profile.id)

    access_token = create_access_token(str(user.id), user.role.value, extra_claims=extra_claims)
    refresh_token, jti, expires_at = create_refresh_token(str(user.id), user.role.value)

    db.add(
        RefreshToken(
            user_id=user.id,
            jti=jti,
            token_hash=hash_token(refresh_token),
            user_agent=(user_agent or "")[:300] or None,
            ip_address=ip_address,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return access_token, refresh_token, jti


async def register_user(
    db: AsyncSession,
    payload: RegisterRequest,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str, str]:
    # Defense in depth: strictly disallow ADMIN self-registration even if schema bypassed
    allowed_roles = {
        "CUSTOMER": UserRole.CUSTOMER,
        "RESTAURANT": UserRole.RESTAURANT,
        "RIDER": UserRole.RIDER,
    }
    role = allowed_roles.get(payload.role)
    if role is None:
        raise AppError(
            code="FORBIDDEN_ROLE",
            message="Public registration is restricted to CUSTOMER, RESTAURANT, or RIDER roles",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    normalized_email = payload.email.strip().lower()
    existing = await db.execute(select(User.id).where(User.email == normalized_email))
    if existing.scalar_one_or_none() is not None:
        raise AppError(
            code="EMAIL_ALREADY_EXISTS",
            message="An account with this email address already exists",
            status_code=status.HTTP_409_CONFLICT,
        )

    user = User(
        email=normalized_email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        phone=payload.phone,
        role=role,
        is_active=True,
    )
    db.add(user)
    await db.flush()

    if role == UserRole.CUSTOMER:
        db.add(
            Customer(
                user_id=user.id,
                default_address=payload.default_address or "Patna Central, Bihar",
                default_lat=payload.lat if payload.lat is not None else 25.5941,
                default_lng=payload.lng if payload.lng is not None else 85.1376,
            )
        )
    elif role == UserRole.RESTAURANT:
        rest_name = (payload.restaurant_name or f"{payload.full_name.strip()}'s Kitchen").strip()
        db.add(
            Restaurant(
                user_id=user.id,
                name=rest_name,
                slug=_slugify(rest_name),
                cuisine_type=payload.cuisine_type or "Multi-Cuisine",
                address=payload.restaurant_address or "Main Market Road",
                lat=payload.lat if payload.lat is not None else 25.5941,
                lng=payload.lng if payload.lng is not None else 85.1376,
            )
        )
    elif role == UserRole.RIDER:
        db.add(
            Rider(
                user_id=user.id,
                vehicle_type=(payload.vehicle_type or "BIKE").upper(),
                vehicle_number=payload.vehicle_number,
                capacity=2,
                is_online=False,
                is_available=True,
            )
        )

    await db.flush()
    user = await _load_user_with_profiles(db, user.id)
    access_token, refresh_token, _ = await _issue_token_pair(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    await record_audit(
        db,
        action="USER_REGISTERED",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        actor_role=user.role.value,
        ip_address=ip_address,
    )
    await db.commit()
    return user, access_token, refresh_token


async def login_user(
    db: AsyncSession,
    payload: LoginRequest,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str, str]:
    normalized_email = payload.email.strip().lower()
    stmt = (
        select(User)
        .options(
            selectinload(User.customer_profile),
            selectinload(User.restaurant_profile),
            selectinload(User.rider_profile),
        )
        .where(User.email == normalized_email)
    )
    user = (await db.execute(stmt)).scalar_one_or_none()
    if not user or not verify_password(payload.password, user.password_hash):
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid email or password",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    if not user.is_active:
        raise AppError(
            code="ACCOUNT_DISABLED",
            message="This account has been deactivated",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    access_token, refresh_token, _ = await _issue_token_pair(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    await record_audit(
        db,
        action="USER_LOGGED_IN",
        resource_type="user",
        resource_id=str(user.id),
        actor_user_id=user.id,
        actor_role=user.role.value,
        ip_address=ip_address,
    )
    await db.commit()
    return user, access_token, refresh_token


async def rotate_refresh_token(
    db: AsyncSession,
    raw_refresh_token: str | None,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, str, str]:
    if not raw_refresh_token:
        raise AppError(
            code="MISSING_REFRESH_TOKEN",
            message="Refresh token cookie is missing",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = decode_refresh_token(raw_refresh_token)
        jti = str(payload["jti"])
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, KeyError, ValueError):
        raise AppError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token is invalid or expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token_hash = hash_token(raw_refresh_token)
    stmt = select(RefreshToken).where(RefreshToken.jti == jti).with_for_update()
    record = (await db.execute(stmt)).scalar_one_or_none()
    now = utc_now()

    if not record or record.token_hash != token_hash:
        raise AppError(
            code="INVALID_REFRESH_TOKEN",
            message="Refresh token could not be verified",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    # Reuse detection: if already revoked, revoke all active refresh tokens for this user
    if record.revoked_at is not None:
        all_tokens = (
            await db.execute(
                select(RefreshToken).where(
                    RefreshToken.user_id == user_id,
                    RefreshToken.revoked_at.is_(None),
                )
            )
        ).scalars().all()
        for t in all_tokens:
            t.revoked_at = now
        await db.commit()
        raise AppError(
            code="REFRESH_TOKEN_REUSED",
            message="Refresh token was already revoked. All sessions have been terminated for security.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if ensure_utc(record.expires_at) < now:
        raise AppError(
            code="REFRESH_TOKEN_EXPIRED",
            message="Refresh token has expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    user = await _load_user_with_profiles(db, user_id)
    if not user.is_active:
        raise AppError(
            code="ACCOUNT_DISABLED",
            message="Account is deactivated",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    access_token, new_refresh_token, new_jti = await _issue_token_pair(
        db, user, user_agent=user_agent, ip_address=ip_address
    )
    record.revoked_at = now
    record.replaced_by_jti = new_jti
    await db.commit()
    return user, access_token, new_refresh_token


async def revoke_refresh_token(db: AsyncSession, raw_refresh_token: str | None) -> None:
    if not raw_refresh_token:
        return
    token_hash = hash_token(raw_refresh_token)
    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    record = (await db.execute(stmt)).scalar_one_or_none()
    if record and record.revoked_at is None:
        record.revoked_at = utc_now()
        await db.commit()


async def create_password_reset_token(db: AsyncSession, email: str) -> str | None:
    """Create reset token if email exists; return raw token only in development."""
    normalized = email.strip().lower()
    user = (await db.execute(select(User).where(User.email == normalized))).scalar_one_or_none()
    if not user:
        return None
    raw = generate_secure_token(32)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw),
            expires_at=utc_now() + timedelta(minutes=30),
        )
    )
    await db.commit()
    return raw if not settings.is_production else None


async def reset_password_with_token(db: AsyncSession, raw_token: str, new_password: str) -> None:
    token_hash = hash_token(raw_token)
    stmt = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash).with_for_update()
    record = (await db.execute(stmt)).scalar_one_or_none()
    now = utc_now()
    if not record or record.used_at is not None or ensure_utc(record.expires_at) < now:
        raise AppError(
            code="INVALID_RESET_TOKEN",
            message="Password reset token is invalid or expired",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    user = (await db.execute(select(User).where(User.id == record.user_id))).scalar_one()
    user.password_hash = hash_password(new_password)
    record.used_at = now
    # Revoke all existing refresh sessions
    tokens = (
        await db.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user.id,
                RefreshToken.revoked_at.is_(None),
            )
        )
    ).scalars().all()
    for t in tokens:
        t.revoked_at = now
    await db.commit()
