# Demo script

Eight minutes, one browser, four accounts. Every account and every case below comes from the
seed; nothing is typed live except a description.

## Before the session

| When | Do |
|---|---|
| 15 minutes before | `curl https://<api>.onrender.com/api/v1/health` — wakes Render and proves the API is up |
| 10 minutes before | Sign in once as each of the four accounts, then sign out |
| 5 minutes before | Reload the frontend so the session is fresh |

The API sleeps after about 15 minutes idle on the free plan. The health check above is what
wakes it; the first request after a pause can take up to a minute.

If the data looks wrong, reseed — this erases the cases and rebuilds the same ones:

```bash
python backend/scripts/seed_demo.py --reset
```

## The run

All four accounts use the password `demo-password-123`.

### 0:00 — Frame it (30 seconds)

> "Customer 360: a customer raises a dispute, support works it, a supervisor sees the board, an
> admin manages the accounts. Four roles, one application, everything on one screen."

### 0:30 — Customer raises a dispute (90 seconds)

Sign in as `priya.0@example.com`.

1. **Transactions** — point at the list: 24 synthetic transactions, GBP, statuses.
2. Open one and **raise a dispute** with category *Unrecognised transaction*.
3. Type the description and submit. The button is disabled while the request is in flight, so
   a double click sends one request.

> "Two layers: the button locks while it is sending, and the request carries an idempotency
> key. If the same key ever reaches the API twice — a retry after a dropped connection — the
> second call returns the original case instead of creating a duplicate."

The second click does nothing on purpose; do not promise a visible duplicate. If you want to
show the key working, mention it rather than clicking twice.

### 2:00 — Agent claims and works it (90 seconds)

Sign in as `agent@example.com` in a **private window** (or a second browser).

The session is a cookie: every window of the same browser shares it, so signing in as the agent
in a normal second window would sign Priya out and the next step would show the wrong person.

1. **Agent queue** — the new case is there with the others.
2. **Claim** it. Point at the status badge.
3. Move it to **Under review**, add an **internal note** — it is marked internal.

> "The claim is conditional: two agents clicking at once cannot both get it — the database
> decides, not the browser."

### 3:30 — Customer sees the update (45 seconds)

Back to Priya's normal window, reload the case.

> "Same case, same history: the status change and the note are on the timeline, and the
> internal note is not visible to the customer."

### 4:15 — Supervisor sees the board (60 seconds)

Sign in as `supervisor@example.com`, open **Analytics**.

- Cases by status — every status is listed, including the empty ones.
- By agent — open and resolved per agent.
- **Median resolution 12.0 h** — fifty-five seeded cases are resolved, from 2 h to 48 h.

> "Median and 90th percentile, not an average: one case left open for a week drags an average
> anywhere."

### 5:15 — Admin changes a role and proves it was recorded (75 seconds)

Sign in as `admin@example.com`, open **Admin**.

1. Change `agent@example.com` to **Supervisor**.
2. Open **Audit log** — `Role Changed AGENT -> SUPERVISOR` is there.
3. Try to change your own role — it refuses.

> "You cannot demote yourself: locking the last admin out has no recovery path. And a refused
> change leaves no audit row — the log records what happened, not what was attempted."

### 6:30 — Security in one minute

> "Session cookies are httpOnly, rotated on every refresh, and the API refuses any caller that
> did not come through the frontend. Sign-in is rate limited per account and per address. The
> audit log records every role change."

### 7:30 — Close

> "Four roles, one database, a test for every guard, deployed free. The limits are written
> down in the README rather than hidden."

## If something goes wrong

| What you see | What happened | What to do |
|---|---|---|
| "Cannot reach the server" | Render is asleep | `curl` the health endpoint, wait, reload |
| A 502 on any request | same | same |
| "Too many sign-in attempts" | the login rate limit, 5 failures per account | wait five minutes, or use another account |
| The queue is empty | the seed was never run against this database | `python backend/scripts/seed_demo.py` |
| Priya's window shows the agent | both accounts were signed in in the same browser | sign the agent in from a private window |
| A role change is refused | self-change and no-op changes are refused by design | that is the demo, not a fault |

## What not to claim

- No attachments, no notifications, no email delivery — designed, not built.
- The rate limiter is per process: one instance only.
- Nothing has been tested at mobile width.
