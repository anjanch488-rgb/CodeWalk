"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Runtime settings backed by environment variables and .env files."""

    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(ROOT_DIR / ".env")),
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"

    ai_timeout_seconds: float = 45.0
    execution_timeout_seconds: float = 3.0
    execution_max_steps: int = 500
    execution_max_output_bytes: int = 16384
    execution_max_memory_mb: int = 64

    sqlite_db_path: str = str(BACKEND_DIR / "codewalk_history.db")
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = (
        "http://127.0.0.1:8000,http://localhost:8000,"
        "http://127.0.0.1:5500,http://localhost:5500,"
        "http://127.0.0.1:3000,http://localhost:3000"
    )

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def is_provider_configured(self, provider: str | None = None) -> bool:
        active = (provider or self.ai_provider).lower()
        if active == "gemini":
            key = self.gemini_api_key.strip()
            return bool(key and key != "your_gemini_api_key_here")
        if active == "openai_compatible":
            return bool(self.openai_api_key.strip())
        return False

    def active_model_for(self, provider: str | None = None) -> str:
        active = (provider or self.ai_provider).lower()
        if active == "openai_compatible":
            return self.openai_model
        return self.gemini_model


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


ENV_PATH = BACKEND_DIR / ".env"


def save_env_value(name: str, value: str) -> None:
    """Create/update/remove one KEY=value line in backend/.env, then reload settings."""
    lines = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8-sig").splitlines()
    prefix = f"{name}="
    new_lines, replaced = [], False
    for line in lines:
        if line.strip().startswith(prefix):
            if not replaced:
                new_lines.append(f"{name}={value}")
            replaced = True
        else:
            new_lines.append(line)
    if not replaced and value:
        new_lines.append(f"{name}={value}")
    tmp = ENV_PATH.with_suffix(".env.tmp")
    tmp.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    tmp.replace(ENV_PATH)
    get_settings.cache_clear()
