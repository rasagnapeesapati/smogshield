"""Application configuration loaded safely from environment variables."""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    """Immutable runtime settings for SmogShield."""

    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    cache_ttl_seconds: int = max(60, int(os.getenv("CACHE_TTL_SECONDS", "900")))
    app_env: str = os.getenv("APP_ENV", "development").strip()

    @property
    def has_gemini_key(self) -> bool:
        """Return True when a non-placeholder Gemini API key is configured."""
        return bool(
            self.gemini_api_key
            and self.gemini_api_key != "your_gemini_api_key_here"
        )


settings = Settings()
