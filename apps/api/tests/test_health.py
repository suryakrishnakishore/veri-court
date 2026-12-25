from __future__ import annotations

import asyncio
import time
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from vericourt.api import health as health_module
from vericourt.api.health import CheckFn
from vericourt.core.config import Settings, get_settings
from vericourt.main import create_app


async def _ok() -> None:
    return None


def _override_settings(timeout: float = 1.0) -> Callable[[], Settings]:
    def override() -> Settings:
        return Settings(
            app_env="dev",
            _env_file=None,
            health_check_timeout_seconds=timeout,
        )

    return override


def _make_app(
    postgres_probe: CheckFn,
    redis_probe: CheckFn,
    timeout: float = 1.0,
) -> TestClient:
    app = create_app(Settings(app_env="dev", _env_file=None))
    app.dependency_overrides[health_module.check_postgres] = lambda: postgres_probe
    app.dependency_overrides[health_module.check_redis] = lambda: redis_probe
    app.dependency_overrides[get_settings] = _override_settings(timeout)
    return TestClient(app)


def test_health_returns_ok(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_200_when_all_checks_pass() -> None:
    with _make_app(_ok, _ok) as client:
        response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {"postgres": "ok", "redis": "ok"},
    }


def test_ready_returns_503_when_postgres_fails_without_leaking_details() -> None:
    async def failing() -> None:
        msg = "postgresql://vericourt:secret@db:5432/vericourt refused"
        raise RuntimeError(msg)

    with _make_app(failing, _ok) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"postgres": "failed", "redis": "ok"},
    }
    assert "secret" not in response.text


def test_ready_returns_503_when_redis_fails() -> None:
    async def failing() -> None:
        raise ConnectionError("redis down")

    with _make_app(_ok, failing) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["redis"] == "failed"


def test_ready_reports_timeout_when_probe_exceeds_limit() -> None:
    async def slow() -> None:
        await asyncio.sleep(1.0)

    with _make_app(slow, _ok, timeout=0.05) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "checks": {"postgres": "timeout", "redis": "ok"},
    }


def test_ready_runs_checks_concurrently() -> None:
    async def slow_ok() -> None:
        await asyncio.sleep(0.3)

    with _make_app(slow_ok, slow_ok, timeout=2.0) as client:
        start = time.perf_counter()
        response = client.get("/health/ready")
        elapsed = time.perf_counter() - start
    assert response.status_code == 200
    assert elapsed < 0.5


@pytest.mark.asyncio
async def test_run_check_maps_statuses() -> None:
    async def failing() -> None:
        raise ValueError("nope")

    async def slow() -> None:
        await asyncio.sleep(1.0)

    assert await health_module._run_check("a", _ok(), 1.0) == "ok"
    assert await health_module._run_check("b", failing(), 1.0) == "failed"
    assert await health_module._run_check("c", slow(), 0.05) == "timeout"


def test_probe_depends_on_lifespan_created_clients() -> None:
    app = create_app(Settings(app_env="dev", _env_file=None))
    with TestClient(app):
        assert app.state.engine is not None
        assert app.state.redis is not None
