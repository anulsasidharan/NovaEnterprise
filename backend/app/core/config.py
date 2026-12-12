from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM provider — one of: fake | openai | anthropic | azure | bedrock | vertex | cohere | huggingface
    llm_provider: str = "fake"

    # Store backends
    vector_store: str = "memory"
    graph_store: str = "memory"

    # Relational DB — empty string means SQLite (data/enterprise.db)
    database_url: str = ""

    # Redis
    use_fake_redis: bool = True
    redis_url: str = "redis://localhost:6379/0"

    # Security
    jwt_secret_key: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # Workflow limits
    max_subquestions: int = 4
    max_corrective_rounds: int = 1

    # Upload limits
    max_upload_mb: int = 5

    # Rate limiting
    rate_limit_per_minute: int = 120

    # Application
    environment: str = "development"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
