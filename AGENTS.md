# VC Link agent notes

VC Link is an internal multi-project workbench. One Python core serves three entries: FastAPI `/api/v1`, FastMCP `/mcp`, and the `vcl` HTTP CLI. `vcl-admin` is the only local process that talks to PostgreSQL.

## Scope

- Current delivery is Phase 3, the complete MVP: identity and RBAC, traceability, builds, the QA loop with its landing gate, and the Vue web workbench over all of it.

## Hard constraints

- No Docker. No `Dockerfile`, no Compose. Deploy with native PostgreSQL, uvicorn, systemd, and Nginx.
- Run the API with `uvicorn --workers 1` so FastMCP session state stays in one process.
- `backend/vcl/domain` and `backend/vcl/services` must not import FastAPI, FastMCP, or Typer.
- `vcl` is an HTTP client. It must not open the database. Credentials come from `VCL_API_KEY` or `~/.config/vcl/credentials` mode 600.
- Keep `frontend/src/api/schema.d.ts` generated from the backend OpenAPI document. `make verify` fails on drift.
- Every frontend call goes through `frontend/src/api/` with generated types. Colors, type sizes, and spacing come from `frontend/src/theme/tokens.ts`. Build pages from `frontend/src/components/`.
- API keys are `vcl_<8-char-prefix>_<32-byte-base64url-secret>`. Store prefix + SHA-256 only.

## Verify

The single inner-loop command is:

```bash
make verify
```

It runs backend ruff/mypy/pytest against real PostgreSQL, regenerates and diffs `schema.d.ts`, then frontend lint, `vue-tsc --noEmit`, vitest, and `npm run build`.

`make e2e` runs the Playwright smoke tests in `frontend/e2e/` against PostgreSQL, uvicorn, and Nginx with their own database and ports. Run it after any change to a page or an API response.

Local native loop: `./deploy/init-local-pg.sh`, `cd backend && uv run alembic upgrade head`, `uv run vcl-admin bootstrap --name "Admin"`, then `./deploy/start.sh`. It also serves `frontend/dist` on port 8080 when Nginx is installed. Stop with `./deploy/stop.sh`.
CI runs `make verify` and `make e2e` with native PostgreSQL and Nginx.
