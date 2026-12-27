from __future__ import annotations

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import ping_redis
from app.core.security import utc_now

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict:
    pg_ok = False
    try:
        await db.execute(text("SELECT 1"))
        pg_ok = True
    except Exception:
        pg_ok = False

    redis_ok = await ping_redis()
    ai_provider = settings.effective_ai_provider
    ai_configured = settings.active_ai_key_configured

    overall = "healthy" if (pg_ok and redis_ok) else "degraded"
    return {
        "status": overall,
        "service": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "timestamp": utc_now().isoformat(),
        "checks": {
            "postgresql": "up" if pg_ok else "down",
            "redis": "up" if redis_ok else "down",
            "ai_enabled": settings.AI_ENABLED,
            "ai_provider": ai_provider,
            "ai_model": settings.effective_ai_model,
            "ai_api_key_configured": ai_configured,
            "ai_fallback_enabled": settings.AI_FALLBACK_ENABLED,
            "eval_mode": settings.EVAL_MODE,
        },
    }


@router.get("/ready")
async def readiness_check(db: AsyncSession = Depends(get_db)) -> JSONResponse:
    """Kubernetes / Nginx readiness probe: returns HTTP 200 only when PG & Redis are reachable."""
    pg_ok = False
    try:
        await db.execute(text("SELECT 1"))
        pg_ok = True
    except Exception:
        pg_ok = False
    redis_ok = await ping_redis()
    ready = pg_ok and redis_ok
    return JSONResponse(
        status_code=status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "ready": ready,
            "postgresql": "up" if pg_ok else "down",
            "redis": "up" if redis_ok else "down",
            "timestamp": utc_now().isoformat(),
        },
    )
