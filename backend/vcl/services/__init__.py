"""Application services. Independent of FastAPI, FastMCP, and Typer."""

from vcl.services.admin import bootstrap_admin, reset_admin_key
from vcl.services.auth import authenticate_api_key
from vcl.services.health import check_health

__all__ = [
    "authenticate_api_key",
    "bootstrap_admin",
    "check_health",
    "reset_admin_key",
]
