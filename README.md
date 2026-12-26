# VeriCourt

VeriCourt is a case workspace for Indian criminal advocates, focused on electronic-evidence-heavy matters (cheating, cyber-fraud, forgery, cheque dishonour under BNS/BNSS/BSA and related acts). It secures evidence (hashing, custody log, signed reports), triages evidence authenticity with calibrated and honest indicators, researches law with verifiable citations, and helps prepare cases.

## Prerequisites

- Docker and Docker Compose
- Python 3.12 (managed via uv)
- Node.js LTS and pnpm
- uv, make, git

## Quick start

```bash
make dev-infra   # start Postgres and Redis in Docker
make migrate     # apply database migrations as owner
make api         # run backend on :8000 with reload
make web         # run frontend on :5173
make check       # lint, types and tests
```

All rights reserved. Licence TBD.
