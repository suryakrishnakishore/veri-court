"""Pydantic models for API responses — appear in OpenAPI and generated TS types."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

CheckStatus = Literal["ok", "failed", "timeout"]


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ReadyResponse(BaseModel):
    status: Literal["ready"] = "ready"
    checks: dict[str, CheckStatus]


class NotReadyResponse(BaseModel):
    """503 response listing which checks failed or timed out."""

    status: Literal["not_ready"] = "not_ready"
    checks: dict[str, CheckStatus]


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
