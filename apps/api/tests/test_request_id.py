from __future__ import annotations

import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from vericourt.api.middleware import validate_request_id
from vericourt.core.config import Settings
from vericourt.core.errors import AppError
from vericourt.main import create_app

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def test_validate_request_id_accepts_valid() -> None:
    assert validate_request_id("req-1234abcd") == "req-1234abcd"
    assert validate_request_id("A" * 64) == "A" * 64


def test_validate_request_id_rejects_invalid() -> None:
    assert UUID_RE.match(validate_request_id(None))
    assert UUID_RE.match(validate_request_id("short"))
    assert UUID_RE.match(validate_request_id("bad id with spaces"))
    assert UUID_RE.match(validate_request_id("has_underscore"))
    assert UUID_RE.match(validate_request_id("a" * 65))


def test_valid_request_id_is_echoed(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "req-1234abcd"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "req-1234abcd"


def test_invalid_request_id_is_replaced_with_uuid(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "bad id!"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] != "bad id!"
    assert UUID_RE.match(response.headers["X-Request-ID"])


def test_missing_request_id_is_generated(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert UUID_RE.match(response.headers["X-Request-ID"])


def test_404_uses_error_envelope(client: TestClient) -> None:
    response = client.get("/nope", headers={"X-Request-ID": "req-notfound1"})
    assert response.status_code == 404
    assert response.headers["X-Request-ID"] == "req-notfound1"
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Not Found",
            "request_id": "req-notfound1",
        }
    }


def test_app_error_uses_error_envelope() -> None:
    app = create_app(Settings(app_env="dev", _env_file=None))

    @app.get("/conflict")
    async def conflict() -> None:
        raise AppError(code="conflict", message="Already exists", status_code=409)

    with TestClient(app) as client:
        response = client.get("/conflict", headers={"X-Request-ID": "req-conflict1"})
    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "conflict",
            "message": "Already exists",
            "request_id": "req-conflict1",
        }
    }


def test_validation_error_uses_error_envelope() -> None:
    app: FastAPI = create_app(Settings(app_env="dev", _env_file=None))

    @app.get("/items/{item_id}")
    async def item(item_id: int) -> dict[str, int]:
        return {"item_id": item_id}

    with TestClient(app) as client:
        response = client.get("/items/not-an-int", headers={"X-Request-ID": "req-validate1"})
    assert response.status_code == 422
    assert response.json() == {
        "error": {
            "code": "validation_error",
            "message": "Request validation failed",
            "request_id": "req-validate1",
        }
    }


def test_unhandled_exception_returns_generic_500_with_request_id() -> None:
    app = create_app(Settings(app_env="dev", _env_file=None))

    @app.get("/boom")
    async def boom() -> None:
        msg = "secret internal detail"
        raise RuntimeError(msg)

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/boom", headers={"X-Request-ID": "req-500-test"})
    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "req-500-test"
    assert response.json() == {
        "error": {
            "code": "internal_error",
            "message": "Internal server error",
            "request_id": "req-500-test",
        }
    }
    assert "secret internal detail" not in response.text
