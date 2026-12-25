---
name: ci-github-actions
description: Use when creating or editing GitHub Actions workflows, CI jobs, service containers or CI caching.
---
# CI (GitHub Actions)
- Jobs: secrets (gitleaks), api, web, docker (build only, no push), openapi-drift.
- CI runs the same commands as `make check`. If CI and local differ, fix the Makefile, not CI.
- api job: astral-sh/setup-uv, `uv sync --frozen`, then ruff, mypy and pytest. Postgres and Redis
  run as service containers for integration tests.
- web job: pnpm/action-setup, `pnpm install --frozen-lockfile`, lint, typecheck, test, build.
- openapi-drift: regenerate openapi.json and the TS schema, then `git diff --exit-code`.
  Fails if the committed files are stale.
- Pin third-party actions to a major version. Set `permissions:` to least privilege per job.
- No `continue-on-error` on quality gates. No secrets echoed in logs.
- Gitleaks on a personal account runs with GITHUB_TOKEN; organisation accounts may need a licence key.
