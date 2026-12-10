import os
from urllib.parse import quote, unquote

from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Normalize DB URLs for SQLAlchemy+psycopg and percent-encode special password chars."""
    cleaned = (url or "").strip()
    is_vercel = bool(os.environ.get("VERCEL"))

    if not cleaned:
        return "sqlite:////tmp/skill_map_ai.db" if is_vercel else "sqlite:///./skill_map_local.db"

    if is_vercel and ("localhost" in cleaned or "127.0.0.1" in cleaned):
        return "sqlite:////tmp/skill_map_ai.db"

    if cleaned.startswith("postgres://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgres://") :]
    elif cleaned.startswith("postgresql://"):
        cleaned = "postgresql+psycopg://" + cleaned[len("postgresql://") :]

    if "://" not in cleaned or cleaned.startswith("sqlite"):
        return cleaned

    scheme, rest = cleaned.split("://", 1)
    if "/" in rest:
        authority, path = rest.split("/", 1)
        path_suffix = f"/{path}"
    else:
        authority, path_suffix = rest, ""

    if "@" not in authority:
        return cleaned

    userinfo, hostport = authority.rsplit("@", 1)
    if ":" in userinfo:
        user, password = userinfo.split(":", 1)
        encoded_user = quote(unquote(user), safe="")
        encoded_pass = quote(unquote(password), safe="")
        return f"{scheme}://{encoded_user}:{encoded_pass}@{hostport}{path_suffix}"

    return cleaned


class Settings(BaseSettings):
    app_name: str = "Skill Map AI"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    tavily_api_key: str | None = None
    rapidapi_key: str | None = None
    database_url: str = ""
    postgres_url: str = ""
    jwt_secret_key: str = "dev-skill-map-ai-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24 * 7

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def safe_database_url(self) -> str:
        raw = self.database_url or self.postgres_url
        return normalize_database_url(raw)


settings = Settings()
