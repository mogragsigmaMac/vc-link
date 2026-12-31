#!/usr/bin/env bash
# Idempotent local PostgreSQL role and database for VC Link.
set -euo pipefail

DB_NAME="${VCL_DB_NAME:-vcl}"
DB_USER="${VCL_DB_USER:-vcl}"
DB_PASSWORD="${VCL_DB_PASSWORD:-vcl}"
DB_HOST="${VCL_DB_HOST:-127.0.0.1}"
DB_PORT="${VCL_DB_PORT:-5432}"

if ! command -v psql >/dev/null 2>&1; then
  echo "Error: psql is not installed." >&2
  echo "Install PostgreSQL, then rerun: ./deploy/init-local-pg.sh" >&2
  exit 1
fi

start_postgres() {
  if pg_isready -h "$DB_HOST" -p "$DB_PORT" >/dev/null 2>&1; then
    return 0
  fi
  if command -v pg_ctlcluster >/dev/null 2>&1; then
    sudo pg_ctlcluster 16 main start >/dev/null 2>&1 || true
  fi
  if command -v service >/dev/null 2>&1; then
    sudo service postgresql start >/dev/null 2>&1 || true
  fi
  local i
  for i in $(seq 1 30); do
    if pg_isready -h "$DB_HOST" -p "$DB_PORT" >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.5
  done
  echo "Error: PostgreSQL is not accepting connections on ${DB_HOST}:${DB_PORT}." >&2
  echo "Start PostgreSQL, then rerun: ./deploy/init-local-pg.sh" >&2
  exit 1
}

psql_super() {
  if sudo -n -u postgres psql -v ON_ERROR_STOP=1 "$@" >/dev/null 2>&1 || sudo -u postgres psql -v ON_ERROR_STOP=1 "$@"; then
    return 0
  fi
  psql -v ON_ERROR_STOP=1 -d postgres "$@"
}

start_postgres

sudo -u postgres psql -v ON_ERROR_STOP=1 <<SQL
DO \$\$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '${DB_USER}') THEN
    CREATE ROLE ${DB_USER} LOGIN PASSWORD '${DB_PASSWORD}';
  ELSE
    ALTER ROLE ${DB_USER} WITH LOGIN PASSWORD '${DB_PASSWORD}';
  END IF;
END
\$\$;
SQL

if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='${DB_NAME}'" | grep -q 1; then
  sudo -u postgres createdb -O "${DB_USER}" "${DB_NAME}"
fi

sudo -u postgres psql -v ON_ERROR_STOP=1 -d "${DB_NAME}" <<SQL
GRANT ALL ON SCHEMA public TO ${DB_USER};
ALTER SCHEMA public OWNER TO ${DB_USER};
SQL

echo "database: ${DB_NAME}"
echo "user: ${DB_USER}"
echo "url: postgresql+psycopg://${DB_USER}:${DB_PASSWORD}@${DB_HOST}:${DB_PORT}/${DB_NAME}"
echo "status: ready"
