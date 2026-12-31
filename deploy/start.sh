#!/usr/bin/env bash
# Start VC Link API. Uses systemd when vc-link-api.service is installed; otherwise local PID mode.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${ROOT}/.run"
PID_FILE="${RUN_DIR}/vc-link-api.pid"
LOG_FILE="${RUN_DIR}/vc-link-api.log"
HOST="${VCL_API_HOST:-127.0.0.1}"
PORT="${VCL_API_PORT:-8000}"
HEALTH_URL="http://${HOST}:${PORT}/health"

use_systemd() {
  command -v systemctl >/dev/null 2>&1 || return 1
  [[ "$(ps -p 1 -o comm= | tr -d ' ')" == "systemd" ]] || return 1
  systemctl cat vc-link-api.service >/dev/null 2>&1
}

load_env() {
  if [[ -f /etc/vc-link/vc-link.env ]]; then
    set -a
    # shellcheck disable=SC1091
    source /etc/vc-link/vc-link.env
    set +a
  elif [[ -f "${ROOT}/.env" ]]; then
    set -a
    # shellcheck disable=SC1091
    source "${ROOT}/.env"
    set +a
  fi
  export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl}"
}

wait_for_health() {
  local i
  for i in $(seq 1 50); do
    if curl -sf "$HEALTH_URL" >/dev/null 2>&1; then
      echo "status: running"
      echo "health: ${HEALTH_URL}"
      return 0
    fi
    sleep 0.2
  done
  echo "Error: API did not become healthy at ${HEALTH_URL}" >&2
  echo "Check logs: ${LOG_FILE}" >&2
  echo "Example: ./deploy/status.sh" >&2
  return 1
}

if use_systemd; then
  sudo systemctl start vc-link-api.service
  wait_for_health
  exit 0
fi

mkdir -p "$RUN_DIR"
load_env

if [[ -f "$PID_FILE" ]]; then
  old_pid="$(cat "$PID_FILE")"
  if [[ -n "$old_pid" ]] && kill -0 "$old_pid" >/dev/null 2>&1; then
    echo "status: already-running"
    echo "pid: ${old_pid}"
    wait_for_health
    exit 0
  fi
  rm -f "$PID_FILE"
fi

if [[ ! -x "${ROOT}/backend/.venv/bin/uvicorn" ]]; then
  echo "Error: backend virtualenv is missing." >&2
  echo "Example: cd backend && uv sync" >&2
  exit 1
fi

cd "${ROOT}/backend"
nohup .venv/bin/uvicorn vcl.adapters.api.app:app --host "$HOST" --port "$PORT" --workers 1 \
  >"$LOG_FILE" 2>&1 &
echo $! >"$PID_FILE"
echo "pid: $(cat "$PID_FILE")"
echo "log: ${LOG_FILE}"
wait_for_health
