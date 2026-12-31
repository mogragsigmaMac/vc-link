#!/usr/bin/env bash
# Start VC Link: the API, and Nginx serving frontend/dist in front of it.
# Uses systemd when vc-link-api.service is installed; otherwise local PID mode.
set -euo pipefail

# shellcheck source=deploy/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

wait_for_health() {
  for _ in $(seq 1 50); do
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

# The installed template with this checkout's paths and ports, so local runs test the real rules.
write_web_config() {
  mkdir -p "${WEB_DIR}/tmp"
  sed \
    -e "s|server 127.0.0.1:8000;|server ${HOST}:${PORT};|" \
    -e "s|listen 80;|listen 127.0.0.1:${WEB_PORT};|" \
    -e "s|server_name .*;|server_name _;|" \
    -e "s|root /opt/vc-link/frontend/dist;|root ${ROOT}/frontend/dist;|" \
    "${ROOT}/deploy/nginx-vc-link.conf" >"${WEB_DIR}/site.conf"
  cat >"${WEB_DIR}/nginx.conf" <<CONF
worker_processes 1;
pid ${WEB_PID_FILE};
error_log ${WEB_DIR}/error.log;
events { worker_connections 256; }
http {
    include /etc/nginx/mime.types;
    default_type application/octet-stream;
    access_log ${WEB_DIR}/access.log;
    client_body_temp_path ${WEB_DIR}/tmp/body;
    proxy_temp_path ${WEB_DIR}/tmp/proxy;
    fastcgi_temp_path ${WEB_DIR}/tmp/fastcgi;
    uwsgi_temp_path ${WEB_DIR}/tmp/uwsgi;
    scgi_temp_path ${WEB_DIR}/tmp/scgi;
    include ${WEB_DIR}/site.conf;
}
CONF
}

start_web() {
  local nginx
  nginx="$(PATH="$PATH:/usr/sbin" command -v nginx || true)"
  if [[ -z "$nginx" ]]; then
    echo "web: skipped, Nginx is not installed"
    return 0
  fi
  if [[ ! -f "${ROOT}/frontend/dist/index.html" ]]; then
    echo "web: skipped, run: cd frontend && npm ci && npm run build"
    return 0
  fi
  if ! running_pid "$WEB_PID_FILE" >/dev/null; then
    write_web_config
    "$nginx" -e "${WEB_DIR}/error.log" -c "${WEB_DIR}/nginx.conf"
  fi
  echo "web: ${WEB_URL}"
}

if use_systemd; then
  sudo systemctl start vc-link-api.service
  if systemctl cat nginx.service >/dev/null 2>&1; then
    sudo systemctl start nginx.service
    echo "web: nginx.service"
  fi
  wait_for_health
  exit 0
fi

mkdir -p "$RUN_DIR"

if pid="$(running_pid "$PID_FILE")"; then
  echo "status: already-running"
  echo "pid: ${pid}"
  wait_for_health
  start_web
  exit 0
fi
rm -f "$PID_FILE"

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
start_web
