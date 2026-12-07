from functools import lru_cache
from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    APP_NAME: str = "BilikiFlight"
    DATABASE_URL: str = "sqlite:///./bilikiflight.db"
    JWT_SECRET: str = "CHANGE_ME_USE_A_RANDOM_64_CHARACTER_SECRET"
    COOKIE_SECURE: bool = False
    FRONTEND_ORIGIN: str = "http://localhost:5173"
    EXTRA_FRONTEND_ORIGINS: str = ""
    BIONIC_API_KEY: str = ""
    DUFFEL_WEBHOOK_SECRET: str = ""
    ADMIN_USER_IDS: str = ""
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""

    @property
    def origins(self):
        return {
            x.strip().rstrip("/")
            for x in (self.FRONTEND_ORIGIN + "," + self.EXTRA_FRONTEND_ORIGINS).split(
                ","
            )
            if x.strip()
        }

    # ==========================================================
# CONFIGURATION DU MOTEUR D'INTELLIGENCE ARTIFICIELLE
# Compatible API distante et serveur local
# ==========================================================

    USE_OLLAMA: bool = True

    LLM_PROVIDER: str = "bionic"

    BIONIC_URL: str = "http://127.0.0.1:1235/v1"
    BIONIC_MODEL: str = "qwen/qwen3.5-9b"

    LLM_TIMEOUT: int = Field(default=120, ge=10, le=240)

    LLM_CONNECT_TIMEOUT: int = Field(
        default=10, ge=1, le=30
    )

    LLM_MAX_TOKENS: int = Field(
        default=2048, ge=256, le=8192
    )

    LLM_TEMPERATURE: float = Field(
        default=0.15, ge=0, le=2
    )

    LLM_HISTORY_LIMIT: int = Field(
        default=10, ge=2, le=32
    )

    LLM_JSON_MODE: Literal[
        "prompt", "json_object", "json_schema"
    ] = "prompt"

    LLM_REASONING_OFF: bool = False

    LLM_LOCAL_PROBE: bool = False
    DUFFEL_TOKEN: str = ""
    DUFFEL_BASE_URL: str = "https://api.duffel.com"
    DUFFEL_MODE: str = "test"
    NUITEE_API_KEY: str = ""
    NUITEE_MODE: Literal["sandbox", "live"] = "sandbox"
    NUITEE_GUEST_NATIONALITY: str = Field(default="MA", pattern=r"^[A-Z]{2}$")
    ENABLE_STAY_BOOKINGS: bool = False
    STRIPE_SECRET_KEY: str = ""
    STRIPE_PUBLISHABLE_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    ENABLE_DUFFEL_ORDERS: bool = False
    ENABLE_PAYMENT_CAPTURE: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
