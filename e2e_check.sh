#!/bin/bash
# Smoke test: the API and the frontend together, against a temporary SQLite database.
# It needs no Supabase project. The pytest suite is the real coverage; this proves the two
# processes talk to each other through the proxy, and it fails when any step disagrees.
export APP_ENV=test
export DATABASE_URL="sqlite:////tmp/e2e_check.db"
export JWT_SECRET="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
export CORS_ORIGINS='["http://localhost:3000"]'
rm -f /tmp/e2e_check.db /tmp/jar_e2e.txt /tmp/jar_agent.txt /tmp/jar_admin.txt /tmp/jar_sup.txt

cd "$(dirname "$0")" || exit 1

FAILED=0

# Printing a status is not a test: a regression that returns 403 where 200 was expected would
# print 403 and exit 0. Every step compares against what it must be.
expect() {
  label=$1
  actual=$2
  wanted=$3
  if [ "$actual" = "$wanted" ]; then
    echo "ok   $label"
  else
    echo "FAIL $label: wanted [$wanted], got [$actual]"
    FAILED=1
  fi
}

status_of() {
  curl -s -o /dev/null -w "%{http_code}" --max-time 5 "$@"
}

json() {
  python3 -c "import json,sys; print(eval(sys.argv[1]))" "$1"
}

python3 backend/scripts/seed_demo.py --url "sqlite:////tmp/e2e_check.db" --reset >/dev/null 2>&1 || {
  echo "seed failed"
  exit 1
}
python3 -m uvicorn app.main:app_factory --factory --app-dir backend --port 8000 >/tmp/api_e2e.log 2>&1 &
API=$!
sleep 5

cd frontend || exit 1
API_ORIGIN=http://localhost:8000 npx next start -p 3000 >/tmp/web_e2e.log 2>&1 &
WEB=$!
for _ in $(seq 1 20); do
  sleep 1
  code=$(curl -s -o /dev/null -w "%{http_code}" --max-time 3 localhost:3000/ 2>/dev/null)
  [ "$code" = "200" ] && break
done
cd ..

B=http://localhost:3000/api/v1

expect "backend health" "$(status_of localhost:8000/api/v1/health)" "200"
expect "proxy health" "$(status_of "$B/health")" "200"
expect "home page" "$(status_of localhost:3000/)" "200"

# The security headers are set by Next and by the API; the proxy must pass them through.
expect "the home page sends a content security policy" \
  "$(curl -s -D - -o /dev/null --max-time 5 localhost:3000/ | grep -ci "content-security-policy")" "1"
expect "the api sends a content security policy" \
  "$(curl -s -D - -o /dev/null --max-time 5 localhost:8000/api/v1/health | grep -ci "content-security-policy")" "1"

curl -s -c /tmp/jar_e2e.txt "$B/auth/csrf" -o /tmp/csrf_e2e.json
expect "csrf token issued" "$(python3 -c "import json;print(len(json.load(open('/tmp/csrf_e2e.json'))['data']['csrf_token']))")" "64"

CSRF=$(python3 -c "import json;print(json.load(open('/tmp/csrf_e2e.json'))['data']['csrf_token'])")
curl -s -b /tmp/jar_e2e.txt -c /tmp/jar_e2e.txt "$B/auth/login" -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" -d '{"email":"priya.0@example.com","password":"demo-password-123"}' \
  -o /tmp/login_e2e.json
expect "sign in as the seeded customer" \
  "$(json "json.load(open('/tmp/login_e2e.json'))['data']['role']")" "CUSTOMER"
CSRF=$(awk '/csrf_token/ {print $7}' /tmp/jar_e2e.txt | tail -1)

expect "profile name" \
  "$(curl -s -b /tmp/jar_e2e.txt "$B/customers/me" | json "json.load(sys.stdin)['data']['full_name']")" \
  "Priya Raman"
expect "transactions total" \
  "$(curl -s -b /tmp/jar_e2e.txt "$B/customers/me/transactions?limit=3" | json "json.load(sys.stdin)['data']['total']")" \
  "24"
expect "cases total" \
  "$(curl -s -b /tmp/jar_e2e.txt "$B/cases" | json "json.load(sys.stdin)['data']['total']")" \
  "1"

