"""Zero-dependency GitHub REST API client for uploading Excel batches and polling Actions."""

from __future__ import annotations

import base64
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .security import sanitize_identifier

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def validate_repo_slug(repo: str) -> str:
    slug = (repo or "").strip()
    if not _REPO_RE.match(slug):
        raise ValueError(f"Invalid GitHub repo format (expected owner/repo): {repo!r}")
    return slug


def _github_request(
    method: str,
    url: str,
    token: str,
    payload: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any] | bytes]:
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "OfflineJudge-CLI/1.0",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
            ctype = resp.headers.get("Content-Type", "")
            if "json" in ctype or raw.lstrip().startswith((b"{", b"[")):
                return resp.status, json.loads(raw.decode("utf-8"))
            return resp.status, raw
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        code = exc.code
        exc.close()
        if code == 404:
            return 404, {"message": body}
        raise RuntimeError(f"GitHub API {method} {url} failed ({code}): {body}") from exc


def upload_excel_to_github(
    excel_path: Path,
    repo: str,
    token: str,
    branch: str = "main",
    remote_dir: str = "inbox",
) -> dict[str, Any]:
    """Upload a packaged .xlsx batch to GitHub repo via Contents API."""
    repo_slug = validate_repo_slug(repo)
    if not token:
        raise ValueError("GitHub token is required (pass --token or set GITHUB_TOKEN)")
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path}")

    safe_stem = sanitize_identifier(excel_path.stem, "filename", max_len=48)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    clean_dir = remote_dir.strip("/")
    remote_path = f"{clean_dir}/{ts}_{safe_stem}.xlsx" if clean_dir else f"{ts}_{safe_stem}.xlsx"

    encoded_path = urllib.parse.quote(remote_path)
    base_url = f"https://api.github.com/repos/{repo_slug}/contents/{encoded_path}"

    existing_sha = None
    status, existing = _github_request(
        "GET",
        f"{base_url}?ref={urllib.parse.quote(branch)}",
        token,
    )
    if status == 200 and isinstance(existing, dict):
        existing_sha = existing.get("sha")

    content_b64 = base64.b64encode(excel_path.read_bytes()).decode("ascii")
    body: dict[str, Any] = {
        "message": f"chore(inbox): submit {safe_stem}.xlsx for grading",
        "content": content_b64,
        "branch": branch,
    }
    if existing_sha:
        body["sha"] = existing_sha

    put_status, put_resp = _github_request("PUT", base_url, token, payload=body)
    if put_status not in (200, 201) or not isinstance(put_resp, dict):
        raise RuntimeError(f"Unexpected GitHub upload response ({put_status}): {put_resp}")

    commit_info = put_resp.get("commit", {})
    content_info = put_resp.get("content", {})
    return {
        "repo": repo_slug,
        "branch": branch,
        "remote_path": remote_path,
        "commit_sha": commit_info.get("sha", ""),
        "html_url": content_info.get("html_url", ""),
    }


def wait_for_workflow_run(
    repo: str,
    token: str,
    commit_sha: str,
    timeout_sec: int = 240,
    poll_interval: int = 5,
) -> dict[str, Any]:
    """Poll GitHub Actions workflow runs for commit_sha until completed or timeout."""
    repo_slug = validate_repo_slug(repo)
    deadline = time.monotonic() + timeout_sec
    url = f"https://api.github.com/repos/{repo_slug}/actions/runs?head_sha={urllib.parse.quote(commit_sha)}"

    last_run: dict[str, Any] = {}
    while time.monotonic() < deadline:
        status, data = _github_request("GET", url, token)
        if status == 200 and isinstance(data, dict):
            runs = data.get("workflow_runs") or []
            if runs:
                last_run = runs[0]
                run_status = last_run.get("status", "")
                if run_status == "completed":
                    return {
                        "id": last_run.get("id"),
                        "name": last_run.get("name"),
                        "status": run_status,
                        "conclusion": last_run.get("conclusion"),
                        "html_url": last_run.get("html_url", ""),
                    }
        time.sleep(poll_interval)

    return {
        "id": last_run.get("id"),
        "name": last_run.get("name"),
        "status": last_run.get("status", "timeout"),
        "conclusion": last_run.get("conclusion"),
        "html_url": last_run.get("html_url", ""),
    }


def download_summary_from_github(
    repo: str,
    token: str,
    branch: str,
    output_path: Path,
    remote_path: str = "results/summary_by_user.xlsx",
) -> Path:
    """Download results/summary_by_user.xlsx from GitHub repository contents."""
    repo_slug = validate_repo_slug(repo)
    encoded_path = urllib.parse.quote(remote_path.strip("/"))
    url = f"https://api.github.com/repos/{repo_slug}/contents/{encoded_path}?ref={urllib.parse.quote(branch)}"
    status, data = _github_request("GET", url, token)
    if status != 200 or not isinstance(data, dict):
        raise RuntimeError(f"Could not fetch {remote_path} from {repo_slug}@{branch} (status={status})")

    content_b64 = data.get("content")
    if content_b64:
        raw_bytes = base64.b64decode(content_b64)
    elif data.get("download_url"):
        req = urllib.request.Request(
            data["download_url"],
            headers={
                "Authorization": f"Bearer {token}",
                "User-Agent": "OfflineJudge-CLI/1.0",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw_bytes = resp.read()
    else:
        raise RuntimeError(f"No content or download_url returned for {remote_path}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(raw_bytes)
    return output_path


def upload_excel_to_http_server(
    excel_path: Path,
    server_url: str,
) -> dict[str, Any]:
    """Send packaged Excel file to a running local/LAN OfflineJudge HTTP server."""
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path}")

    target = server_url.rstrip("/") + "/api/submit-excel"
    payload = json.dumps(
        {
            "filename": excel_path.name,
            "content_base64": base64.b64encode(excel_path.read_bytes()).decode("ascii"),
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        target,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "OfflineJudge-CLI/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP submit failed ({exc.code}): {body}") from exc
