"""Security helpers: identifier validation, path containment, Excel safety, env sanitization."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

MAX_SOURCE_BYTES = 256 * 1024
MAX_OUTPUT_BYTES = 10 * 1024 * 1024
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

_IDENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_SENSITIVE_ENV_PREFIXES = (
    "GITHUB_",
    "GH_",
    "ACTIONS_",
    "RUNNER_",
    "AWS_",
    "AZURE_",
    "GCP_",
    "GOOGLE_",
    "SECRET",
    "TOKEN",
    "KEY",
    "PASSWORD",
    "PASSWD",
    "CREDENTIAL",
    "AUTH",
)
_SENSITIVE_ENV_SUBSTRINGS = ("TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "API_KEY", "PRIVATE_KEY")


def sanitize_identifier(raw: str, field_name: str = "identifier", max_len: int = 64) -> str:
    """Validate and return a safe identifier matching [A-Za-z0-9_.-], rejecting traversal."""
    if not isinstance(raw, str):
        raise ValueError(f"{field_name} must be a string")
    value = raw.strip()
    if not value:
        raise ValueError(f"{field_name} cannot be empty")
    if len(value) > max_len:
        raise ValueError(f"{field_name} exceeds max length {max_len}")
    if ".." in value or "/" in value or "\\" in value:
        raise ValueError(f"{field_name} contains disallowed path characters: {value!r}")
    if not _IDENT_RE.match(value):
        raise ValueError(
            f"{field_name} must start with alphanumeric and contain only [A-Za-z0-9_.-]: {value!r}"
        )
    return value


def safe_resolve_under(base_dir: Path, relative_path: str) -> Path:
    """Resolve relative_path and ensure it stays strictly inside base_dir."""
    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ValueError("Path cannot be empty")
    candidate_input = Path(relative_path.strip())
    if candidate_input.is_absolute():
        raise ValueError(f"Absolute paths are not allowed: {relative_path!r}")
    base_resolved = base_dir.resolve()
    target_resolved = (base_resolved / candidate_input).resolve()
    if not target_resolved.is_relative_to(base_resolved):
        raise ValueError(f"Path traversal detected outside {base_resolved}: {relative_path!r}")
    return target_resolved


def sanitize_excel_cell(value: Any) -> Any:
    """Neutralize Excel formula injection on untrusted string cells without altering numbers."""
    if value is None or isinstance(value, (int, float, bool)):
        return value
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return "'" + text
    return text


def build_sanitized_env(work_dir: Path | None = None) -> dict[str, str]:
    """Build a minimal environment stripped of CI/cloud secrets for running untrusted submissions."""
    env: dict[str, str] = {}
    safe_keys = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL")
    for key in safe_keys:
        val = os.environ.get(key)
        if val:
            env[key] = val

    if work_dir is not None:
        tmp_str = str(work_dir)
        env["TEMP"] = tmp_str
        env["TMP"] = tmp_str
        env["TMPDIR"] = tmp_str
        env["HOME"] = tmp_str
    else:
        for key in ("TEMP", "TMP", "TMPDIR"):
            val = os.environ.get(key)
            if val:
                env[key] = val

    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONNOUSERSITE"] = "1"

    # Double-check nothing sensitive slipped through
    for key in list(env.keys()):
        upper = key.upper()
        if any(upper.startswith(p) for p in _SENSITIVE_ENV_PREFIXES) or any(
            sub in upper for sub in _SENSITIVE_ENV_SUBSTRINGS
        ):
            env.pop(key, None)
    return env
