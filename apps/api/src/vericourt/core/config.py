"""Settings / configuration via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Any, Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_DATABASE_URL = "postgresql+asyncpg://vericourt:vericourt_dev_only@localhost:5433/vericourt"
DEV_REDIS_URL = "redis://localhost:6380/0"


def _default_cors_origins() -> list[str]:
    return ["http://localhost:5173"]


class Settings(BaseSettings):
    """VeriCourt settings.

    - ``env_file=".env"`` is allowed for developer convenience, but tests pass
      ``_env_file=None`` and monkeypatch the environment.
    - Dev defaults for ``database_url`` and ``redis_url`` apply ONLY when
      ``app_env == "dev"`` and the value is not explicitly provided. In test and
      prod, missing service URLs raise a clear validation error that does not
      echo any secret values.
    - Any CORS origin containing ``*`` is rejected.
    """

    app_env: Literal["dev", "test", "prod"] = "dev"
    # Field defaults keep static type checkers happy; the before-validator below
    # fills the dev defaults and raises for test/prod when either URL is absent.
    database_url: SecretStr = SecretStr(DEV_DATABASE_URL)
    redis_url: SecretStr = SecretStr(DEV_REDIS_URL)
    log_level: str = "INFO"
    cors_origins: list[str] = _default_cors_origins()
    api_version: str = "0.1.0"
    health_check_timeout_seconds: float = 2.0

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="before")
    @classmethod
    def _apply_dev_defaults(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        values: dict[str, Any] = dict(data)
        app_env = str(values.get("app_env", "dev"))
        if app_env == "dev":
            if not values.get("database_url"):
                values["database_url"] = DEV_DATABASE_URL
            if not values.get("redis_url"):
                values["redis_url"] = DEV_REDIS_URL
        else:
            missing = [
                env_name
                for field_name, env_name in (
                    ("database_url", "DATABASE_URL"),
                    ("redis_url", "REDIS_URL"),
                )
                if not values.get(field_name)
            ]
            if missing:
                names = ", ".join(missing)
                msg = f"{names} must be set when APP_ENV is {app_env!r}"
                raise ValueError(msg)
        return values

    @field_validator("cors_origins")
    @classmethod
    def _reject_wildcard_origins(cls, value: list[str]) -> list[str]:
        if any("*" in origin for origin in value):
            msg = "CORS origins must not contain wildcards"
            raise ValueError(msg)
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached Settings instance.

    Tests call ``get_settings.cache_clear()`` after monkeypatching env vars.
    """
    return Settings()
