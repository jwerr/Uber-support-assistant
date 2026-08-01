import os
from functools import lru_cache


class Settings:
    """Central app configuration, sourced from environment variables."""

    # --- LLM ---
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    llm_model: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
    embedding_model: str = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

    # --- Postgres ---
    database_url: str = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://uber:uber@postgres:5432/support_agent",
    )

    # --- Redis ---
    redis_url: str = os.getenv("REDIS_URL", "redis://redis:6379/0")
    trip_cache_ttl_seconds: int = int(os.getenv("TRIP_CACHE_TTL_SECONDS", "300"))

    # --- Vector store (Chroma) ---
    chroma_persist_dir: str = os.getenv("CHROMA_PERSIST_DIR", "/app/chroma_data")
    chroma_collection_name: str = os.getenv("CHROMA_COLLECTION", "uber_support_policies")

    # --- Escalation thresholds ---
    refund_escalation_threshold_usd: float = float(
        os.getenv("REFUND_ESCALATION_THRESHOLD_USD", "100.0")
    )

    # --- App ---
    cors_origins: list[str] = os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")


@lru_cache
def get_settings() -> Settings:
    return Settings()
