#!/usr/bin/env bash
# Stop VC Link. Under systemd only the API stops, because Nginx may serve other sites.
set -euo pipefail

# shellcheck source=deploy/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

if use_systemd; then
  sudo systemctl stop vc-link-api.service
  echo "status: stopped"
  exit 0
fi

stop_pid_file "$WEB_PID_FILE"
if [[ ! -f "$PID_FILE" ]]; then
  echo "status: already-stopped"
  exit 0
fi
stop_pid_file "$PID_FILE"
echo "status: stopped"
