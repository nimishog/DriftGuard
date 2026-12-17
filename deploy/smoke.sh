#!/usr/bin/env bash
# Post-deploy smoke tests (used by CI after every deploy; also runnable by hand).
#
#   deploy/smoke.sh backend  <api-url>        health + a real prediction (tolerates a cold start)
#   deploy/smoke.sh frontend <site-url>       /, /app and the JS bundle they reference
#
# SMOKE_FORCE_FAIL=1 makes the check fail on purpose (used by the rollback drill).
set -euo pipefail

fail() { echo "::error::smoke test failed: $*"; exit 1; }
[ "${SMOKE_FORCE_FAIL:-0}" = "1" ] && fail "forced failure (rollback drill)"

backend() {
  local api=${1%/} body ok=0
  for _ in 1 2 3 4 5 6; do  # the first call after an update is a Lambda cold start
    if body=$(curl -sS --fail --max-time 60 "$api/health/status"); then ok=1; break; fi
    sleep 10
  done
  [ "$ok" = 1 ] || fail "$api/health/status unreachable"
  python3 - "$body" <<'PY' || fail "unhealthy status"
import json, sys
d = json.loads(sys.argv[1])
assert d["model_version"], d
assert d["redis"] == "up", d
print(f"health ok: serving {d['model_version']}, redis {d['redis']}, state {d['pipeline_state']}")
PY
  body=$(curl -sS --fail --max-time 30 -X POST "$api/predict" -H 'content-type: application/json' \
    -d '{"amount":120,"tenure":30,"velocity":6,"balance":1800,"channel":"web","hour":13,"request_id":"smoke-test"}') ||
    fail "POST /predict failed"
  python3 - "$body" <<'PY' || fail "bad prediction response"
import json, sys
d = json.loads(sys.argv[1])
assert d["prediction"] in (0, 1) and 0 <= d["probability"] <= 1 and d["model_version"], d
print(f"predict ok: class {d['prediction']} p={d['probability']:.3f} from {d['model_version']}")
PY
}

frontend() {
  local site=${1%/} html asset code
  for path in / /app; do
    code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 "$site$path")
    [ "$code" = 200 ] || fail "$site$path returned $code"
    echo "route ok: $path"
  done
  html=$(curl -sS --max-time 30 "$site/app")
  grep -q 'id="root"' <<<"$html" || fail "index.html has no app root"
  asset=$(grep -oE '/assets/[^"]+\.js' <<<"$html" | head -1)
  [ -n "$asset" ] || fail "no JS bundle referenced"
  code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 30 "$site$asset")
  [ "$code" = 200 ] || fail "$asset returned $code"
  echo "bundle ok: $asset"
}

case "${1:-}" in
  backend) backend "${2:?api url}" ;;
  frontend) frontend "${2:?site url}" ;;
  *) sed -n '2,8p' "$0"; exit 1 ;;
esac
