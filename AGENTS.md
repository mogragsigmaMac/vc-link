# VC Link agent notes

VC Link is an internal multi-project workbench. One Python core serves three entries: FastAPI `/api/v1`, FastMCP `/mcp`, and the `vcl` HTTP CLI. `vcl-admin` is the only local process that talks to PostgreSQL.

## Scope

- Current delivery is Phase 1: identity, 4-role RBAC, web sessions, `vcl admin`, traceability entities, revisions/diff, TraceLink, `ref` dual matching, builds, and `my_inbox`.
- Do not add TestRun, TestRunResult, Evidence, TestFeedback, ImpactFlag, or Vue business pages until the matching later phase.

## Hard constraints

- No Docker. No `Dockerfile`, no Compose. Deploy with native PostgreSQL, uvicorn, systemd, and Nginx.
- Run the API with `uvicorn --workers 1` so FastMCP session state stays in one process.
- `backend/vcl/domain` and `backend/vcl/services` must not import FastAPI, FastMCP, or Typer.
- `vcl` is an HTTP client. It must not open the database. Credentials come from `VCL_API_KEY` or `~/.config/vcl/credentials` mode 600.
- Keep `frontend/src/api/schema.d.ts` generated from the backend OpenAPI document. `make verify` fails on drift.
- API keys are `vcl_<8-char-prefix>_<32-byte-base64url-secret>`. Store prefix + SHA-256 only.

## Verify

The single inner-loop command is:

```bash
make verify
```

It runs backend ruff/mypy/pytest against real PostgreSQL, regenerates and diffs `schema.d.ts`, then frontend lint, `vue-tsc --noEmit`, and vitest.

Local native loop: `./deploy/init-local-pg.sh`, `cd backend && uv run alembic upgrade head`, `uv run vcl-admin bootstrap --name "Admin"`, then `./deploy/start.sh`. Stop with `./deploy/stop.sh`.
CI runs the same `make verify` entrypoint with native PostgreSQL.
