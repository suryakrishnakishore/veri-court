from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from vericourt.core.config import Settings
from vericourt.main import create_app


@pytest.mark.integration
def test_health_ready_against_real_postgres_and_redis() -> None:
    # APP_ENV=test and both service URLs are provided by `make check-integration`
    # (or the CI api job's service containers).
    settings = Settings(app_env="test", _env_file=None)
    with TestClient(create_app(settings)) as client:
        health = client.get("/health")
        ready = client.get("/health/ready")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert ready.status_code == 200
    assert ready.json() == {
        "status": "ready",
        "checks": {"postgres": "ok", "redis": "ok"},
    }
