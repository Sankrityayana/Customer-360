# Security

What this application does about the obvious attacks, what it deliberately does not do, and
where the gaps are. Written so a reviewer can check each claim against a test.

Every statement below names the test that would fail if the behaviour regressed.

## Authentication

| Decision | Why | Test |
|---|---|---|
| Argon2id password hashing | memory-hard, so a stolen hash is expensive to attack | `test_the_password_is_never_stored_in_plaintext` |
| Access token in an httpOnly cookie | JavaScript cannot read it, so an XSS bug cannot exfiltrate it | `test_the_access_cookie_is_httponly` |
| Refresh token in a cookie scoped to `/api/v1/auth` | it is sent to the two endpoints that need it and nowhere else | `test_the_refresh_cookie_is_httponly_and_scoped` |
| `SameSite=Lax`, `Secure` outside development | blocks cross-site writes while allowing normal navigation | code review of `_set_session` |
| Refresh rotation | a stolen refresh token is usable once; the replay fails | `test_refresh_rotates_and_the_old_token_dies` |
| Logout revokes server-side | clearing a cookie is not a logout | `test_logout_revokes_the_refresh_token` |
| Password change revokes every session | a reset must not leave the attacker's session alive | `test_a_password_change_revokes_existing_sessions` |
| Identical message for unknown email and wrong password | telling them apart enumerates valid accounts | `test_wrong_credentials_say_the_same_thing_as_an_unknown_email` |
| Unknown email on reset request returns the same 200 | otherwise the endpoint is an account-existence oracle | `test_a_reset_request_for_an_unknown_email_leaks_nothing` |

Refresh and reset tokens are random 48-byte values, stored as SHA-256 digests. Only the digest
is in the database, so a database leak does not yield usable sessions.

## CSRF

Cookies travel automatically, so any page on another origin can cause a request. The defence is
a double-submit token: a readable `csrf_token` cookie plus a matching `X-CSRF-Token` header,
compared with `secrets.compare_digest` on every non-GET request.

| Claim | Test |
|---|---|
| a write without the header is refused | `test_a_write_without_the_csrf_header_is_refused` |
| a header that does not match the cookie is refused | `test_a_csrf_header_that_does_not_match_the_cookie_is_refused` |
| a first-time visitor can obtain a token before their first write | `test_a_first_time_visitor_can_obtain_a_csrf_token` |
| the token rotates on every session response | `test_login_sets_three_cookies` |

The token rotates on login and refresh, so a client must re-read the cookie after signing in.
The frontend does this at request time (`ensureCsrf` in `lib/session.ts`).

## Authorisation

| Rule | Test |
|---|---|
| a customer id comes from the session, never from the request | `test_a_customer_sees_only_their_own_transactions` |
| another customer's row is a 404, not a 403 | `test_another_customers_transaction_is_a_404` |
| a dispute cannot target another customer's transaction | `test_a_dispute_against_another_customers_transaction_is_a_404` |
| role gates exist and refuse the wrong role | `test_a_customer_cannot_reach_an_agent_route` |

A 404 rather than a 403 is deliberate: confirming that someone else's row exists is itself a
disclosure.

## Input handling

| Rule | Test |
|---|---|
| a profile update cannot change email, role or active state | `test_a_profile_update_cannot_change_identity_fields` |
| an invalid status, date range or page size is refused | `test_an_unknown_status_is_refused`, `test_an_inverted_date_range_is_refused`, `test_the_limit_is_capped` |
| a case transition outside the state machine is refused | `test_an_invalid_transition_is_refused` |
| a closed case cannot be modified | `test_a_closed_case_cannot_change` |
| a replayed idempotency key returns the original response | `test_an_idempotency_key_returns_the_original_case` |
| the same key with a different body is a conflict | `test_the_same_key_with_a_different_body_is_a_conflict` |

## Rate limiting

| Endpoint | Budget | Window | Key |
|---|---|---|---|
| `POST /auth/register` | 10 sign-ups | 1 hour | the calling address |
| `POST /auth/login` | 5 failures | 5 minutes | the email being tried |
| `POST /auth/login` | 20 failures | 5 minutes | the calling address |
| `POST /auth/password-reset/request` | 5 requests | 1 hour | the email being tried |
| `POST /auth/password-reset/request` | 20 requests | 1 hour | the calling address |

