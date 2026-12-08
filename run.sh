#!/usr/bin/env bash
# anicca-gate launcher (sanbou-box-1, tailnet only). Secrets come from the ONE store
# (1Password via team/scripts/secret.py) and are exported to the child only. Values are
# never echoed, never logged, never written to disk.
set -euo pipefail

GATE_DIR="/workspace/anicca-gate"
OPS_DIR="${ANICCA_OPS_DIR:-/workspace/anicca-ops-main}"
SECRET_PY="$OPS_DIR/team/scripts/secret.py"
LOG_DIR="/workspace/logs"
LOG="$LOG_DIR/anicca-gate.log"
mkdir -p "$LOG_DIR"

# 1Password write/read token (read suffices for get). Kept in the 0600 token file.
export OP_SERVICE_ACCOUNT_TOKEN="${OP_SERVICE_ACCOUNT_TOKEN:-$(cat /home/box/.config/anicca/op-service-account-token 2>/dev/null)}"

# fetch_secret <secret.py-args...> ; falls back to a direct `op read` when secret.py
# trips on a stale 429 backoff (it then wrongly reports the fresh item as "not found").
fetch_secret() {
  local args=("$@") val="" opref=""
  rm -f "${SECRETS_CACHE:-/workspace/.secrets}/op-429-until" 2>/dev/null || true
  for _ in 1 2 3; do
    val="$(/usr/bin/python3 "$SECRET_PY" get "${args[@]}" 2>/dev/null || true)"
    [ -n "$val" ] && { printf '%s' "$val"; return 0; }
    sleep 2
  done
  case "${args[0]}:${args[1]:-}" in
    gate-password:password) opref="op://Agents-Shared/gate-password/password" ;;
    openrouter-anicca-manager-product:api_key) opref="op://Agents-Shared/openrouter-anicca-manager-product/api_key" ;;
  esac
  if [ -n "$opref" ]; then val="$(op read "$opref" 2>/dev/null || true)"; fi
  printf '%s' "$val"
}

GATE_PASSWORD="$(fetch_secret gate-password password)"
OPENROUTER_API_KEY="$(fetch_secret openrouter-anicca-manager-product api_key)"

if [ -z "${GATE_PASSWORD:-}" ]; then
  echo "$(date -Is) FATAL: gate-password empty, refusing to start" >>"$LOG"
  exit 1
fi

export HOST="127.0.0.1"
export PORT="8765"
export GATE_PASSWORD
export OPENROUTER_API_KEY
export GATE_MODEL="${GATE_MODEL:-deepseek/deepseek-v4.1-flash}"
export GATE_MAX_DRAFTS="${GATE_MAX_DRAFTS:-8}"
export GATE_MAX_N="${GATE_MAX_N:-60}"
export GATE_MAX_ROUNDS="${GATE_MAX_ROUNDS:-4}"
export GATE_MAX_SEEDS="${GATE_MAX_SEEDS:-3}"

cd "$GATE_DIR"
exec /usr/bin/python3 "$GATE_DIR/app.py" >>"$LOG" 2>&1
