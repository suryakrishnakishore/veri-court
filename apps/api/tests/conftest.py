from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from vericourt.core.config import Settings, get_settings
from vericourt.main import create_app

_SETTINGS_ENV_VARS = (
    "APP_ENV",
    "DATABASE_URL",
    "MIGRATION_DATABASE_URL",
    "REDIS_URL",
    "LOG_LEVEL",
    "CORS_ORIGINS",
    "HEALTH_CHECK_TIMEOUT_SECONDS",
    "SESSION_IDLE_TIMEOUT_MINUTES",
    "SESSION_ABSOLUTE_TIMEOUT_HOURS",
    "COOKIE_SECURE",
    "LOGIN_RATE_LIMIT_PER_EMAIL",
    "LOGIN_RATE_LIMIT_PER_IP",
    "LOGIN_RATE_LIMIT_WINDOW_MINUTES",
    "INVITATION_TTL_HOURS",
    "TRUSTED_PROXY_COUNT",
    "DOCS_ENABLED",
)


@pytest.fixture(autouse=True)
def _isolate_settings_env(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> Iterator[None]:
    """Unit tests must not depend on the machine's environment.

    Integration tests are exempt: they need the real service URLs.
    """
    if request.node.get_closest_marker("integration") is None:
        for name in _SETTINGS_ENV_VARS:
            monkeypatch.delenv(name, raising=False)
    yield


@pytest.fixture(autouse=True)
def clear_settings_cache() -> Iterator[None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings() -> Settings:
    return Settings(app_env="dev", _env_file=None)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
