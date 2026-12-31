#!/usr/bin/env bash
# Report VC Link API status.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="${ROOT}/.run/vc-link-api.pid"
HOST="${VCL_API_HOST:-127.0.0.1}"
PORT="${VCL_API_PORT:-8000}"

use_systemd() {
  command -v systemctl >/dev/null 2>&1 || return 1
  [[ "$(ps -p 1 -o comm= | tr -d ' ')" == "systemd" ]] || return 1
  systemctl cat vc-link-api.service >/dev/null 2>&1
}

if use_systemd; then
  systemctl --no-pager --full status vc-link-api.service || true
  exit 0
fi

if [[ -f "$PID_FILE" ]]; then
  pid="$(cat "$PID_FILE")"
  if [[ -n "$pid" ]] && kill -0 "$pid" >/dev/null 2>&1; then
    echo "status: running"
    echo "pid: ${pid}"
    if curl -sf "http://${HOST}:${PORT}/health" >/dev/null 2>&1; then
      echo "health: ok"
    else
      echo "health: unreachable"
    fi
    exit 0
  fi
fi

echo "status: stopped"
exit 1
