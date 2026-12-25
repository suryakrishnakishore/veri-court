---
name: repo-hygiene
description: Use when editing .gitignore, pre-commit config, gitleaks config, ADRs, licence files, the weights manifest, or commit conventions.
---
# Repo hygiene (VeriCourt)
- .gitignore must cover: .env*, !.env.example, .venv, node_modules, __pycache__, .mypy_cache,
  .ruff_cache, .pytest_cache, dist, coverage, models/, ml/weights/, data/, uploads/, temp/,
  *.pth, *.pt, *.safetensors, *.ckpt, *.bin, *.log, .DS_Store.
- Secret scanning: gitleaks in pre-commit and in CI. Allowlists are path-scoped, commented and minimal.
- Large files are never committed. Weights are tracked in docs/weights_manifest.csv, and storage
  moves to DVC or S3 later (ADR required).
- ADRs: docs/adr/NNNN-title.md with Status, Context, Decision, Consequences. Numbers increase
  and are never reused.
- Commit messages: conventional commits (feat:, fix:, chore:, docs:, test:, refactor:).
- Never rewrite published history without asking.
