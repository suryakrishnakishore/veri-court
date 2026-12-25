---
name: docker-compose-dev
description: Use when creating or editing Dockerfile, .dockerignore, compose.yaml, Makefile docker targets, or any container, healthcheck, port or local-infrastructure setup.
---
# Docker and Compose (VeriCourt)
- Use `docker compose` (plugin, Compose v2+ syntax). Never `docker-compose`. Never `sudo`.
  If a command needs sudo or the docker group is missing, STOP and tell the user.
- compose.yaml: top-level `name: vericourt`, no `version:` key. Services: postgres
  (pgvector/pgvector:pg16), redis (redis:7-alpine), api (build ./apps/api).
- Every infra service has a healthcheck; api uses depends_on condition: service_healthy.
- Published ports bind to 127.0.0.1 ONLY (Docker bypasses ufw). Host ports avoid the user's
  host Postgres: Postgres 5433, Redis 6380, overridable via POSTGRES_HOST_PORT / REDIS_HOST_PORT.
  Containers talk to each other on 5432/6379 using service hostnames.
- Host-run API (make api) uses localhost:5433 / localhost:6380. Containerised API uses
  postgres:5432 / redis:6379.
- Dev passwords are allowed only if commented "local development only" and the literal is
  allowlisted by regex in .gitleaks.toml. Compose must work with no .env file.
- Named volumes for DB data. Never bind-mount weights or datasets from the repo tree.
- Dockerfile: multi-stage, python:3.12-slim, uv copied from a PINNED ghcr.io/astral-sh/uv tag,
  non-root user, no secrets baked in, EXPOSE 8000. Pin base image tags (no :latest).
- .dockerignore: .git, .env*, .venv, node_modules, models, ml/weights, data, uploads, temp,
  __pycache__, *.pth, *.pt, *.safetensors.
- Use `docker compose up -d --wait` so health is enforced. Never run `down -v` without asking.
- GPU access (nvidia-container-toolkit) is NOT part of M0. Do not add GPU settings yet.
