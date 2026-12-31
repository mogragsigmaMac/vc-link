# VC Link

Internal multi-project workbench for vibe-coding teams. It covers identity, 4-role RBAC, the traceability chain, and the QA loop: evidence, test runs, feedback, and impact flags.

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

## QA loop

Each step runs with the key of the role shown. `vcl inbox` tells every role what is waiting for it.

```bash
vcl build register --project VCL --build-ref git:3f9a1c2             # dev
vcl evidence upload --project VCL --file run.log                     # qa, prints EV-001
vcl test-run submit --project VCL --file run.json                    # qa
vcl feedback submit --project VCL --file feedback.json               # qa
vcl feedback route FB-001 --category prd_design --target PRD-007     # qa
vcl impact list --project VCL --mine                                 # dev, qa
vcl impact ack IMP-001 --resolution linked-tasks --task TASK-030     # dev
vcl feedback resolve FB-001                                          # pm, exits 7 until all is done
vcl feedback verify FB-001 --result pass --build-ref git:7b2d9e1 --evidence EV-002  # qa
```

Run any command with `--help` for its input format. Evidence files are stored under `VCL_DATA_DIR`
(default `backend/data`), so back that directory up together with PostgreSQL.

## Verify

```bash
make verify
```

No Docker. The API runs with `uvicorn --workers 1`. See `AGENTS.md` for agent constraints.
