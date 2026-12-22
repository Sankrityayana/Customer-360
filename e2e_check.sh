#!/bin/bash
# Smoke test: the API and the frontend together, against a temporary SQLite database.
# It needs no Supabase project. The pytest suite is the real coverage; this proves the two
# processes talk to each other through the proxy.
export APP_ENV=test
export DATABASE_URL="sqlite:////tmp/e2e_check.db"
export JWT_SECRET="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
export CORS_ORIGINS='["http://localhost:3000"]'
rm -f /tmp/e2e_check.db /tmp/jar_e2e.txt /tmp/jar_agent.txt

cd "$(dirname "$0")" || exit 1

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

echo "== backend health =="
curl -s --max-time 5 localhost:8000/api/v1/health; echo

echo "== proxy health =="
curl -s --max-time 5 "$B/health"; echo

echo "== home page =="
curl -s --max-time 5 -o /dev/null -w "status %{http_code}\n" localhost:3000/

echo "== csrf through the proxy =="
curl -s -c /tmp/jar_e2e.txt "$B/auth/csrf" -o /tmp/csrf_e2e.json
python3 -c "
import json
body = json.load(open('/tmp/csrf_e2e.json'))
print('issued:', body['success'], 'length:', len(body['data']['csrf_token']))"

echo "== sign in as a seeded customer =="
CSRF=$(python3 -c "import json;print(json.load(open('/tmp/csrf_e2e.json'))['data']['csrf_token'])")
curl -s -b /tmp/jar_e2e.txt -c /tmp/jar_e2e.txt "$B/auth/login" -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $CSRF" -d '{"email":"priya.0@example.com","password":"demo-password-123"}' \
  -o /tmp/login_e2e.json
python3 -c "
import json
body = json.load(open('/tmp/login_e2e.json'))
print('signed in as:', body['data']['email'], body['data']['role'])"
CSRF=$(awk '/csrf_token/ {print $7}' /tmp/jar_e2e.txt | tail -1)

echo "== profile =="
curl -s -b /tmp/jar_e2e.txt "$B/customers/me" | python3 -c "
import sys, json
body = json.load(sys.stdin)['data']
print('name:', body['full_name'], '| email:', body['email'])"

echo "== transactions =="
curl -s -b /tmp/jar_e2e.txt "$B/customers/me/transactions?limit=3" | python3 -c "
import sys, json
body = json.load(sys.stdin)['data']
print('total:', body['total'], '| returned:', len(body['items']))"

echo "== cases =="
curl -s -b /tmp/jar_e2e.txt "$B/cases" | python3 -c "
import sys, json
body = json.load(sys.stdin)['data']
print('total:', body['total'], '| statuses:', sorted({i['status'] for i in body['items']}))"

echo "== ownership: another customer's transaction is a 404 =="
OTHER=$(python3 -c "
import sqlite3
con = sqlite3.connect('/tmp/e2e_check.db')
print(con.execute('select t.id from transactions t join customers c on c.id = t.customer_id '
                  'where c.full_name != \"Priya Raman\" limit 1').fetchone()[0])")
curl -s -o /dev/null -w "status %{http_code}\n" -b /tmp/jar_e2e.txt "$B/customers/me/transactions/$OTHER"

echo "== a customer cannot reach the agent routes =="
curl -s -o /dev/null -w "status %{http_code}\n" -b /tmp/jar_e2e.txt "$B/agent/queue"

echo "== sign in as the agent, read the queue =="
curl -s -c /tmp/jar_agent.txt "$B/auth/csrf" -o /tmp/csrf_agent.json
ACSRF=$(python3 -c "import json;print(json.load(open('/tmp/csrf_agent.json'))['data']['csrf_token'])")
curl -s -b /tmp/jar_agent.txt -c /tmp/jar_agent.txt "$B/auth/login" -H 'Content-Type: application/json' \
  -H "X-CSRF-Token: $ACSRF" -d '{"email":"agent@example.com","password":"demo-password-123"}' >/dev/null
ACSRF=$(awk '/csrf_token/ {print $7}' /tmp/jar_agent.txt | tail -1)
curl -s -b /tmp/jar_agent.txt "$B/agent/queue" | python3 -c "
import sys, json
body = json.load(sys.stdin)['data']
print('waiting:', body['total'], '| first:', body['items'][0]['case_reference'] if body['items'] else 'none')"

echo "== claim it =="
CASE=$(curl -s -b /tmp/jar_agent.txt "$B/agent/queue" | python3 -c "
import sys, json
items = json.load(sys.stdin)['data']['items']
print(items[0]['id'] if items else '')")
if [ -n "$CASE" ]; then
  curl -s -b /tmp/jar_agent.txt -X POST "$B/agent/cases/$CASE/claim" -H "X-CSRF-Token: $ACSRF" |
    python3 -c "
import sys, json
body = json.load(sys.stdin)['data']
print(body['case_reference'], '->', body['status'])"
fi

kill $API $WEB 2>/dev/null
sleep 1
pkill -f "next start" 2>/dev/null
pkill -f "uvicorn app.main" 2>/dev/null
