"""Configuration settings for the PayPulse AI Engine."""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-driven settings for AI Engine."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_name: str = "ai-engine"
    service_version: str = "1.0.0"
    environment: str = "development"
    log_level: str = "INFO"

    # Database (`ai_engine` schema in PostgreSQL, SQLite locally)
    ai_db_url: str = "sqlite+aiosqlite:///./ai_engine_local.db"

    # Redis & Inter-Service URLs
    redis_url: str = "redis://localhost:6379/0"
    telemetry_stream_key: str = "paypulse:events:telemetry"
    ai_stream_key: str = "paypulse:events:ai"
    telemetry_service_url: str = "http://telemetry-service:8002"
    incident_service_url: str = "http://incident-service:8004"
    enable_stream_consumer: bool = True
    incident_trigger_enabled: bool = True

    # ML / Statistical Parameters
    anomaly_contamination: float = 0.05
    zscore_threshold: float = 2.5

    # Configurable LLM Provider (none | gemini | openai_compatible)
    llm_provider: str = "none"
    llm_model: str = "gemini-2.5-flash"
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: float = 12.0
    ai_fallback_enabled: bool = True

    # Security & HTTP
    internal_service_token: str = "change_me_internal_service_token"
    http_timeout_seconds: float = 4.0
    http_max_retries: int = 2
    correlation_id_header: str = "X-Correlation-ID"


@lru_cache
def get_settings() -> Settings:
    return Settings()
