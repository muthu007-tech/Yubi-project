from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Yubi AI Voice Agent Safety & Invariant Verification"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    log_level: str = "INFO"

    database_url: str = "sqlite:///./yubi_safety.db"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    celery_task_always_eager: bool = True

    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://localhost"

    model_path: str = "ml/artifacts/safety_model.joblib"
    metrics_path: str = "ml/artifacts/model_metrics.json"
    model_version: str = "tfidf-logreg-v1.0.0"
    ml_confidence_threshold: float = 0.72
    low_risk_threshold: float = 30.0
    high_risk_threshold: float = 65.0

    enable_whisper: bool = False
    whisper_model_size: str = "base"
    enable_hf_transformers: bool = False
    hf_model_name: str = "distilbert-base-uncased-finetuned-sst-2-english"

    auto_seed_db: bool = True

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
