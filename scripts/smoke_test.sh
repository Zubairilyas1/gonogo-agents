#!/usr/bin/env bash
# Smoke test after a deploy (Z25): every service answers /ready inside the cluster,
# and the public API accepts one /validate through the ingress.
#   bash scripts/smoke_test.sh
# Env: CONTEXT (kubectl context), BASE_URL (ingress, default http://localhost:8080/api).
set -uo pipefail

NS=idea-validator
# Services with /ready on port 8000 (the UI is checked through the ingress below).
SERVICES="${SERVICES:-verdict gateway orchestrator ideation critic kb analyst validators tools scouts agentops}"
BASE_URL="${BASE_URL:-http://localhost:8080/api}"
k() { kubectl ${CONTEXT:+--context "$CONTEXT"} "$@"; }
# python3 in Jenkins/Linux, python on Windows Git Bash.
PY="${PYTHON:-$(command -v python3 || command -v python)}"
failures=0

pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; failures=$((failures + 1)); }

# 1. /ready of every service, called from inside the gateway pod (cluster DNS).
for svc in $SERVICES; do
  if k -n "$NS" exec deploy/gateway -- python -c \
      "import urllib.request; urllib.request.urlopen('http://${svc}:8000/ready', timeout=5)" \
      >/dev/null 2>&1; then
    pass "${svc} /ready"
  else
    fail "${svc} /ready"
  fi
done

# 2. The UI is served through the ingress at / (it has no /ready of its own).
ui_base="${BASE_URL%/api}"
if [[ "$(curl -s -o /dev/null -w '%{http_code}' "$ui_base/")" == "200" ]]; then
  pass "ui / through the ingress"
else
  fail "ui / through the ingress"
fi

# 3. One validate through the public ingress: register, log in, profile, validate.
email="smoke-$(date +%s)-$RANDOM@example.com"
password="smoke-test-password-123"
json='content-type: application/json'
curl -fsS -X POST "$BASE_URL/auth/register" -H "$json" \
  -d "{\"email\":\"$email\",\"password\":\"$password\"}" >/dev/null || fail "register"
token="$(curl -fsS -X POST "$BASE_URL/auth/login" -H "$json" \
  -d "{\"email\":\"$email\",\"password\":\"$password\"}" \
  | "$PY" -c "import json,sys; print(json.load(sys.stdin)['access_token'])" 2>/dev/null)"
if [[ -z "$token" ]]; then
  fail "login"
else
  auth="Authorization: Bearer $token"
  curl -fsS -X PUT "$BASE_URL/profile" -H "$json" -H "$auth" \
    -d '{"skills":["python"],"hours_per_week":10,"weeks_available":6,"team_size":2,"compute":"laptop","goal":"portfolio"}' \
    >/dev/null && pass "profile" || fail "profile"
  status="$(curl -s -o /dev/null -w '%{http_code}' -X POST "$BASE_URL/validate" -H "$json" -H "$auth" \
    -d '{"title":"Smoke test idea","text":"A revision planner for university students."}')"
  [[ "$status" == "202" ]] && pass "validate accepted (202)" || fail "validate returned $status"
fi

if [[ $failures -gt 0 ]]; then
  echo "smoke test failed: $failures check(s)"
  exit 1
fi
echo "smoke test passed"