Only failed sign-ins count, and a success clears the budget, so a typo costs one attempt rather
than locking a real user out for five minutes. A rejected attempt is not recorded, so hammering
the endpoint cannot extend the lockout for ever.

| Claim | Test |
|---|---|
| six wrong passwords give 429 | `test_repeated_failed_logins_are_rate_limited` |
| a correct password clears the budget | `test_a_successful_login_clears_the_failure_budget` |
| one account being attacked does not lock another | `test_the_limit_is_per_account_not_global` |
| reset requests are capped | `test_reset_requests_are_rate_limited` |
| the window expires | `test_the_window_counts_events_inside_it` |
| one password tried across many accounts is capped | `test_failures_spread_across_accounts_still_hit_an_address_limit` |
| reset requests from one address are capped | `test_reset_requests_from_one_address_are_capped_across_accounts` |
| sign-ups from one address are capped | `test_registration_is_rate_limited_per_address` |

The address comes from `X-Forwarded-For`, counting back `TRUSTED_PROXY_HOPS` entries: 1 behind
the Next dev server, **2 in production (Vercel -> Render)**. Using the peer address instead
would give every caller the proxy's address and turn a per-caller budget into one shared one,
so one attacker could lock everybody out.

**The header is only as trustworthy as the route to the API.** The Render service has its own
public URL, so a direct caller could send `X-Forwarded-For: <anything>` and get a fresh budget
per request. That is closed by `PROXY_SECRET`: when it is set the API refuses any request
without the matching `X-Proxy-Secret`, which only the frontend's middleware adds. Health stays
open so uptime checks keep working.

| Claim | Test |
|---|---|
| a direct caller is refused | `test_a_direct_caller_without_the_secret_is_refused` |
| the frontend header is accepted | `test_the_frontend_header_is_accepted` |
| a wrong secret is refused | `test_a_wrong_secret_is_refused` |
| health answers without it | `test_health_still_answers_without_the_secret` |
| unset means off, for local work | `test_the_check_is_off_when_no_secret_is_set` |

The secret is a shared static value: rotate it by changing it in both places at once.

## Attachments

| Rule | How |
|---|---|
| type | allow-list of five content types; anything else is a 422 |
| size | 5 MB cap; larger is a 413 |
| name | the uploaded filename is kept for display only — the stored key is generated, so `../` cannot reach the filesystem |
| storage | bytes live outside the database: a local directory in development, a private Supabase Storage bucket in production |
| download | always `Content-Disposition: attachment` with `X-Content-Type-Options: nosniff`, so a stored file cannot run in the app's origin |
| access | the customer sees only their own cases; an agent only the cases assigned to them |

## Not implemented — stated plainly

The audit log records logins, case creation, status changes, assignments, escalations,
internal notes, resolution decisions, role changes and activations. Its rows carry a resource
type. Case-level history stays in `case_history`.

Both services send a Content-Security-Policy, `X-Content-Type-Options`, `X-Frame-Options`,
`Referrer-Policy` and `Permissions-Policy`. The frontend policy allows `'unsafe-inline'` for
scripts because Next injects its own bootstrap script; a nonce would tighten it further and is
not built.

| Gap | Consequence | Where it is planned |
|---|---|---|
| **Rate limiting is per process** | the limiter is in memory, so two API instances each get their own budget; a shared store is the fix if the API ever runs more than one worker | noted, not scheduled |
| **No email delivery** | reset tokens are returned in the response outside production and must be copied by hand | not scheduled |
| **Attachments are not scanned** | uploads are limited to PDF, PNG, JPEG, TXT and CSV up to 5 MB and are always served as a download with `nosniff`, but the bytes are not inspected for malware | not scheduled |
| **The local `.env` holds development values** | production runs on freshly generated `JWT_SECRET` and `PROXY_SECRET` set in Render; the local ones must not be reused if the API is ever pointed at the production database | noted |

## Secrets

No secret is committed. `.env` is ignored, `.env.example` holds placeholders, and a test
asserts that no file in the repository matches the shape of a key:

- `test_no_secret_is_committed` scans every file in the working tree — database URLs, hex
  secrets of 48 characters or more, and JWT-shaped strings — so a value left untracked but
  ready for the next `git add -A` is caught too.

The `JWT_SECRET` currently in use was generated for a development database and appears in
the author's chat history. Rotate them before deploying anywhere public.
