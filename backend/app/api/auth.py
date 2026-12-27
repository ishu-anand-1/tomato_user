from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, rate_limit
from app.core.redis import create_ws_ticket
from app.models.entities import User
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    UserProfileResponse,
)
from app.schemas.common import MessageResponse
from app.services.auth_service import (
    build_user_profile,
    create_password_reset_token,
    login_user,
    register_user,
    reset_password_with_token,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

REFRESH_COOKIE_NAME = "tomato_refresh_token"


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.COOKIE_SAMESITE,  # type: ignore[arg-type]
        domain=settings.COOKIE_DOMAIN,
        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
        path="/api/auth",
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        domain=settings.COOKIE_DOMAIN,
        path="/api/auth",
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("auth_register", settings.RATE_LIMIT_AUTH_PER_MIN))],
)
async def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user, access_token, refresh_token = await register_user(
        db,
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, refresh_token)
    return AuthResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_profile(user),
    )


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(rate_limit("auth_login", settings.RATE_LIMIT_AUTH_PER_MIN))],
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user, access_token, refresh_token = await login_user(
        db,
        payload,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, refresh_token)
    return AuthResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_profile(user),
    )


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> AuthResponse:
    user, access_token, new_refresh_token = await rotate_refresh_token(
        db,
        refresh_cookie,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
    )
    _set_refresh_cookie(response, new_refresh_token)
    return AuthResponse(
        access_token=access_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=build_user_profile(user),
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    response: Response,
    refresh_cookie: str | None = Cookie(default=None, alias=REFRESH_COOKIE_NAME),
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await revoke_refresh_token(db, refresh_cookie)
    _clear_refresh_cookie(response)
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserProfileResponse)
async def me(current_user: User = Depends(get_current_user)) -> UserProfileResponse:
    return build_user_profile(current_user)


@router.post("/ws-ticket")
async def issue_ws_ticket(current_user: User = Depends(get_current_user)) -> dict:
    """Issue a 30-second single-use WebSocket auth ticket so JWTs stay out of URL logs."""
    ticket = await create_ws_ticket(str(current_user.id), ttl_seconds=30)
    return {"ticket": ticket, "expires_in": 30}


@router.patch("/me", response_model=UserProfileResponse)
async def update_me(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> UserProfileResponse:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.phone is not None:
        current_user.phone = payload.phone
    if current_user.customer_profile:
        if payload.default_address is not None:
            current_user.customer_profile.default_address = payload.default_address
        if payload.default_lat is not None:
            current_user.customer_profile.default_lat = payload.default_lat
        if payload.default_lng is not None:
            current_user.customer_profile.default_lng = payload.default_lng
    await db.commit()
    await db.refresh(current_user)
    return build_user_profile(current_user)


@router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    dev_token = await create_password_reset_token(db, payload.email)
    resp: dict = {
        "message": (
            "If an account exists for that email, password reset instructions have been prepared. "
            "Configure an SMTP provider to deliver reset emails automatically."
        )
    }
    if dev_token and settings.EXPOSE_DEV_RESET_TOKEN and not settings.is_production:
        resp["dev_reset_token"] = dev_token
    return resp


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await reset_password_with_token(db, payload.token, payload.new_password)
    return MessageResponse(message="Password has been reset successfully. Please sign in.")
