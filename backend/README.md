# VC Link backend

Python package managed with `uv`. Domain and services stay independent of FastAPI, FastMCP, and Typer.

```bash
uv sync
uv run alembic upgrade head
uv run vcl-admin bootstrap --name "Admin"
uv run uvicorn vcl.adapters.api.app:app --host 127.0.0.1 --port 8000 --workers 1
```
