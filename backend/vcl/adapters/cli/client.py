"""HTTP client and credential loading for the vcl CLI."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
CREDENTIALS_PATH = Path.home() / ".config" / "vcl" / "credentials"
USER_AGENT = "vcl-cli/0.1.0"


class CliError(Exception):
    def __init__(
        self,
        message: str,
        *,
        exit_code: int,
        hint: str | None = None,
        code: str = "CLI_ERROR",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code
        self.hint = hint
        self.code = code


def base_url() -> str:
    return os.environ.get("VCL_BASE_URL", DEFAULT_BASE_URL).rstrip("/")


def load_api_key() -> str:
    env_key = os.environ.get("VCL_API_KEY", "").strip()
    if env_key:
        return env_key
    if CREDENTIALS_PATH.is_file():
        mode = CREDENTIALS_PATH.stat().st_mode
        if stat.S_IMODE(mode) != 0o600:
            raise CliError(
                f"{CREDENTIALS_PATH} must have mode 600",
                exit_code=3,
                hint=f"chmod 600 {CREDENTIALS_PATH}",
                code="UNAUTHENTICATED",
            )
        value = CREDENTIALS_PATH.read_text(encoding="utf-8").strip()
        if value:
            return value.splitlines()[0].strip()
    raise CliError(
        "no API key found",
        exit_code=3,
        hint=(
            "Set VCL_API_KEY or write the key to ~/.config/vcl/credentials with mode 600.\n"
            "Example:\n"
            "  VCL_API_KEY=vcl_xxxxxxxx_... vcl auth whoami"
        ),
        code="UNAUTHENTICATED",
    )


def request_json(
    method: str,
    path: str,
    *,
    api_key: str | None = None,
    timeout: float = 15.0,
) -> dict[str, Any]:
    headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        "X-VCL-Channel": "cli",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    url = f"{base_url()}{path}"
    try:
        response = httpx.request(method, url, headers=headers, timeout=timeout)
    except httpx.RequestError as exc:
        raise CliError(
            f"cannot reach VC Link at {base_url()}",
            exit_code=3,
            hint=(
                "Start the API with ./deploy/start.sh, or set VCL_BASE_URL.\n"
                "Example:\n"
                "  VCL_BASE_URL=http://127.0.0.1:8000 vcl auth whoami"
            ),
            code="UNAUTHENTICATED",
        ) from exc

    payload: dict[str, Any]
    try:
        parsed = response.json()
        payload = parsed if isinstance(parsed, dict) else {"data": parsed}
    except json.JSONDecodeError:
        payload = {"raw": response.text}

    if response.status_code >= 400:
        raw_error = payload.get("error")
        error = raw_error if isinstance(raw_error, dict) else {}
        code = str(error.get("code", "HTTP_ERROR"))
        message = str(error.get("message", f"HTTP {response.status_code}"))
        hint = error.get("hint")
        exit_code = 3 if response.status_code in {401, 403} else 1
        if response.status_code == 404:
            exit_code = 6
        raise CliError(
            message,
            exit_code=exit_code,
            hint=str(hint) if hint else None,
            code=code,
        )
    return payload
