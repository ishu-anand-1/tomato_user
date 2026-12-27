from __future__ import annotations

import hashlib
import hmac
import secrets
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.core.config import settings

# Argon2id password hasher with OWASP-recommended parameters
_hasher = PasswordHasher(
    time_cost=2,
    memory_cost=65536,  # 64 MiB
    parallelism=2,
    hash_len=32,
    salt_len=16,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Normalize DB datetimes to timezone-aware UTC (handles SQLite naive timestamps)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, plain_password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def hash_token(raw_token: str) -> str:
    """SHA-256 hash for storing refresh tokens / reset tokens server-side."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_secure_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def create_access_token(
    subject: str,
    role: str,
    *,
    extra_claims: dict[str, Any] | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    now = utc_now()
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(
    subject: str,
    role: str,
    *,
    jti: str | None = None,
    expires_delta: timedelta | None = None,
) -> tuple[str, str, datetime]:
    now = utc_now()
    token_jti = jti or str(uuid.uuid4())
    expire = now + (expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "type": "refresh",
        "jti": token_jti,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    encoded = jwt.encode(payload, settings.JWT_REFRESH_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return encoded, token_jti, expire


def decode_access_token(token: str) -> dict[str, Any]:
    payload = jwt.decode(
        token,
        settings.JWT_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "role", "type", "exp"]},
    )
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def decode_refresh_token(token: str) -> dict[str, Any]:
    payload = jwt.decode(
        token,
        settings.JWT_REFRESH_SECRET_KEY,
        algorithms=[settings.JWT_ALGORITHM],
        options={"require": ["sub", "role", "type", "jti", "exp"]},
    )
    if payload.get("type") != "refresh":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload


def compute_webhook_signature(secret: str, timestamp: int, raw_body: bytes) -> str:
    """Compute X-Signature header value: t=<unix-seconds>,v1=<hex-hmac>."""
    signed_payload = f"{timestamp}.".encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_webhook_signature(
    secret: str,
    signature_header: str | None,
    raw_body: bytes,
    *,
    tolerance_seconds: int | None = None,
) -> tuple[bool, str]:
    """
    Verify HMAC-SHA256 webhook signature against raw request body.
    Header format: X-Signature: t=<unix-seconds>,v1=<hex-hmac>
    Uses constant-time comparison and timestamp freshness check.
    """
    if not secret:
        return False, "Webhook secret is not configured"
    if not signature_header:
        return False, "Missing X-Signature header"

    parts: dict[str, str] = {}
    for item in signature_header.split(","):
        item = item.strip()
        if "=" not in item:
            return False, "Malformed X-Signature header"
        k, v = item.split("=", 1)
        parts[k.strip()] = v.strip()

    ts_raw = parts.get("t")
    v1_sig = parts.get("v1")
    if not ts_raw or not v1_sig:
        return False, "X-Signature must contain t and v1 fields"

    try:
        ts_val = int(ts_raw)
    except ValueError:
        return False, "Invalid signature timestamp"

    max_age = tolerance_seconds if tolerance_seconds is not None else settings.WEBHOOK_TOLERANCE_SECONDS
    if abs(int(time.time()) - ts_val) > max_age:
        return False, "Webhook signature timestamp is outside tolerance window"

    signed_payload = f"{ts_val}.".encode("utf-8") + raw_body
    expected_sig = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_sig.lower(), v1_sig.lower()):
        return False, "Invalid webhook signature"

    return True, "ok"
