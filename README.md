# Customer 360

Service and dispute management for a synthetic financial-services customer base. A customer
raises a dispute against one of their transactions; an agent investigates; a supervisor
assigns and approves; every state change is recorded.

Independent educational project. Not affiliated with any financial institution, and it never
touches real accounts, cards or payments.

**Status:** phase 9 of 9 — all four portals built, supervisor analytics included, deployed on Vercel (frontend) and Render (API); see `docs/deployment.md`.

## What works today

| Area | State |
|---|---|
| Auth | register, login, refresh rotation, logout, password reset, role gate, CSRF |
| Customer profile | read and update name and phone; email and role are not editable |
| Transactions | list, search, status filter, pagination, detail; ownership enforced |
| Cases | raise a dispute or service request, list, detail, full history timeline |
| Idempotency | a retried submission returns the original case, not a second one |
| Agent portal | queue, conditional claim, status moves, customer replies and internal notes |
| Supervisor portal | team cases, assign and reassign, escalate, approve or reject a resolution |
| Notifications | in-app, written on submit, assignment, status change, reply |
| Admin portal | user list and search, role change, activate/deactivate, audit log |
| Audit log | login, case created, status change, assignment, escalation, internal note, resolution decision, role change |
| Security headers | CSP and the usual framing and sniffing headers on both services |
| Supervisor analytics | cases by status, workload per agent, median and p90 resolution time, 14-day volume |
| Rate limiting | per account and per address on login, registration and password reset |
| Deployment | Render for the API, Vercel for the frontend, `PROXY_SECRET` between them |
| UI | app shell with navigation, light palette, status badges, empty and error states |
| Seed data | deterministic synthetic customers, merchants, amounts and dates |
| CI | ruff, migration compile, pytest, `tsc --noEmit`, eslint, `next build`, CSS check |

**13 of 15 tables, 41 endpoints, 17 pages.**

## What it will do

| Portal | Who | What | State |
|---|---|---|---|
| Customer | account holder | profile, transactions, raise and track a case | **built** |
| Agent | support | queue, claim, transition, internal notes | **built** |
| Admin | admin | users, roles, activate/deactivate, audit log | **built** |
| Supervisor | team lead | team cases, assign and reassign, escalate, approve or reject a resolution, analytics | **built** |

## What it will not do

- No real bank connections, card numbers or payments — synthetic data only
- No claim of affiliation with any institution
- No microservices, queues or Kubernetes; a modular monolith, deliberately
- No email delivery in the first release; reset tokens are shown in development only
- No ML or automated dispute decisions

## Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2 |
| Database | PostgreSQL (Supabase); attachments would go in Supabase Storage — not built |
| Frontend | Next.js, TypeScript strict, Tailwind |
| Tests | pytest, HTTPX |
| CI | GitHub Actions |

## Run it

```bash
pip install -r backend/requirements-dev.txt
cp .env.example .env
```

Fill these in `.env` — the first three are required:

| Variable | How to get it |
|---|---|
| `DATABASE_URL` | Supabase, pooler port 6543, prefixed `postgresql+psycopg://` |
| `DATABASE_URL_DIRECT` | the same, port 5432 — migrations use this one |
| `JWT_SECRET` | `openssl rand -hex 32` |
| `PROXY_SECRET` | optional; set it in production so only the frontend can reach the API |

Then, from the repository root:

```bash
python -m alembic -c backend/alembic.ini upgrade head
python -m uvicorn app.main:app_factory --factory --app-dir backend --port 8000
```

```bash
cd frontend && npm install && API_ORIGIN=http://localhost:8000 npm run dev
```

`API_ORIGIN` belongs to the frontend, so it goes inline as above or in `frontend/.env.local`
(copy `frontend/.env.example`). Next.js reads `.env` from `frontend/`, not from the repository
root, so putting it in the root `.env` has no effect.

Open `http://localhost:3000`. The frontend proxies `/api/*` to the backend, so cookies stay
first-party and no CORS or third-party-cookie rules apply.

Do not source `.env` into the shell: bash strips the quotes around `CORS_ORIGINS`, which is
JSON, and the app then refuses to start. The app reads `.env` itself.

## Demo data

```bash
python backend/scripts/seed_demo.py --reset
```

`--reset` drops and recreates the tables, so it erases existing rows. The same seed always
produces the same data. The script reads the database from `.env`, so no shell variable is
needed; pass `--url` only to point it somewhere else.

By default it creates **250 customers, 6,000 transactions, 200 cases and 8 staff accounts** —
about 30 seconds, most of it password hashing. Every size is a flag:

| Flag | Default | Meaning |
|---|---|---|
| `--customers` | 250 | unique customers, each with a name, phone and email |
| `--per-customer` | 24 | transactions per customer |
| `--cases` | 200 | cases, spread across the eight statuses |
| `--agents` | 6 | agent accounts; plus one supervisor and one admin |

Customer accounts are `first.index@example.com` — `priya.0@example.com` through
`kofi.249@example.com` — all with the password `demo-password-123`.

| Account | Password | Role |
|---|---|---|
| `agent@example.com` … `agent6@example.com` | `demo-password-123` | AGENT |
| `supervisor@example.com` | `demo-password-123` | SUPERVISOR |
| `admin@example.com` | `demo-password-123` | ADMIN |

Merchants, amounts and dates are shaped to look like a real card statement: weighted merchant
mix, amounts with pence, six months of activity, a small share of pending and reversed rows.

The 200 cases are split by a fixed mix — 25 `SUBMITTED`, 25 `ASSIGNED`, 35 `UNDER_REVIEW`,
25 `AWAITING_CUSTOMER`, 20 `ESCALATED`, 30 `RESOLVED`, 15 `REJECTED`, 25 `CLOSED` — created
evenly across the last twelve days, dealt round-robin to the six agents, each with history
rows and, for the ones in review, an internal note. Resolution times run from 2 h to 48 h and
never land in the future.

## Tests

```bash
python -m pytest
ruff check backend && ruff format --check backend
cd frontend && npm test && npx tsc --noEmit && npm run lint && npm run build
```

Most tests run on SQLite. `test_postgres_analytics.py` starts a bundled Postgres (`pgserver`,
a dev requirement) and runs the analytics queries there: SQLite accepts comparisons Postgres
rejects, and one such comparison returned a 500 in production while every SQLite test passed.

Every security claim in `docs/security.md` names the test that would fail if it regressed, and
a test asserts that every document referenced in the code exists.

`e2e_check.sh` starts the API and the frontend against a temporary SQLite database, seeds it,
and walks login, profile, transactions, cases and ownership. It needs no Supabase project.

## Layout

```
backend/app/{api,core,models,schemas,services,database}
backend/alembic/versions     0001 roles, 0002 auth, 0003 customers, 0004 cases
backend/scripts              seed_demo.py
backend/tests
frontend/app                 routes
frontend/components          app shell and UI primitives
frontend/lib                 api client, formatters, session helpers
docs                         architecture, database design, security
```

## Documentation

- `docs/architecture.md` — layers, request path, decisions; each section marked built or planned
- `docs/database-design.md` — the 15 tables, 13 of them built
- `docs/security.md` — every security decision, its test, and the gaps
- `docs/demo-script.md` — the eight-minute walkthrough, with the accounts and the recovery steps

## Limitations

- Deployment is live on the free tiers, so the API sleeps when idle and the first request can take a minute
- Rate limiting is per process, so two API workers would each get their own budget
- Attachment content is not scanned: type and size are checked, the bytes are not
- Nothing has been exercised at mobile width
