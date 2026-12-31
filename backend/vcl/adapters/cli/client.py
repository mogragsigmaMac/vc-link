"""HTTP client and credential loading for the vcl CLI."""

from __future__ import annotations

import json
import os
import stat
import sys
from email.message import Message
from pathlib import Path
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://127.0.0.1:8000"
CREDENTIALS_PATH = Path.home() / ".config" / "vcl" / "credentials"
USER_AGENT = "vcl-cli/0.1.0"

_EXIT_BY_CODE = {
    "VALIDATION_ERROR": 2,
    "EVIDENCE_REQUIRED": 2,
    "TARGET_KIND_MISMATCH": 2,
    "UNAUTHENTICATED": 3,
    "INVALID_KEY": 3,
    "KEY_REVOKED": 3,
    "KEY_EXPIRED": 3,
    "FORBIDDEN": 4,
    "USER_DISABLED": 4,
    "CSRF_REJECTED": 4,
    "VERSION_CONFLICT": 5,
    "NOT_FOUND": 6,
    "LAST_ADMIN_KEY": 7,
    "LAST_ADMIN": 7,
    "INVALID_STATE": 7,
    "GATE_NOT_SATISFIED": 7,
    "CONFLICT": 7,
    "PROJECT_ARCHIVED": 7,
    "PAYLOAD_TOO_LARGE": 7,
    "BOOTSTRAP_REFUSED": 7,
    "AMBIGUOUS_REF": 8,
}


class CliError(Exception):
    def __init__(
        self,
        message: str,
        *,
        exit_code: int,
        hint: str | None = None,
        code: str = "CLI_ERROR",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.exit_code = exit_code
        self.hint = hint
        self.code = code
        self.details = details or {}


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


def read_text_file(path: str) -> str:
    try:
        return _read_text(path)
    except (OSError, UnicodeDecodeError) as exc:
        raise CliError(
            f"cannot read {path}: {exc}",
            exit_code=2,
            hint="Pass a readable UTF-8 text file.",
            code="VALIDATION_ERROR",
        ) from exc


def _read_text(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    file_path = Path(path)
    if not file_path.is_file():
        raise CliError(
            f"file not found: {path}",
            exit_code=2,
            hint="Pass an existing path or --file - to read stdin.",
            code="VALIDATION_ERROR",
        )
    return file_path.read_text(encoding="utf-8")


def request_json(
    method: str,
    path: str,
    *,
    api_key: str | None = None,
    timeout: float = 15.0,
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
    files: dict[str, Any] | None = None,
) -> dict[str, Any]:
    headers = _headers(api_key)
    url = f"{base_url()}{path}"
    try:
        response = httpx.request(
            method,
            url,
            headers=headers,
            timeout=timeout,
            json=json_body,
            params=params,
            data=data,
            files=files,
        )
    except (httpx.RequestError, httpx.InvalidURL) as exc:
        raise _unreachable() from exc
    return _parse(response)


def download_file(path: str, *, api_key: str, params: dict[str, Any], output: str | None) -> Path:
    """Stream a file to disk and return where it was saved. Refuses to overwrite."""
    try:
        with httpx.stream(
            "GET",
            f"{base_url()}{path}",
            headers=_headers(api_key),
            params=params,
            timeout=600.0,
        ) as response:
            if response.status_code >= 400:
                response.read()
                _parse(response)
            destination = Path(output or _attachment_name(response))
            try:
                with destination.open("xb") as target:
                    for chunk in response.iter_bytes():
                        target.write(chunk)
            except OSError as exc:
                raise CliError(
                    f"cannot save to {destination}: {exc.strerror}",
                    exit_code=2,
                    hint="Pass another path with --output.",
                    code="VALIDATION_ERROR",
                ) from exc
            return destination
    except (httpx.RequestError, httpx.InvalidURL) as exc:
        raise _unreachable() from exc


def _attachment_name(response: httpx.Response) -> str:
    message = Message()
    message["content-disposition"] = response.headers.get("content-disposition", "")
    # Path(...).name keeps a crafted server filename inside the current directory.
    return Path(message.get_filename() or "evidence.bin").name


def _headers(api_key: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        "X-VCL-Channel": "cli",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    return headers


def _unreachable() -> CliError:
    return CliError(
        f"cannot reach VC Link at {base_url()}",
        exit_code=3,
        hint=(
            "Start the API with ./deploy/start.sh, or set VCL_BASE_URL.\n"
            "Example:\n"
            "  VCL_BASE_URL=http://127.0.0.1:8000 vcl auth whoami"
        ),
        code="UNAUTHENTICATED",
    )


def _parse(response: httpx.Response) -> dict[str, Any]:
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
        details = {
            key: value for key, value in error.items() if key not in {"code", "message", "hint"}
        }
        exit_code = _EXIT_BY_CODE.get(code)
        if exit_code is None:
            if response.status_code in {401}:
                exit_code = 3
            elif response.status_code == 403:
                exit_code = 4
            elif response.status_code == 404:
                exit_code = 6
            elif response.status_code == 422:
                exit_code = 2
            elif response.status_code == 413:
                exit_code = 7
            else:
                exit_code = 1
        raise CliError(
            message,
            exit_code=exit_code,
            hint=str(hint) if hint else None,
            code=code,
            details=details,
        )
    return payload
