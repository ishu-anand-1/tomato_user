from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve .env relative to monorepo root or backend/
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ROOT_DIR = _BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_DIR / ".env"), str(_BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    APP_ENV: str = "development"
    APP_NAME: str = "TOMATO LIVE"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Required connection URLs (no defaults — startup fails naming any missing variable)
    DATABASE_URL: str
    DATABASE_POOL_SIZE: int = 15
    DATABASE_MAX_OVERFLOW: int = 25
    DATABASE_POOL_TIMEOUT: int = 30

    REDIS_URL: str
    CELERY_BROKER_URL: str
    CELERY_RESULT_BACKEND: str

    # Required JWT & webhook secrets (no defaults — startup fails naming any missing variable)
    JWT_SECRET_KEY: str
    JWT_REFRESH_SECRET_KEY: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: str = "lax"
    COOKIE_DOMAIN: str | None = None
    MAX_REQUEST_BODY_BYTES: int = 2 * 1024 * 1024  # 2 MB

    PAYMENT_WEBHOOK_SECRET: str
    WEBHOOK_TOLERANCE_SECONDS: int = 300

    # AI Providers (backend-only — API keys may be empty so local grounded fallback works)
    AI_PROVIDER: str = "gemini"  # "gemini" | "groq" | "fallback"
    AI_ENABLED: bool = True
    AI_FALLBACK_ENABLED: bool = True
    AI_REQUEST_TIMEOUT: int = Field(default=30, ge=3, le=120)
    AI_MAX_RETRIES: int = Field(default=2, ge=0, le=5)
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # Dispatch, location & routing (safe non-secret numeric defaults allowed)
    RIDER_OFFLINE_TIMEOUT_SECONDS: int = 60
    OFFER_TTL_SECONDS: int = 30
    DISPATCH_INITIAL_RADIUS_KM: float = 3.0
    DISPATCH_MAX_RADIUS_KM: float = 15.0
    DISPATCH_RADIUS_STEP_KM: float = 3.0
    DISPATCH_MAX_ATTEMPTS: int = 10
    ALLOW_DIRECT_RIDER_CLAIM: bool = True
    ALLOW_DIRECT_RIDER_CLAIM_WITH_ACTIVE_OFFER: bool = True
    AVG_RIDER_SPEED_KMH: float = 25.0
    LOCATION_DB_SAMPLE_SECONDS: int = 30
    MAX_RIDER_JUMP_SPEED_KMH: float = 160.0
    OUTBOX_PUBLISH_BATCH_SIZE: int = 100
    RIDER_LOCATION_RETENTION_DAYS: int = 14
    IDEMPOTENCY_RETENTION_DAYS: int = 7
    REFRESH_TOKEN_RETENTION_DAYS: int = 30

    # Required external / origin URLs (no defaults — startup fails naming any missing variable)
    FRONTEND_URL: str
    CORS_ORIGINS: str
    OSRM_BASE_URL: str

    # Eval mode (disabled in production unless ALLOW_EVAL_IN_PRODUCTION=true)
    EVAL_MODE: bool = False
    ALLOW_EVAL_IN_PRODUCTION: bool = False

    # Demo Mode & Simulation (strictly off in production unless ALLOW_DEMO_PAYMENT_IN_PRODUCTION=true for demo payments only)
    DEMO_MODE: bool | None = None
    DEMO_PAYMENT_ENABLED: bool | None = None
    ALLOW_DEMO_PAYMENT_IN_PRODUCTION: bool = False
    DEMO_AUTO_ACCEPT_RESTAURANT: bool | None = None
    DEMO_AUTO_READY_AFTER_SECONDS: int = 8
    DEMO_RIDER_SIMULATION: bool | None = None
    DEMO_AUTO_COMPLETE_DELIVERY: bool = False
    DEMO_DRIVE_STEP_SECONDS: int = 3
    DEMO_GPS_INTERVAL_SECONDS: int = 5
    DEMO_RIDER_SPEED_KMH: float = 28.0
    DEMO_ROUTE_PROVIDER: str = "osrm"  # "osrm" | "approximate"
    DELIVERY_CONFIRM_RADIUS_METERS: int = 100
    EXPOSE_DEV_RESET_TOKEN: bool = False

    # Rate limits (requests per window)
    RATE_LIMIT_AUTH_PER_MIN: int = 20
    RATE_LIMIT_ORDER_PER_MIN: int = 600
    RATE_LIMIT_LOCATION_PER_MIN: int = 60
    RATE_LIMIT_AI_PER_MIN: int = 20

    @property
    def is_development(self) -> bool:
        return self.APP_ENV.lower() in {"dev", "development", "local"}

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() in {"prod", "production"}

    @property
    def demo_mode_active(self) -> bool:
        if self.DEMO_MODE is not None:
            return self.DEMO_MODE
        return self.is_development

    @property
    def demo_payment_active(self) -> bool:
        if not self.demo_mode_active:
            return False
        if self.DEMO_PAYMENT_ENABLED is not None:
            return self.DEMO_PAYMENT_ENABLED
        return self.is_development

    @property
    def demo_auto_accept_active(self) -> bool:
        if not self.demo_mode_active:
            return False
        if self.DEMO_AUTO_ACCEPT_RESTAURANT is not None:
            return self.DEMO_AUTO_ACCEPT_RESTAURANT
        return self.is_development

    @property
    def demo_rider_sim_active(self) -> bool:
        if not self.demo_mode_active:
            return False
        if self.DEMO_RIDER_SIMULATION is not None:
            return self.DEMO_RIDER_SIMULATION
        return self.is_development

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v: object) -> object:
        """Ensure PostgreSQL URLs always use the asyncpg driver for SQLAlchemy 2 async."""
        if not isinstance(v, str):
            return v
        url = v.strip()
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://") :]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://") :]
        elif url.startswith("postgresql+psycopg://"):
            url = "postgresql+asyncpg://" + url[len("postgresql+psycopg://") :]
        elif url.startswith("postgresql+psycopg2://"):
            url = "postgresql+asyncpg://" + url[len("postgresql+psycopg2://") :]
        return url

    @field_validator("COOKIE_DOMAIN", mode="before")
    @classmethod
    def empty_domain_to_none(cls, v: object) -> object:
        if v == "" or v is None:
            return None
        return v

    @model_validator(mode="after")
    def validate_required_non_empty(self) -> "Settings":
        required_fields = (
            "DATABASE_URL",
            "REDIS_URL",
            "CELERY_BROKER_URL",
            "CELERY_RESULT_BACKEND",
            "JWT_SECRET_KEY",
            "JWT_REFRESH_SECRET_KEY",
            "PAYMENT_WEBHOOK_SECRET",
            "FRONTEND_URL",
            "CORS_ORIGINS",
            "OSRM_BASE_URL",
        )
        missing = [f for f in required_fields if not (getattr(self, f) or "").strip()]
        if missing:
            raise ValueError(
                "Missing required environment variable(s): " + ", ".join(missing)
            )
        return self

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins

    @property
    def effective_ai_provider(self) -> str:
        raw = (self.AI_PROVIDER or "").strip().lower()
        return raw if raw in {"gemini", "groq", "fallback"} else "gemini"

    @property
    def effective_ai_model(self) -> str:
        p = self.effective_ai_provider
        if p == "gemini":
            return (self.GEMINI_MODEL or "gemini-3.8-flash").strip()
        if p == "groq":
            return (self.GROQ_MODEL or "llama-3.3-70b-versatile").strip()
        return "local-grounded"

    @property
    def active_ai_key_configured(self) -> bool:
        p = self.effective_ai_provider
        if p == "gemini":
            return bool((self.GEMINI_API_KEY or "").strip())
        if p == "groq":
            return bool((self.GROQ_API_KEY or "").strip())
        return False

    @model_validator(mode="after")
    def validate_ai_provider_value(self) -> "Settings":
        allowed = {"gemini", "groq", "fallback"}
        if (self.AI_PROVIDER or "").strip().lower() not in allowed:
            raise ValueError(f"AI_PROVIDER must be one of {sorted(allowed)}")
        return self

    @model_validator(mode="after")
    def validate_production_safety(self) -> "Settings":
        """Fail closed at startup if unsafe or placeholder values are used in production."""
        if not self.is_production:
            return self
        errors: list[str] = []
        if "REPLACE_WITH_" in self.DATABASE_URL or "localhost" in self.DATABASE_URL:
            errors.append("DATABASE_URL must be a real non-local PostgreSQL connection string")
        if "REPLACE_WITH_" in self.REDIS_URL:
            errors.append("REDIS_URL must be configured")
        if "REPLACE_WITH_" in self.CELERY_BROKER_URL:
            errors.append("CELERY_BROKER_URL must be configured")
        if "REPLACE_WITH_" in self.CELERY_RESULT_BACKEND:
            errors.append("CELERY_RESULT_BACKEND must be configured")
        if "REPLACE_WITH_" in self.JWT_SECRET_KEY or len(self.JWT_SECRET_KEY) < 32:
            errors.append("JWT_SECRET_KEY must be set to a unique secret of at least 32 characters")
        if "REPLACE_WITH_" in self.JWT_REFRESH_SECRET_KEY or len(self.JWT_REFRESH_SECRET_KEY) < 32:
            errors.append("JWT_REFRESH_SECRET_KEY must be set to a unique secret of at least 32 characters")
        if self.JWT_SECRET_KEY == self.JWT_REFRESH_SECRET_KEY:
            errors.append("JWT_SECRET_KEY and JWT_REFRESH_SECRET_KEY must be distinct")
        if "REPLACE_WITH_" in self.PAYMENT_WEBHOOK_SECRET or len(self.PAYMENT_WEBHOOK_SECRET) < 16:
            errors.append("PAYMENT_WEBHOOK_SECRET must be configured with a strong secret")
        if self.DEBUG:
            errors.append("DEBUG must be false in production")
        if self.EVAL_MODE and not self.ALLOW_EVAL_IN_PRODUCTION:
            errors.append("EVAL_MODE must be false in production unless ALLOW_EVAL_IN_PRODUCTION=true")
        if self.demo_auto_accept_active:
            errors.append("DEMO_AUTO_ACCEPT_RESTAURANT must be false in production")
        if self.demo_rider_sim_active:
            errors.append("DEMO_RIDER_SIMULATION must be false in production")
        if self.DEMO_AUTO_COMPLETE_DELIVERY:
            errors.append("DEMO_AUTO_COMPLETE_DELIVERY must be false in production")
        if (self.demo_mode_active or self.demo_payment_active) and not self.ALLOW_DEMO_PAYMENT_IN_PRODUCTION:
            errors.append(
                "DEMO_MODE and DEMO_PAYMENT_ENABLED must be false in production unless ALLOW_DEMO_PAYMENT_IN_PRODUCTION=true"
            )
        if not self.COOKIE_SECURE:
            errors.append("COOKIE_SECURE must be true in production")
        if not self.cors_origins_list or "*" in self.cors_origins_list:
            errors.append("CORS_ORIGINS must specify explicit allowed origins (no wildcard) in production")
        if errors:
            raise ValueError("Unsafe production configuration: " + "; ".join(errors))
        return self

    @property
    def sync_database_url(self) -> str:
        """Convert asyncpg URL to a sync URL if needed by external tools."""
        return self.DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]


settings = get_settings()
