# Database design

PostgreSQL, UUID primary keys throughout. 15 tables: the 13 the specification lists, plus two
without which a stated requirement has nowhere to store its state.

**Built so far: 13 of 15.** Migrations `0001` to `0009`. The table list below marks each one, so
a reader can tell what exists from what is designed.

| Migration | Tables |
|---|---|
| `0001_roles` | roles |
| `0002_auth_tables` | users, refresh_tokens, password_reset_tokens |
| `0003_customers_transactions` | customers, transactions |
| `0004_cases` | cases, case_history, idempotency_records |
| `0005_case_messages` | case_messages |
| `0006_audit_log` | audit_log |
| `0007_notifications` | notifications |
| `0008_audit_resource_type` | adds `audit_log.resource_type` |
| `0009_case_attachments` | case_attachments |
| not yet | two reporting tables |

## Why 15 and not 13

| Table | Why it exists |
|---|---|
| `refresh_tokens` | the spec requires refresh-token rotation and revocation. Rotation needs a stored hash, an expiry and a revoked flag per session — none of the 13 tables can hold that |
| `password_reset_tokens` | the spec requires single-use, expiring reset tokens. Same problem: the token must be persisted and marked used |

Both are additions, not substitutions. They are documented here because a reviewer will ask
why the count differs from the specification.

## Relationships

```
roles 1--N users 1--0..1 customers
                         |
                         +--N transactions
                         +--N cases
                                |
                                +--N case_history
                                +--N case_messages
                                +--N case_attachments
                                +--N notifications

users 1--N cases (assigned_agent_id)
users 1--N case_messages (sender_id)
users 1--N audit_log (actor_id)
users 1--N refresh_tokens
users 1--N password_reset_tokens
users 1--N idempotency_records
```

## Tables

| Table | Purpose | Key constraints |
|---|---|---|
| `roles` | the four roles | unique `name` |
| `users` | credentials and role | unique `email`, FK `role_id`, `is_active` |
| `customers` | profile | unique `user_id` |
| `transactions` | synthetic card activity | unique `transaction_reference`, FK `customer_id` |
| `cases` | disputes and service requests | unique `case_reference`, FK `customer_id`, nullable FK `transaction_id` and `assigned_agent_id` |
| `case_history` | append-only transitions | FK `case_id` |
| `case_messages` | customer-visible and internal | FK `case_id`, `visibility` |
| `case_attachments` | metadata only | FK `case_id`, `storage_key` |
| `notifications` | in-app events | FK `user_id`, nullable FK `case_id` |
| `audit_log` | append-only operations | FK `actor_id` nullable |
| `idempotency_records` | replay protection | unique `(user_id, idempotency_key)` |
| `refresh_tokens` | rotation and revocation | unique `token_hash` |
| `password_reset_tokens` | single-use reset | unique `token_hash` |

## Indexes

Named by the spec: `users.email`, `transactions.customer_id`, `transactions.transaction_date`,
`cases.customer_id`, `cases.assigned_agent_id`, `cases.status`, `cases.created_at`,
`case_history.case_id`, `case_messages.case_id`.

Added because a query needs them: `refresh_tokens.token_hash`, `password_reset_tokens.token_hash`,
`notifications.user_id`, `audit_log.created_at`.

## Rules enforced in the database, not only in code

- `cases.status` has a CHECK constraint listing the eight statuses.
- `case_messages.visibility` has a CHECK constraint: `CUSTOMER_VISIBLE` or `INTERNAL`.
- `idempotency_records` is unique on `(user_id, idempotency_key)` — the database is what makes
  replay protection real under concurrency.
- Foreign keys cascade on delete only where the child has no meaning without the parent.

## Not stored

Card numbers, CVVs, real account identifiers. The data is synthetic by construction; see
`docs/security.md` for the reasoning.
