from __future__ import annotations

import uuid
from typing import Callable

import jwt
from fastapi import Depends, Header, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.redis import check_rate_limit
from app.core.security import decode_access_token
from app.models.entities import User
from app.models.enums import UserRole

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not credentials or credentials.scheme.lower() != "bearer":
        raise AppError(
            code="UNAUTHORIZED",
            message="Authentication credentials were not provided",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.ExpiredSignatureError,):
        raise AppError(
            code="TOKEN_EXPIRED",
            message="Access token has expired",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    except (jwt.InvalidTokenError, ValueError, KeyError):
        raise AppError(
            code="INVALID_TOKEN",
            message="Invalid authentication token",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    stmt = (
        select(User)
        .options(
            selectinload(User.customer_profile),
            selectinload(User.restaurant_profile),
            selectinload(User.rider_profile),
        )
        .where(User.id == user_id)
    )
    result = await db.execute(stmt)
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise AppError(
            code="UNAUTHORIZED",
            message="User account not found or deactivated",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return user


def require_roles(*roles: UserRole) -> Callable:
    async def _role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise AppError(
                code="FORBIDDEN",
                message="You do not have permission to perform this action",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return current_user

    return _role_checker


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    if not credentials:
        return None
    try:
        return await get_current_user(credentials, db)
    except AppError:
        return None


def rate_limit(
    scope: str,
    limit: int,
    window_seconds: int = 60,
    *,
    key_by_path_param: str | None = None,
    key_by_user: bool = False,
) -> Callable:
    async def _limiter(
        request: Request,
        x_forwarded_for: str | None = Header(default=None),
    ) -> None:
        bucket: str | None = None
        if key_by_path_param and key_by_path_param in request.path_params:
            bucket = f"{scope}:{request.path_params[key_by_path_param]}"
        elif key_by_user:
            auth_header = request.headers.get("authorization", "")
            if auth_header.lower().startswith("bearer "):
                raw_tok = auth_header[7:].strip()
                try:
                    payload = decode_access_token(raw_tok)
                    bucket = f"{scope}:u:{payload['sub']}"
                except Exception:
                    pass
        if bucket is None:
            client_ip = (
                x_forwarded_for.split(",")[0].strip()
                if x_forwarded_for
                else (request.client.host if request.client else "unknown")
            )
            bucket = f"{scope}:{client_ip}"
        allowed, _ = await check_rate_limit(bucket, limit, window_seconds)
        if not allowed:
            raise AppError(
                code="RATE_LIMITED",
                message="Too many requests. Please slow down and try again shortly.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )

    return _limiter
