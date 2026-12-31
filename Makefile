SHELL := /bin/bash
ROOT := $(abspath .)
BACKEND := $(ROOT)/backend
FRONTEND := $(ROOT)/frontend
export PATH := $(HOME)/.local/bin:$(PATH)
export DATABASE_URL ?= postgresql+psycopg://vcl:vcl@127.0.0.1:5432/vcl

.PHONY: verify e2e db-up backend-install frontend-install backend-verify frontend-verify schema-check

verify: db-up backend-install frontend-install backend-verify frontend-verify

# Real-browser smoke tests. Needs Nginx and `npx playwright install --with-deps chromium`.
e2e: backend-install frontend-install
	cd $(FRONTEND) && npm run build
	./scripts/e2e.sh

db-up:
	./deploy/init-local-pg.sh

backend-install:
	cd $(BACKEND) && uv sync --all-groups

frontend-install:
	cd $(FRONTEND) && npm ci

backend-verify:
	cd $(BACKEND) && uv run ruff check .
	cd $(BACKEND) && uv run ruff format --check .
	cd $(BACKEND) && uv run mypy
	cd $(BACKEND) && uv run alembic upgrade head
	cd $(BACKEND) && uv run pytest -q

frontend-verify: schema-check
	cd $(FRONTEND) && npm run lint
	cd $(FRONTEND) && npm run typecheck
	cd $(FRONTEND) && npm run test
	cd $(FRONTEND) && npm run build

schema-check:
	cd $(BACKEND) && uv run python $(ROOT)/scripts/export_openapi.py
	cp $(FRONTEND)/src/api/schema.d.ts /tmp/vcl-schema.d.ts
	cd $(FRONTEND) && npx openapi-typescript openapi.json -o src/api/schema.d.ts
	diff -u /tmp/vcl-schema.d.ts $(FRONTEND)/src/api/schema.d.ts
