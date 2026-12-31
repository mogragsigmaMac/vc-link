#!/usr/bin/env bash
# Stop VC Link API. Uses systemd when available; otherwise local PID mode.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_FILE="${ROOT}/.run/vc-link-api.pid"

use_systemd() {
  command -v systemctl >/dev/null 2>&1 || return 1
  [[ "$(ps -p 1 -o comm= | tr -d ' ')" == "systemd" ]] || return 1
  systemctl cat vc-link-api.service >/dev/null 2>&1
}

if use_systemd; then
  sudo systemctl stop vc-link-api.service
  echo "status: stopped"
  exit 0
fi

if [[ ! -f "$PID_FILE" ]]; then
  echo "status: already-stopped"
  exit 0
fi

pid="$(cat "$PID_FILE")"
if [[ -n "$pid" ]] && kill -0 "$pid" >/dev/null 2>&1; then
  kill "$pid" >/dev/null 2>&1 || true
  for _ in $(seq 1 50); do
    if ! kill -0 "$pid" >/dev/null 2>&1; then
      break
    fi
    sleep 0.1
  done
  if kill -0 "$pid" >/dev/null 2>&1; then
    kill -9 "$pid" >/dev/null 2>&1 || true
  fi
fi

# uvicorn --workers 1 may leave a child; reap any leftover listener on the pid.
if [[ -n "$pid" ]]; then
  pkill -P "$pid" >/dev/null 2>&1 || true
fi

rm -f "$PID_FILE"
echo "status: stopped"
