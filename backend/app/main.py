from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse

from app.api import (
    admin,
    auth,
    demo,
    eval as eval_router,
    health,
    notifications,
    orders,
    payments,
    restaurants,
    riders,
    support,
    ws,
)
from app.core.config import settings
from app.core.database import dispose_engine
from app.core.exceptions import register_exception_handlers
from app.core.metrics import render_prometheus_metrics
from app.core.middleware import RequestContextMiddleware
from app.core.redis import close_redis
from app.realtime.ws_manager import ws_manager

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)
logger = logging.getLogger("tomato.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s (env=%s, eval_mode=%s)", settings.APP_NAME, settings.APP_ENV, settings.EVAL_MODE)
    await ws_manager.start()
    yield
    logger.info("Shutting down %s...", settings.APP_NAME)
    await ws_manager.stop()
    await close_redis()
    await dispose_engine()


def create_app() -> FastAPI:
    app = FastAPI(
        title="TOMATO LIVE API",
        description=(
            "Production-style real-time food delivery dispatch, live GPS tracking, "
            "signed payment webhooks, and grounded AI support platform."
        ),
        version="1.0.0",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # Strict CORS allowlist
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "Idempotency-Key",
            "X-Signature",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID", "X-Idempotency-Replayed"],
    )

    # Security headers, request ID, size cap, structured logging
    app.add_middleware(RequestContextMiddleware)

    # Standard error envelope handlers
    register_exception_handlers(app)

    # REST API routers
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(restaurants.router)
    app.include_router(orders.router)
    app.include_router(payments.router)
    app.include_router(demo.router)
    app.include_router(riders.router)
    app.include_router(notifications.router)
    app.include_router(support.router)
    app.include_router(admin.router)
    app.include_router(eval_router.router)

    # WebSocket routers
    app.include_router(ws.router)

    @app.get("/", tags=["Root"])
    async def root() -> dict:
        return {
            "service": settings.APP_NAME,
            "version": "1.0.0",
            "docs": "/docs",
            "health": "/health",
            "metrics": "/metrics",
        }

    @app.get("/metrics", tags=["Observability"], include_in_schema=False)
    async def metrics() -> PlainTextResponse:
        body = render_prometheus_metrics(
            ws_total_connections=ws_manager._total,
            ws_active_channels=len(ws_manager._channels),
        )
        return PlainTextResponse(content=body, media_type="text/plain; version=0.0.4")

    return app


app = create_app()
