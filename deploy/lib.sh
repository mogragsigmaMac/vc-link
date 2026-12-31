# Shared by start.sh, stop.sh, and status.sh. Source it; do not run it.
# shellcheck shell=bash

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# Read settings before deriving addresses from them, so ports set in the file take effect.
load_env() {
  local file
  for file in "${VCL_ENV_FILE:-}" /etc/vc-link/vc-link.env "${ROOT}/.env"; do
    if [[ -n "$file" && -r "$file" ]]; then
      set -a
      # shellcheck disable=SC1090
      source "$file"
      set +a
      break
    fi
  done
  export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl}"
}

load_env

RUN_DIR="${VCL_RUN_DIR:-${ROOT}/.run}"
PID_FILE="${RUN_DIR}/vc-link-api.pid"
LOG_FILE="${RUN_DIR}/vc-link-api.log"
HOST="${VCL_API_HOST:-127.0.0.1}"
PORT="${VCL_API_PORT:-8000}"
HEALTH_URL="http://${HOST}:${PORT}/health"

# Local PID mode runs its own unprivileged Nginx from the production template.
WEB_PORT="${VCL_WEB_PORT:-8080}"
WEB_URL="http://127.0.0.1:${WEB_PORT}"
WEB_DIR="${RUN_DIR}/nginx"
WEB_PID_FILE="${WEB_DIR}/nginx.pid"

# An explicit VCL_RUN_DIR asks for a separate local instance next to the installed service.
use_systemd() {
  [[ -z "${VCL_RUN_DIR:-}" ]] || return 1
  command -v systemctl >/dev/null 2>&1 || return 1
  [[ "$(ps -p 1 -o comm= | tr -d ' ')" == "systemd" ]] || return 1
  systemctl cat vc-link-api.service >/dev/null 2>&1
}

running_pid() {
  local pid
  [[ -f "$1" ]] || return 1
  pid="$(cat "$1")"
  [[ -n "$pid" ]] && kill -0 "$pid" >/dev/null 2>&1 && echo "$pid"
}

# Stop the process in a PID file, escalating to SIGKILL after five seconds.
stop_pid_file() {
  local pid
  if pid="$(running_pid "$1")"; then
    kill "$pid" >/dev/null 2>&1 || true
    for _ in $(seq 1 50); do
      kill -0 "$pid" >/dev/null 2>&1 || break
      sleep 0.1
    done
    pkill -P "$pid" >/dev/null 2>&1 || true
    kill -9 "$pid" >/dev/null 2>&1 || true
  fi
  rm -f "$1"
}
