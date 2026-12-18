#!/usr/bin/env bash
# Quick health check for the Pine demo stack.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

LOG_DIR="$ROOT/.pine_state/logs"
fail=0

check_url() {
  local label="$1"
  local url="$2"
  if curl -fsS -o /dev/null "$url" 2>/dev/null; then
    echo "ok    $label  $url"
  else
    echo "FAIL  $label  $url"
    fail=1
  fi
}

check_url "mcp" "http://127.0.0.1:8000/health"
check_url "monitor" "http://127.0.0.1:8100/status"
check_url "web" "http://127.0.0.1:8200/"
check_url "scam" "http://127.0.0.1:8300/"

AGENT_LOG="$LOG_DIR/agent.log"
if [[ -f "$AGENT_LOG" ]] && grep -q "registered worker" "$AGENT_LOG" 2>/dev/null; then
  echo "ok    agent  registered worker (in $AGENT_LOG)"
else
  echo "FAIL  agent  no 'registered worker' in ${AGENT_LOG:-missing}"
  fail=1
fi

if [[ "$fail" -ne 0 ]]; then
  echo
  echo "demo stack unhealthy — run scripts/demo-up.sh (or check .pine_state/logs/)"
  exit 1
fi

echo
echo "all checks passed"
