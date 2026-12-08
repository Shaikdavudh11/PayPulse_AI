"""Configuration settings for the PayPulse AI Telemetry Service."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings for Telemetry Service."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "telemetry-service"
    service_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"

    # Database (defaults to SQLite locally, PostgreSQL in Docker/K8s)
    telemetry_db_url: str = "sqlite+aiosqlite:///./telemetry_local.db"

    # Redis & Stream Consumer / Publisher
    redis_url: str = "redis://localhost:6379/0"
    payment_stream_key: str = "paypulse:events:payments"
    telemetry_stream_key: str = "paypulse:events:telemetry"
    consumer_group_name: str = "telemetry-service-group"
    enable_stream_consumer: bool = True

    # Downstream AI Engine trigger
    ai_engine_url: str = "http://ai-engine:8003"
    ai_trigger_enabled: bool = True
    http_timeout_seconds: float = 4.0
    http_max_retries: int = 2

    # Security & Tracing
    internal_service_token: str = "change_me_internal_service_token"
    correlation_id_header: str = "X-Correlation-ID"
    telemetry_retention_hours: int = 72


@lru_cache
def get_settings() -> Settings:
    """Return cached telemetry service settings."""
    return Settings()
