from __future__ import annotations

import pytest
from pydantic import ValidationError

from vericourt.core.config import (
    DEV_DATABASE_URL,
    DEV_REDIS_URL,
    Settings,
    get_settings,
)


def test_dev_defaults_are_applied(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("APP_ENV", "DATABASE_URL", "REDIS_URL", "CORS_ORIGINS"):
        monkeypatch.delenv(key, raising=False)
    settings = Settings(_env_file=None)
    assert settings.app_env == "dev"
    assert settings.database_url.get_secret_value() == DEV_DATABASE_URL
    assert settings.redis_url.get_secret_value() == DEV_REDIS_URL


def test_dev_explicit_values_are_preserved() -> None:
    settings = Settings(
        _env_file=None,
        app_env="dev",
        database_url="postgresql+asyncpg://u:p@db:5432/x",
        redis_url="redis://redis:6379/1",
    )
    assert settings.database_url.get_secret_value() == "postgresql+asyncpg://u:p@db:5432/x"
    assert settings.redis_url.get_secret_value() == "redis://redis:6379/1"


def test_test_env_requires_database_url() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, app_env="test", redis_url="redis://localhost:6379/0")
    assert "DATABASE_URL must be set" in str(exc_info.value)


def test_prod_env_requires_redis_url() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(
            _env_file=None,
            app_env="prod",
            database_url="postgresql+asyncpg://u:p@db:5432/x",
        )
    assert "REDIS_URL must be set" in str(exc_info.value)


def test_test_env_accepts_urls() -> None:
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="postgresql+asyncpg://u:p@localhost:5433/x",
        redis_url="redis://localhost:6380/0",
    )
    assert settings.app_env == "test"


def test_wildcard_cors_origin_is_rejected() -> None:
    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None, app_env="dev", cors_origins=["*"])
    assert "wildcards" in str(exc_info.value)


def test_cors_origin_with_embedded_wildcard_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="dev", cors_origins=["https://*.example.com"])


def test_secret_str_redacts_urls() -> None:
    settings = Settings(app_env="dev", _env_file=None)
    assert "vericourt_dev_only" not in str(settings.database_url)
    assert "vericourt_dev_only" not in repr(settings)


def test_get_settings_is_cached_and_reads_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost:5433/x")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6380/0")
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:5173"]')
    first = get_settings()
    second = get_settings()
    assert first is second
    assert first.app_env == "test"
    get_settings.cache_clear()
    third = get_settings()
    assert third is not first
