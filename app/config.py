from urllib.parse import quote, unquote

from pydantic_settings import BaseSettings, SettingsConfigDict


def normalize_database_url(url: str) -> str:
    """Safely percent-encode special characters (like '@') in DB passwords."""
    if "://" not in url or url.startswith("sqlite"):
        return url
    scheme, rest = url.split("://", 1)
    if "/" in rest:
        authority, path = rest.split("/", 1)
        path_suffix = f"/{path}"
    else:
        authority, path_suffix = rest, ""

    if "@" not in authority:
        return url

    userinfo, hostport = authority.rsplit("@", 1)
    if ":" in userinfo:
        user, password = userinfo.split(":", 1)
        encoded_user = quote(unquote(user), safe="")
        encoded_pass = quote(unquote(password), safe="")
        return f"{scheme}://{encoded_user}:{encoded_pass}@{hostport}{path_suffix}"

    return url


class Settings(BaseSettings):
    app_name: str = "Skill Map AI"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    tavily_api_key: str | None = None
    rapidapi_key: str | None = None
    database_url: str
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
        return normalize_database_url(self.database_url)


settings = Settings()