OTHER=$(python3 -c "
import sqlite3
con = sqlite3.connect('/tmp/e2e_check.db')
print(con.execute('select t.id from transactions t join customers c on c.id = t.customer_id '
                  'where c.full_name != \"Priya Raman\" limit 1').fetchone()[0])")
expect "another customer's transaction is a 404" \
  "$(status_of -b /tmp/jar_e2e.txt "$B/customers/me/transactions/$OTHER")" "404"
expect "a customer cannot reach the agent routes" \
  "$(status_of -b /tmp/jar_e2e.txt "$B/agent/queue")" "403"

curl -s -c /tmp/jar_agent.txt "$B/auth/csrf" -o /tmp/csrf_agent.json
ACSRF=$(python3 -c "import json;print(json.load(open('/tmp/csrf_agent.json'))['data']['csrf_token'])")
curl -s -b /tmp/jar_agent.txt -c /tmp/jar_agent.txt "$B/auth/login" -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $ACSRF" -d '{"email":"agent@example.com","password":"demo-password-123"}' >/dev/null
ACSRF=$(awk '/csrf_token/ {print $7}' /tmp/jar_agent.txt | tail -1)

expect "the agent queue has twenty-five waiting cases" \
  "$(curl -s -b /tmp/jar_agent.txt "$B/agent/queue" | json "json.load(sys.stdin)['data']['total']")" "25"
CASE=$(curl -s -b /tmp/jar_agent.txt "$B/agent/queue" | python3 -c "
import sys, json
items = json.load(sys.stdin)['data']['items']
print(items[0]['id'] if items else '')")
if [ -n "$CASE" ]; then
  expect "claiming sets ASSIGNED" \
    "$(curl -s -b /tmp/jar_agent.txt -X POST "$B/agent/cases/$CASE/claim" -H "X-CSRF-Token: $ACSRF" |
      json "json.load(sys.stdin)['data']['status']")" "ASSIGNED"
fi

expect "an agent cannot reach the admin routes" \
  "$(status_of -b /tmp/jar_agent.txt "$B/admin/users")" "403"

curl -s -c /tmp/jar_admin.txt "$B/auth/csrf" -o /tmp/csrf_admin.json
MCSRF=$(python3 -c "import json;print(json.load(open('/tmp/csrf_admin.json'))['data']['csrf_token'])")
curl -s -b /tmp/jar_admin.txt -c /tmp/jar_admin.txt "$B/auth/login" -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $MCSRF" -d '{"email":"admin@example.com","password":"demo-password-123"}' >/dev/null
MCSRF=$(awk '/csrf_token/ {print $7}' /tmp/jar_admin.txt | tail -1)

expect "admin lists every account" \
  "$(curl -s -b /tmp/jar_admin.txt "$B/admin/users?limit=20" | json "json.load(sys.stdin)['data']['total']")" \
  "258"

AGENT_ID=$(curl -s -b /tmp/jar_admin.txt "$B/admin/users?search=agent@" | python3 -c "
import sys, json
print(json.load(sys.stdin)['data']['items'][0]['id'])")
expect "admin changes the agent's role" \
  "$(curl -s -b /tmp/jar_admin.txt -X PATCH "$B/admin/users/$AGENT_ID/role" -H 'Content-Type: application/json' \
      -H "X-CSRF-Token: $MCSRF" -d '{"role":"SUPERVISOR"}' |
      json "json.load(sys.stdin)['data']['role']")" "SUPERVISOR"
# The audit log now holds logins and case events too, so the check names the action.
expect "the audit log records the role change" \
  "$(curl -s -b /tmp/jar_admin.txt "$B/admin/audit" | json "sum(1 for r in json.load(sys.stdin)['data']['items'] if r['action'] == 'ROLE_CHANGED')")" \
  "1"
expect "the audit row is a role change" \
  "$(curl -s -b /tmp/jar_admin.txt "$B/admin/audit" | json "[r for r in json.load(sys.stdin)['data']['items'] if r['action'] == 'ROLE_CHANGED'][0]['detail']")" \
  "AGENT -> SUPERVISOR"

ME=$(curl -s -b /tmp/jar_admin.txt "$B/admin/users?search=admin@" | python3 -c "
import sys, json
print(json.load(sys.stdin)['data']['items'][0]['id'])")
expect "an admin cannot change their own role" \
  "$(status_of -b /tmp/jar_admin.txt -X PATCH "$B/admin/users/$ME/role" -H 'Content-Type: application/json' \
      -H "X-CSRF-Token: $MCSRF" -d '{"role":"AGENT"}')" "409"

curl -s -c /tmp/jar_sup.txt "$B/auth/csrf" -o /tmp/csrf_sup.json
SCSRF=$(python3 -c "import json;print(json.load(open('/tmp/csrf_sup.json'))['data']['csrf_token'])")
curl -s -b /tmp/jar_sup.txt -c /tmp/jar_sup.txt "$B/auth/login" -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $SCSRF" -d '{"email":"supervisor@example.com","password":"demo-password-123"}' >/dev/null

expect "the supervisor reads the board" \
  "$(status_of -b /tmp/jar_sup.txt "$B/analytics/summary")" "200"
expect "the board counts the seeded cases" \
  "$(curl -s -b /tmp/jar_sup.txt "$B/analytics/summary" | json "sum(r['count'] for r in json.load(sys.stdin)['data']['by_status'])")" \
  "200"
expect "the seeded resolution time is 12.0 h" \
  "$(curl -s -b /tmp/jar_sup.txt "$B/analytics/summary" | json "json.load(sys.stdin)['data']['resolution']['median_hours']")" \
  "12.0"
expect "the volume covers fourteen days" \
  "$(curl -s -b /tmp/jar_sup.txt "$B/analytics/summary" | json "len(json.load(sys.stdin)['data']['volume'])")" \
  "14"

# The role is read from the database on every request: the same cookie gains and loses the
# board without signing in again.
expect "the promotion took effect on the agent's next request" \
  "$(status_of -b /tmp/jar_agent.txt "$B/analytics/summary")" "200"
curl -s -b /tmp/jar_admin.txt -X PATCH "$B/admin/users/$AGENT_ID/role" -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $MCSRF" -d '{"role":"AGENT"}' >/dev/null
expect "demoting again takes the board away from the same session" \
  "$(status_of -b /tmp/jar_agent.txt "$B/analytics/summary")" "403"
expect "the audit log has both role changes" \
  "$(curl -s -b /tmp/jar_admin.txt "$B/admin/audit" | json "sum(1 for r in json.load(sys.stdin)['data']['items'] if r['action'] == 'ROLE_CHANGED')")" \
  "2"
# Four accounts sign in during this run: customer, agent, admin, supervisor.
expect "every sign-in is audited" \
  "$(curl -s -b /tmp/jar_admin.txt "$B/admin/audit" | json "sum(1 for r in json.load(sys.stdin)['data']['items'] if r['action'] == 'LOGIN')")" \
  "4"

kill $API $WEB 2>/dev/null
sleep 1
pkill -f "next start" 2>/dev/null
pkill -f "uvicorn app.main" 2>/dev/null

if [ "$FAILED" -ne 0 ]; then
  echo "smoke test failed"
  exit 1
fi
echo "smoke test passed"
