from __future__ import annotations

import pytest
from pydantic import ValidationError

from vericourt.cases import models as cases_models
from vericourt.core.config import (
    DEV_DATABASE_URL,
    DEV_MIGRATION_DATABASE_URL,
    DEV_REDIS_URL,
    Settings,
    get_settings,
)
from vericourt.db.base import Base
from vericourt.identity import models as identity_models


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


def test_dev_defaults_use_app_role_database_url() -> None:
    settings = Settings(_env_file=None)
    assert settings.database_url.get_secret_value() == DEV_DATABASE_URL
    assert (
        DEV_DATABASE_URL
        == "postgresql+asyncpg://vericourt_app:vericourt_dev_only@localhost:5433/vericourt"
    )
    assert settings.database_url.get_secret_value().split("://", 1)[1].startswith("vericourt_app:")


def test_migration_database_url_dev_default_and_optional_outside_dev() -> None:
    dev = Settings(_env_file=None)
    assert dev.migration_database_url is not None
    assert dev.migration_database_url.get_secret_value() == DEV_MIGRATION_DATABASE_URL
    assert (
        DEV_MIGRATION_DATABASE_URL
        == "postgresql+asyncpg://vericourt:vericourt_dev_only@localhost:5433/vericourt"
    )

    base = {
        "database_url": "postgresql+asyncpg://u:p@localhost:5433/x",
        "redis_url": "redis://localhost:6380/0",
    }
    without_migration = Settings(app_env="test", _env_file=None, **base)
    assert without_migration.migration_database_url is None
    prod_without_migration = Settings(app_env="prod", _env_file=None, **base)
    assert prod_without_migration.migration_database_url is None

    owner_url = "postgresql+asyncpg://owner:secret@localhost:5433/x"
    with_migration = Settings(
        app_env="test",
        _env_file=None,
        migration_database_url=owner_url,
        **base,
    )
    assert with_migration.migration_database_url is not None
    assert with_migration.migration_database_url.get_secret_value() == owner_url


def test_new_setting_defaults_and_non_dev_security_rejections() -> None:
    dev = Settings(_env_file=None)
    assert dev.session_idle_timeout_minutes == 120
    assert dev.session_absolute_timeout_hours == 12
    assert dev.cookie_secure is False
    assert dev.login_rate_limit_per_email == 5
    assert dev.login_rate_limit_per_ip == 20
    assert dev.login_rate_limit_window_minutes == 15
    assert dev.invitation_ttl_hours == 168
    assert dev.trusted_proxy_count == 0
    assert dev.docs_enabled is True

    base = {
        "database_url": "postgresql+asyncpg://u:p@localhost:5433/x",
        "redis_url": "redis://localhost:6380/0",
    }
    non_dev = Settings(app_env="test", _env_file=None, **base)
    assert non_dev.cookie_secure is True
    assert non_dev.docs_enabled is False

    with pytest.raises(ValidationError) as cookie_exc:
        Settings(app_env="test", _env_file=None, cookie_secure=False, **base)
    assert "COOKIE_SECURE" in str(cookie_exc.value)

    with pytest.raises(ValidationError) as docs_exc:
        Settings(app_env="test", _env_file=None, docs_enabled=True, **base)
    assert "DOCS_ENABLED" in str(docs_exc.value)


def test_db_base_metadata_naming_convention() -> None:
    assert Base.metadata.naming_convention["pk"] == "pk_%(table_name)s"
    assert Base.metadata.naming_convention["ck"] == "ck_%(table_name)s_%(constraint_name)s"
    tables = Base.metadata.tables
    assert "organisations" in tables
    assert "cases" in tables
    assert identity_models.Organisation.__tablename__ == "organisations"
    assert cases_models.Case.__tablename__ == "cases"
    assert tables["organisations"].constraints
    pk_names = {
        constraint.name
        for constraint in tables["cases"].constraints
        if constraint.__class__.__name__ == "PrimaryKeyConstraint"
    }
    assert pk_names == {"pk_cases"}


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
