import logging
import secrets

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, overridable through environment variables or a .env file."""

    model_config = SettingsConfigDict(env_file=".env")

    APP_NAME: str = "MoodBeats API"
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_DAYS: int = 7
    DATABASE_URL: str = "sqlite:///./moodbeats.db"

    # Comma-separated list of origins allowed to call the API from a browser.
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Login and registration attempts allowed per client IP within the window.
    AUTH_RATE_LIMIT: int = 10
    AUTH_RATE_WINDOW_SECONDS: int = 60

    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    OLLAMA_TIMEOUT_SECONDS: int = 35  # Timeout for local LLM cold-start

    TOP_K: int = 10  # Final number of results from RAG pipeline
    MAX_PLAYLIST_SONGS: int = 12  # Target library tracks in generated playlist

    PLANNER_ENABLED: bool = True  # Enable/disable query decomposition
    RRF_K: int = 60  # RRF constant — higher = less aggressive rank discounting
    MMR_LAMBDA: float = 0.7  # 0.0 = pure diversity, 1.0 = pure relevance
    TASTE_WEIGHT: float = 0.3  # How much to bias results toward user taste (0.0-1.0)
    TASTE_HISTORY_LIMIT: int = 50  # Max recent songs to compute taste vector from

    DEMO_USER_ID: int = 15

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


settings = Settings()

if not settings.SECRET_KEY:
    logging.getLogger(__name__).warning(
        "SECRET_KEY is not set: using a random key, so every restart signs all users out"
    )
    settings.SECRET_KEY = secrets.token_hex(32)
