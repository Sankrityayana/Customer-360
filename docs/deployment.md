# Deployment

Two services: the API on Render, the frontend on Vercel. The frontend proxies `/api/*` to the
API, so the browser only ever talks to one origin and the session cookies stay first-party.

Order matters: deploy the API first, because the frontend needs its URL.

## 1. API on Render

`render.yaml` at the repository root is the blueprint: **New → Blueprint**, point it at the
repository, and Render reads the build command, start command, health check and the two fixed
environment variables.

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `TRUSTED_PROXY_HOPS` | `2` — Vercel in front of Render |
| `PYTHON_VERSION` | `3.12` |
| `DATABASE_URL` | Supabase pooler, port 6543, `postgresql+psycopg://` prefix |
| `DATABASE_URL_DIRECT` | Supabase direct, port 5432 — migrations use this |
| `JWT_SECRET` | `openssl rand -hex 32` |
| `CORS_ORIGINS` | optional — leave it empty. The frontend proxies `/api`, so the browser never calls the API from another origin |
| `PROXY_SECRET` | `openssl rand -hex 24` — the same value goes to Vercel |
| `STORAGE_BACKEND` | `supabase` — a deployed instance has no durable disk, so the local backend would lose files on every restart |
| `SUPABASE_URL` | the project URL |
| `SUPABASE_SERVICE_KEY` | the service role key — it bypasses row-level security, so it lives only on Render |
| `STORAGE_BUCKET` | `case-attachments`, created as a **private** bucket |

Migrations are not run by the service. Run them once from a machine that has the repository:

```bash
python -m alembic -c backend/alembic.ini upgrade head
```

The start command binds `--host 0.0.0.0`. Without it uvicorn listens on 127.0.0.1 only: the
build succeeds, the log says "Application startup complete", and Render then reports *no open
ports detected* because nothing is listening on the interface it routes to.

Check it: `https://<api>.onrender.com/api/v1/health` returns
`{"success":true,"data":{"status":"ok"},"message":""}`.

## 2. Frontend on Vercel

Import the repository, set **Root Directory** to `frontend`, and add two environment variables:

| Variable | Value |
|---|---|
| `API_ORIGIN` | `https://<api>.onrender.com` |
| `API_PROXY_SECRET` | the same value as `PROXY_SECRET` on Render |

`API_ORIGIN` is read by `next.config.ts` when the project is built, so set it **before** the
first build and redeploy after changing it. `API_PROXY_SECRET` is read by the middleware at
request time.

Nothing to set on Render after this: the proxy keeps every request same-origin, so
`CORS_ORIGINS` is not needed. Set it only if something calls the API directly from a browser.

## 3. What the two settings do

| Setting | Why |
|---|---|
| `PROXY_SECRET` | the API refuses any request without the matching `X-Proxy-Secret`, which only the Vercel middleware adds. Without it, a direct caller could forge `X-Forwarded-For` and reset every per-address rate limit |
| `TRUSTED_PROXY_HOPS=2` | the client address is two entries back in `X-Forwarded-For` (browser → Vercel → Render). Set it to 1 and every user shares one rate-limit budget |

Both are described in `docs/security.md`. Leaving `PROXY_SECRET` unset turns the check off,
which is what local development uses.

## Attachments storage

Uploads are written to the storage backend, and only their metadata goes to Postgres. In
development `STORAGE_BACKEND=local` writes to a directory. On Render that directory is
ephemeral, so set `STORAGE_BACKEND=supabase` and create a private bucket named in
`STORAGE_BUCKET`.

The Supabase backend talks to the Storage REST API with the service key. It is written but
**not exercised by the test suite** — the sandbox has no Supabase access — so treat the first
upload on the deployed site as its first real test.

## 4. Known behaviour on the free plan

- **Cold start.** Render's free service sleeps after inactivity and takes up to about a minute
  to wake. The first request then fails, and the app shows *"Cannot reach the server"* rather
  than pretending you are signed out. Reload after the API answers `/api/v1/health`.
- **One instance.** The rate limiter is in memory, so a second instance would have its own
  budget. The free plan runs one.
- **Secrets.** `JWT_SECRET` and `PROXY_SECRET` must be generated for production; the ones used
  during development appear in the author's chat history and are not reused.
