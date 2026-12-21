#!/bin/bash
export APP_ENV=test
export DATABASE_URL="sqlite:////tmp/e2e3.db"
export API_TOKEN="aaaaaaaaaaaaaaaaaaaa"
export JWT_SECRET="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
export CORS_ORIGINS='["http://localhost:3000"]'
export PYTHONPATH=backend
rm -f /tmp/e2e3.db /tmp/jar3.txt

cd /scratch/work/customer360 || exit 1

python3 - <<'PY' || exit 1
from sqlalchemy.orm import Session
import app.models.refresh, app.models.reset, app.models.role, app.models.user  # noqa: F401
from app.database.base import Base
from app.database.session import make_engine
from app.models.role import Role

engine = make_engine("sqlite:////tmp/e2e3.db")
Base.metadata.create_all(engine)
with Session(engine) as session:
    for name in ("CUSTOMER", "AGENT", "SUPERVISOR", "ADMIN"):
        session.add(Role(name=name, description=name))
    session.commit()
PY

python3 -m uvicorn app.main:app_factory --factory --port 8000 >/tmp/api3.log 2>&1 &
API=$!
sleep 5

cd /scratch/work/customer360/frontend || exit 1
API_ORIGIN=http://localhost:8000 npx next start -p 3000 >/tmp/web3.log 2>&1 &
WEB=$!
sleep 8

echo "== backend health =="
curl -s --max-time 5 localhost:8000/api/v1/health; echo

echo "== proxy health =="
curl -s --max-time 5 localhost:3000/api/v1/health; echo

echo "== home page =="
curl -s --max-time 5 -o /tmp/home3.html -w "status %{http_code}\n" localhost:3000/
grep -o "Checking session\|Sign in\|Create an account" /tmp/home3.html | sort -u

echo "== csrf through the proxy =="
curl -s --max-time 5 -c /tmp/jar3.txt localhost:3000/api/v1/auth/csrf -o /tmp/csrf.json
python3 - <<'PY'
import json
body = json.load(open("/tmp/csrf.json"))
print("csrf endpoint success:", body.get("success"))
print("token length:", len(body.get("data", {}).get("csrf_token", "")))
PY

CSRF=$(python3 -c "import json;print(json.load(open('/tmp/csrf.json'))['data']['csrf_token'])")

echo "== register through the proxy =="
curl -s --max-time 5 -b /tmp/jar3.txt -c /tmp/jar3.txt localhost:3000/api/v1/auth/register \
  -H 'Content-Type: application/json' -H "X-CSRF-Token: $CSRF" \
  -d '{"email":"e2e@example.com","password":"a-long-password-1"}' | head -c 200; echo

echo "== login through the proxy =="
curl -s --max-time 5 -b /tmp/jar3.txt -c /tmp/jar3.txt localhost:3000/api/v1/auth/login \
  -H 'Content-Type: application/json' -H "X-CSRF-Token: $CSRF" \
  -d '{"email":"e2e@example.com","password":"a-long-password-1"}' | head -c 200; echo

echo "== me with the cookie =="
curl -s --max-time 5 -b /tmp/jar3.txt localhost:3000/api/v1/auth/me | head -c 200; echo

kill $API $WEB 2>/dev/null
sleep 1
pkill -f "next start" 2>/dev/null
pkill -f "uvicorn app.main" 2>/dev/null
