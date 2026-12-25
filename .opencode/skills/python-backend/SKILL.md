---
name: python-backend
description: Use when creating or changing FastAPI code, settings, health checks, error handling, middleware or backend tests in apps/api.
---
# Python backend (VeriCourt)
- Layout: src/vericourt/{core,api,modules}. Routers are thin; logic lives in modules/.
- Settings: pydantic-settings only, via a cached get_settings(). Nothing else reads os.environ.
  Startup must fail with a clear message on invalid config.
- Async endpoints never run blocking code (torch, OCR, ASR, big PDFs). Those go to the worker
  queue from M1 on. Use run_in_threadpool only for short sync calls.
- Errors: raise AppError(code, message, status). A global handler returns
  {"error": {"code", "message", "request_id"}}. Never return tracebacks. 500s log the traceback
  server-side and return a generic message.
- Request IDs: accept an inbound X-Request-ID matching ^[A-Za-z0-9-]{8,64}$, else generate one.
  Echo it in the response header and in every log line.
- Dependencies (DB engine, Redis client) are created in lifespan, closed on shutdown, and
  injected with Depends. Tests override them with dependency_overrides.
- Tests: pytest + httpx.AsyncClient with ASGITransport. Real-service tests carry the
  `integration` marker.
- Commands: `uv run ruff check`, `uv run ruff format --check`, `uv run mypy src`, `uv run pytest`.
- Never add a dependency without a licence entry in docs/LICENSES.md.
