#!/usr/bin/env bash
# Stop the Pine demo stack started by demo-up.sh.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

STATE_DIR="$ROOT/.pine_state"
PID_FILE="$STATE_DIR/demo.pids"
DEMO_PORTS=(8000 8100 8200 8300)

stop_pid() {
  local name="$1"
  local pid="$2"
  if [[ -z "$pid" ]] || ! [[ "$pid" =~ ^[0-9]+$ ]]; then
    return 0
  fi
  if ! kill -0 "$pid" 2>/dev/null; then
    echo "already stopped  $name ($pid)"
    return 0
  fi
  echo "stopping $name ($pid)"
  kill -TERM "$pid" 2>/dev/null || true
  local i
  for i in $(seq 1 20); do
    if ! kill -0 "$pid" 2>/dev/null; then
      return 0
    fi
    sleep 0.25
  done
  echo "force kill $name ($pid)"
  kill -KILL "$pid" 2>/dev/null || true
}

if [[ -f "$PID_FILE" ]]; then
  while IFS=: read -r name pid || [[ -n "${name:-}" ]]; do
    [[ -z "${name:-}" ]] && continue
    stop_pid "$name" "${pid:-}"
  done <"$PID_FILE"
  rm -f "$PID_FILE"
else
  echo "no $PID_FILE — nothing to stop from demo-up"
fi

# Free demo ports even if PIDs were lost (stale listeners from a prior failed up).
for port in "${DEMO_PORTS[@]}"; do
  pids="$(lsof -nP -iTCP:"$port" -sTCP:LISTEN -t 2>/dev/null | sort -u || true)"
  if [[ -z "$pids" ]]; then
    continue
  fi
  while IFS= read -r pid; do
    [[ -z "$pid" ]] && continue
    echo "freeing port $port (pid $pid)"
    kill -TERM "$pid" 2>/dev/null || true
    for _ in $(seq 1 20); do
      if ! kill -0 "$pid" 2>/dev/null; then
        break
      fi
      sleep 0.25
    done
    if kill -0 "$pid" 2>/dev/null; then
      echo "force kill port $port (pid $pid)"
      kill -KILL "$pid" 2>/dev/null || true
    fi
  done <<<"$pids"
done

# Best-effort: clear monitor incident / price overrides if the service is still up.
if curl -fsS -o /dev/null -X POST "http://127.0.0.1:8100/reset" 2>/dev/null; then
  echo "ok  monitor reset"
else
  echo "skip monitor reset (service not reachable)"
fi

echo "Pine demo down"
