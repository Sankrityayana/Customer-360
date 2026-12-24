# Architecture

A modular monolith. One deployable backend, one deployable frontend, one database.

**Built so far: phases 1 to 9.** Customer, agent, supervisor and admin portals exist end to
end, with analytics, an audit log, notifications and security headers. Attachments are designed
here but not built; each section below says which it is.

## Why a monolith

The spec fixes this and gives the reasons: easier to debug, easier to test, less deployment
surface, clear module boundaries. For a single-developer capstone it is also the only shape
that can be finished and defended.

## Layers

```
Browser
  |  first-party cookies, because /api is proxied
  v
Next.js  (Vercel)
  |  rewrite /api/* -> API_ORIGIN
  v
FastAPI  (Render)
  |
  +-- api/          HTTP translation: parse, authorise, call a service, return the envelope
  +-- services/     business rules: transitions, ownership, visibility, idempotency
  +-- (queries live in services/ for now; a repositories/ layer arrives when the
      agent portal adds enough query surface to justify it)
  +-- models/       SQLAlchemy tables
  v
PostgreSQL (Supabase)
  |
  +-- Supabase Storage: attachment bytes, referenced by case_attachments.storage_key
```

## The rule that holds it together

**Nothing above the service layer imports FastAPI.** `services/` receives plain values and a
session, returns plain values or raises `ApiError`. That is what makes the business rules
testable in milliseconds without an HTTP client, and it is the reason 80% coverage on
business logic is reachable rather than aspirational.

## Request path

1. `api/` validates the body with a Pydantic schema.
2. The auth dependency resolves the user from the cookie and loads their role.
3. The route calls a service function.
4. The service enforces the rule — ownership, transition, visibility — and raises `ApiError`
   on violation.
5. The repository performs the query.
6. The route wraps the result in `success(data)`.

Every failure leaves through one of three handlers and arrives as the same envelope shape.

## Cross-cutting decisions

| Concern | Decision | Reason |
|---|---|---|
| Auth transport | httpOnly cookies | localStorage is XSS-readable; the spec forbids it |
| Cookie scope | first-party via rewrite | third-party cookies are being blocked by browsers |
| CSRF | token on state-changing requests | cookies alone are replayable from another origin |
| Idempotency | one decorator on POST | remembering per endpoint fails by endpoint 12 |
| Status rules | one dict, not `if/else` | testable, and it cannot drift from the diagram |
| Attachments | Supabase Storage | survives redeploys; keeps blobs out of Postgres |
| Connection pool | 5 + 2 overflow, pre-ping | free-tier connection cap |

## What is deliberately absent

Microservices, queues, Kubernetes, caching layers, an ORM abstraction over the ORM. Each
would add a failure mode without adding a demonstrated skill.
