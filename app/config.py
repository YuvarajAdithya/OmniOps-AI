from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)
    app_env: Literal["development", "production"] = "development"
    engine_mode: Literal["demo", "gemini"] = "demo"
    database_url: str = "sqlite:///./omniops.db"
    jwt_secret: str = "local-only-change-this-secret-before-deployment"
    google_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    embedding_model: str = "gemini-embedding-001"
    token_minutes: int = 60
    model_timeout_seconds: int = 55
    max_requests_per_minute: int = 30
    retrieval_score_margin: float = 0.05
    seed_demo: bool = True

    @model_validator(mode="after")
    def validate_mode(self):
        if self.engine_mode == "gemini" and not self.google_api_key.strip():
            raise ValueError("GOOGLE_API_KEY is required for ENGINE_MODE=gemini")
        if not 0 <= self.retrieval_score_margin <= 1:
            raise ValueError("RETRIEVAL_SCORE_MARGIN must be between 0 and 1")
        if self.app_env == "production":
            if len(self.jwt_secret) < 40 or self.jwt_secret.startswith("local-only"):
                raise ValueError("Production requires a random JWT_SECRET of at least 40 characters")
            if not self.database_url.startswith("postgresql") or self.seed_demo:
                raise ValueError("Production requires PostgreSQL and SEED_DEMO=false")
        return self
