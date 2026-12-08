"""Configuration settings for the PayPulse AI Incident Management Service."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings for Incident Service."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "incident-service"
    service_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"

    # Database (`incidents` schema in PostgreSQL, SQLite locally)
    incident_db_url: str = "sqlite+aiosqlite:///./incident_local.db"

    # Redis & Event Streams
    redis_url: str = "redis://localhost:6379/0"
    ai_stream_key: str = "paypulse:events:ai"
    incident_stream_key: str = "paypulse:events:incidents"
    enable_stream_consumer: bool = True

    # Upstream/Downstream Services for Simulated Remediation & Recovery Verification
    payment_service_url: str = "http://payment-service:8001"
    telemetry_service_url: str = "http://telemetry-service:8002"

    # Incident Workflow & Governance
    incident_dedup_window_seconds: int = 300
    require_human_approval: bool = True

    # HTTP & Security
    internal_service_token: str = "change_me_internal_service_token"
    http_timeout_seconds: float = 5.0
    http_max_retries: int = 2
    correlation_id_header: str = "X-Correlation-ID"


@lru_cache
def get_settings() -> Settings:
    return Settings()
