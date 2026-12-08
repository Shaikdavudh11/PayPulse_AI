"""Configuration settings for the PayPulse AI Payment Service."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings for Payment Service."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "payment-service"
    service_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"

    # Database (defaults to local SQLite when Postgres is not configured)
    payment_db_url: str = "sqlite+aiosqlite:///./payment_local.db"

    # Redis & Telemetry integration
    redis_url: str = "redis://localhost:6379/0"
    telemetry_service_url: str = "http://telemetry-service:8002"
    payment_telemetry_enabled: bool = True
    telemetry_stream_key: str = "paypulse:events:payments"

    # Simulator defaults
    payment_simulator_seed: int = 42
    simulator_default_rps: float = 2.0
    simulator_tick_interval_seconds: float = 1.0
    auto_start_simulator: bool = False

    # HTTP & Security
    internal_service_token: str = "change_me_internal_service_token"
    http_timeout_seconds: float = 3.0
    http_max_retries: int = 2
    correlation_id_header: str = "X-Correlation-ID"


@lru_cache
def get_settings() -> Settings:
    """Return cached service settings."""
    return Settings()
