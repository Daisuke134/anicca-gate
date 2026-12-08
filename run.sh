#!/usr/bin/env bash
# anicca-gate launcher (sanbou-box-1, tailnet only). Secrets come from the ONE store
# (1Password via team/scripts/secret.py) and are exported to the child only. Values are
# never echoed, never logged, never written to disk.
set -euo pipefail

# cron runs with a minimal PATH; `op` and `secret.py`'s helpers live in ~/.local/bin.
export PATH="/home/box/.local/bin:/usr/local/bin:/usr/bin:/bin:${PATH:-}"

GATE_DIR="/workspace/anicca-gate"
OPS_DIR="${ANICCA_OPS_DIR:-/workspace/anicca-ops-main}"
SECRET_PY="$OPS_DIR/team/scripts/secret.py"
LOG_DIR="/workspace/logs"
LOG="$LOG_DIR/anicca-gate.log"
mkdir -p "$LOG_DIR"

# 1Password write/read token (read suffices for get). Kept in the 0600 token file.
export OP_SERVICE_ACCOUNT_TOKEN="${OP_SERVICE_ACCOUNT_TOKEN:-$(cat /home/box/.config/anicca/op-service-account-token 2>/dev/null)}"

# fetch_secret <secret.py-name> <secret.py-field> <op://ref>
# Prefer a direct `op read` (authoritative, ~1s, bypasses secret.py's cached-index /
# stale-429-backoff path that can wrongly report a fresh item as "not found"), then fall
# back to secret.py so this keeps working if `op` is unavailable on the host.
fetch_secret() {
  local name="$1" field="$2" ref="$3" val=""
  val="$(op read "$ref" 2>/dev/null || true)"
  if [ -z "$val" ]; then
    rm -f "${SECRETS_CACHE:-/workspace/.secrets}/op-429-until" 2>/dev/null || true
    for _ in 1 2 3; do
      val="$(/usr/bin/python3 "$SECRET_PY" get "$name" "$field" 2>/dev/null || true)"
      [ -n "$val" ] && break
      sleep 2
    done
  fi
  printf '%s' "$val"
}

GATE_PASSWORD="$(fetch_secret gate-password password op://Agents-Shared/gate-password/password)"
OPENROUTER_API_KEY="$(fetch_secret openrouter-anicca-manager-product api_key op://Agents-Shared/openrouter-anicca-manager-product/api_key)"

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

# Best-effort tailnet exposure (tailnet only, never Funnel). Idempotent: skip when the
# :8765 TCP forward already exists. Runs before exec so a tailscaled restart that drops
# the serve config is repaired on the next self-repair tick. Failure never blocks the app.
TS="/home/box/ts/tailscale"
TS_SOCK="--socket=/home/box/ts/ts.sock"
if [ -x "$TS" ] && ! "$TS" $TS_SOCK serve status 2>/dev/null | grep -q '8765'; then
  "$TS" $TS_SOCK serve --bg --tcp=8765 127.0.0.1:8765 >>"$LOG" 2>&1 || true
fi

cd "$GATE_DIR"
exec /usr/bin/python3 "$GATE_DIR/app.py" >>"$LOG" 2>&1
