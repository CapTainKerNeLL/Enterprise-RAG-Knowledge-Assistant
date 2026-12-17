"""Application settings, read from environment variables or a .env file."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://rag:rag@localhost:5432/rag"

    # "openai" for real use; "fake" runs offline (tests / demos without a key).
    provider: str = "openai"
    openai_api_key: str = ""
    # Set to use another OpenAI-compatible service (e.g. Gemini). Empty = OpenAI.
    openai_base_url: str = ""
    chat_model: str = "gpt-6-luna"
    reasoning_effort: str = "low"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = 1536

    jwt_secret: str = Field(default="", description="At least 32 characters")
    token_ttl_minutes: int = 480

    chunk_size: int = 1000
    chunk_overlap: int = 150
    top_k: int = 5
    min_similarity: float = 0.25
    max_upload_mb: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
