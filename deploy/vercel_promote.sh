# shellcheck shell=bash
# promote <deployment-url>: make it the production deployment. "Already current" counts as success
# (Vercel auto-assigns the domain unless a rollback disabled auto-assignment); anything else fails.
promote() {
  local out
  if out=$(vercel promote "$1" --yes --token="$VERCEL_TOKEN" 2>&1); then
    echo "promoted $1"
  elif grep -q "already the current production deployment" <<<"$out"; then
    echo "already production: $1"
  else
    echo "$out"
    return 1
  fi
}
