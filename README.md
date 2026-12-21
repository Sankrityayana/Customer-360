# Customer 360

Service and dispute management for a synthetic financial-services customer base. A customer
raises a dispute against one of their transactions; an agent investigates; a supervisor
assigns and approves; every state change is recorded.

Independent educational project. Not affiliated with any financial institution, and it never
touches real accounts, cards or payments.

**Status:** phase 1 of 9 — foundation. Nothing is deployed yet.

## What works today

| | |
|---|---|
| Backend | FastAPI app factory, settings that refuse to boot misconfigured, one response envelope, error handlers |
| Database | Alembic chain, `roles` table seeded with the four roles |
| Frontend | Next.js + TypeScript, one page that calls `/api/v1/health` through the proxy |
| CI | ruff, migration compile, pytest, `tsc --noEmit`, `next build` |

## What it will do

| Portal | Who | What |
|---|---|---|
| Customer | account holder | profile, transactions, raise a dispute or request, track it |
| Agent | support | assigned cases, internal notes, request information, propose resolution |
| Supervisor | team lead | assign, escalate, approve, workload, metrics |
| Admin | operations | users, roles, audit log |

## What it will not do

- No real bank connections, card numbers or payments — synthetic data only
- No claim of affiliation with any institution
- No microservices, queues or Kubernetes; a modular monolith, deliberately
- No email delivery in the first release; notifications are in-app
- No ML or automated dispute decisions

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2 |
| Database | PostgreSQL (Supabase), attachments in Supabase Storage |
| Frontend | Next.js, TypeScript strict, Tailwind |
| Tests | pytest, HTTPX |
| CI | GitHub Actions |

## Run it

Backend:

```bash
pip install -r backend/requirements.txt
cp .env.example .env      # fill DATABASE_URL, DATABASE_URL_DIRECT, API_TOKEN, JWT_SECRET

PYTHONPATH=backend python -m alembic -c backend/alembic.ini upgrade head
PYTHONPATH=backend python -m uvicorn app.main:app_factory --factory --reload
```

Frontend:

```bash
cd frontend
npm install
cp .env.example .env.local   # API_ORIGIN
npm run dev
```

The frontend proxies `/api/*` to the backend, so cookies stay first-party and no CORS or
third-party-cookie rules apply.

## Tests

```bash
pip install pytest ruff
pytest
ruff check backend && ruff format --check backend
```

## Layout

```
backend/app/{api,core,models,repositories,schemas,services,middleware}
backend/alembic/versions
backend/tests
frontend/{app,lib}
docs/{architecture,database-design}.md
```

## Documentation

- `docs/architecture.md` — layers, request path, and the decisions behind them
- `docs/database-design.md` — 15 tables, relationships, indexes, and why two were added

## Limitations

Phase 1 of 9. Authentication, cases, and every portal are not built yet. The table above is
the contract; this section shrinks each phase.
