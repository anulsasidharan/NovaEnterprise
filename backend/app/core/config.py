"""Central configuration for the NovaEnterprise intelligence platform.

TEACHING POINT: every environment-specific value lives here and is read from
environment variables (or a .env file) via pydantic-settings. Code never reads
os.environ directly, so the same code runs locally, in Docker, and on any cloud.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LLMProvider = Literal[
    "openai", "anthropic", "gemini", "openrouter", "groq", "openai_compatible", "euri", "fake"
]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ---- application ----
    app_name: str = "NovaEnterprise Intelligence Platform"
    project_slug: str = "project-02-enterprise-intelligence"
    environment: str = "development"
    demo_mode: bool = True
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3001"

    # ---- security ----
    jwt_secret: str = "change-me-in-production-this-is-only-for-demo-use-32-bytes"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 8
    rate_limit_per_minute: int = 120
    max_upload_mb: int = 5

    # ---- database (SQLite for zero-setup demo, Supabase Postgres in real use) ----
    database_url: str = "sqlite+aiosqlite:///./data/enterprise.db"
    supabase_url: str = ""
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""  # backend only, never shipped to the browser
    supabase_jwt_secret: str = ""

    # ---- cache / memory ----
    redis_url: str = ""  # empty => fakeredis (in-process)
    use_fake_redis: bool = False

    # ---- vector store ----
    vector_store: Literal["qdrant", "memory"] = "memory"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "nova_documents"

    # ---- graph store (Neo4j for relationship-heavy questions) ----
    graph_store: Literal["neo4j", "memory"] = "memory"
    neo4j_uri: str = "bolt://localhost:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "password"
    neo4j_database: str = "neo4j"

    # ---- LLM ----
    llm_provider: LLMProvider = "fake"
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_temperature: float = 0.0
    llm_max_tokens: int = 2048

    # ---- embeddings ----
    embedding_provider: LLMProvider = "fake"
    embedding_model: str = ""
    embedding_api_key: str = ""
    embedding_base_url: str = ""
    embedding_dimensions: int = 384

    # ---- observability ----
    langchain_tracing_v2: bool = False
    langchain_api_key: str = ""
    langchain_project: str = "novaenterprise-intelligence"

    # ---- retrieval / research ----
    hybrid_alpha: float = 0.5  # weight of semantic vs keyword results in hybrid fusion
    rerank_enabled: bool = True
    max_subquestions: int = 4
    max_corrective_rounds: int = 1
    sql_row_limit: int = 50
    top_k: int = 5
    tool_timeout_seconds: float = 15.0

    # ---- runtime ----
    checkpoint_db_path: str = "./data/checkpoints.db"  # ":memory:" keeps checkpoints in-process
    sample_data_dir: str = "./sample_data"
    auto_seed: bool = True

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_jwt_secret(self) -> str:
        # Supabase-issued JWTs are verified with the project's JWT secret.
        return self.supabase_jwt_secret or self.jwt_secret

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
