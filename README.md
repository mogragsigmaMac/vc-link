# VC Link

Internal multi-project workbench for vibe-coding teams. Phase 0 delivers the repository skeleton, identity tables, Key bootstrap, health/whoami, native deploy scripts, and `make verify`.

## Local start

```bash
./deploy/init-local-pg.sh
cd backend && uv sync --all-groups && uv run alembic upgrade head
uv run vcl-admin bootstrap --name "Admin"
cd ..
./deploy/start.sh
curl -sf http://127.0.0.1:8000/health
VCL_API_KEY=<printed-key> backend/.venv/bin/vcl auth whoami
./deploy/stop.sh
```

## Verify

```bash
make verify
```

No Docker. The API runs with `uvicorn --workers 1`. See `AGENTS.md` for agent constraints.
