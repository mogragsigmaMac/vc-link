#!/usr/bin/env bash
# Report whether the VC Link API and web server are up. Exits 1 when the API is stopped.
set -euo pipefail

# shellcheck source=deploy/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

if use_systemd; then
  systemctl --no-pager --full status vc-link-api.service || true
  echo "web: nginx.service $(systemctl is-active nginx.service || true)"
  exit 0
fi

if ! pid="$(running_pid "$PID_FILE")"; then
  echo "status: stopped"
  exit 1
fi
echo "status: running"
echo "pid: ${pid}"
if curl -sf "$HEALTH_URL" >/dev/null 2>&1; then
  echo "health: ok"
else
  echo "health: unreachable"
fi
if ! running_pid "$WEB_PID_FILE" >/dev/null; then
  echo "web: stopped"
elif curl -sf "${WEB_URL}/" >/dev/null 2>&1; then
  echo "web: ${WEB_URL}"
else
  echo "web: unreachable"
fi
