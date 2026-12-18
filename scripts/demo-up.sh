#!/usr/bin/env bash
# Start the full Pine demo stack for OpenScreen recording (replay mode, female agent).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

STATE_DIR="$ROOT/.pine_state"
LOG_DIR="$STATE_DIR/logs"
PID_FILE="$STATE_DIR/demo.pids"

# Ports must be free so health checks hit *this* stack, not leftovers.
DEMO_PORTS=(8000 8100 8200 8300)

if [[ ! -f "$ROOT/.venv/bin/activate" ]]; then
  echo "error: missing .venv — create it and pip install -r requirements.txt" >&2
  exit 1
fi

# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"

# Agent = female (sophie). Male narration for the video is separate (see record-pine-demo.sh).
export PINE_VOICE=sophie
export DEMO_MODE=replay

mkdir -p "$LOG_DIR"

if [[ -f "$PID_FILE" ]]; then
  echo "error: $PID_FILE exists — run scripts/demo-down.sh first" >&2
  exit 1
fi

port_pids() {
  local port="$1"
  # macOS/BSD lsof: PIDs listening on TCP port
  lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null | sort -u || true
}

require_ports_free() {
  local busy=0
  local port pids
  for port in "${DEMO_PORTS[@]}"; do
    pids="$(port_pids "$port")"
    if [[ -n "$pids" ]]; then
      echo "error: port $port already in use (pid(s): $(echo "$pids" | tr '\n' ' '))" >&2
      busy=1
    fi
  done
  if [[ "$busy" -ne 0 ]]; then
    echo "error: free demo ports first — run scripts/demo-down.sh (cleans leftovers by port)" >&2
    exit 1
  fi
}

cleanup_on_fail() {
  echo "error: demo-up failed — tearing down partial start" >&2
  "$ROOT/scripts/demo-down.sh" || true
}

assert_pids_alive() {
  local name pid line
  while IFS=: read -r name pid || [[ -n "${name:-}" ]]; do
    [[ -z "${name:-}" ]] && continue
    if ! kill -0 "$pid" 2>/dev/null; then
      echo "error: $name (pid $pid) exited early — see $LOG_DIR/${name}.log" >&2
      return 1
    fi
  done <"$PID_FILE"
}

require_ports_free

: >"$PID_FILE"
trap cleanup_on_fail ERR

start_bg() {
  local name="$1"
  shift
  local log="$LOG_DIR/${name}.log"
  : >"$log"
  echo "starting $name → $log"
  nohup "$@" >"$log" 2>&1 &
  local pid=$!
  echo "${name}:${pid}" >>"$PID_FILE"
}

start_bg mcp python -m mcp_server.server
start_bg monitor python -m monitor.app
start_bg agent python -m app.agent dev
start_bg web python -m web.server
start_bg scam python -m http.server 8300 --bind 127.0.0.1 --directory "$ROOT/demo/scam-page"

wait_url() {
  local url="$1"
  local label="$2"
  local i
  for i in $(seq 1 60); do
    assert_pids_alive
    if curl -fsS -o /dev/null "$url" 2>/dev/null; then
      echo "ok  $label  $url"
      return 0
    fi
    sleep 0.5
  done
  echo "error: timed out waiting for $label ($url)" >&2
  return 1
}

wait_agent() {
  local log="$LOG_DIR/agent.log"
  local i
  for i in $(seq 1 90); do
    assert_pids_alive
    if [[ -f "$log" ]] && grep -q "registered worker" "$log" 2>/dev/null; then
      echo "ok  agent  registered worker"
      return 0
    fi
    sleep 0.5
  done
  echo "error: timed out waiting for agent 'registered worker' (see $log)" >&2
  return 1
}

echo "waiting for health…"
wait_url "http://127.0.0.1:8000/health" "mcp"
wait_url "http://127.0.0.1:8100/status" "monitor"
wait_url "http://127.0.0.1:8200/" "web"
wait_url "http://127.0.0.1:8300/" "scam"
wait_agent
assert_pids_alive

trap - ERR

echo
echo "Pine demo up (PINE_VOICE=$PINE_VOICE DEMO_MODE=$DEMO_MODE)"
echo "  dashboard  http://127.0.0.1:8200/   (browser window title: Pine)"
echo "  scam page  http://127.0.0.1:8300/"
echo "  pids       $PID_FILE"
echo "  logs       $LOG_DIR/"
echo "Next: open the dashboard, then scripts/record-pine-demo.sh"
