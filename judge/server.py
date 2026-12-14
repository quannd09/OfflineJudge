"""Built-in HTTP server for LAN/local Excel submission and live dashboard."""

from __future__ import annotations

import base64
import json
import mimetypes
import threading
from datetime import datetime, timezone
from functools import partial
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .aggregator import aggregate_results
from .engine import load_problems
from .problems_io import (
    MAX_PROBLEM_UPLOAD_BYTES,
    create_or_update_problem,
    list_problems_detailed,
    push_problem_to_git,
)
from .security import MAX_UPLOAD_BYTES, sanitize_identifier
from .storage import (
    collect_inbox_batches,
    grade_sources,
    load_existing_submissions,
    save_all_outputs,
)

_ZIP_MAGIC = b"PK\x03\x04"


class JudgeServerContext:
    def __init__(
        self,
        problems_dir: Path,
        inbox_dir: Path,
        results_dir: Path,
        docs_dir: Path,
    ) -> None:
        self.problems_dir = problems_dir.resolve()
        self.inbox_dir = inbox_dir.resolve()
        self.results_dir = results_dir.resolve()
        self.docs_dir = docs_dir.resolve()
        self.docs_data_dir = (self.docs_dir / "data").resolve()
        self.lock = threading.Lock()


class JudgeHTTPHandler(SimpleHTTPRequestHandler):
    """Serves dashboard static files and JSON/Excel grading endpoints."""

    def __init__(self, *args, context: JudgeServerContext, **kwargs) -> None:
        self.ctx = context
        super().__init__(*args, directory=str(context.docs_dir), **kwargs)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_json(self, status: int, data: Any) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _send_file_bytes(self, file_path: Path, content_type: str, download_name: str | None = None) -> None:
        if not file_path.exists():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"File not found: {file_path.name}"})
            return
        raw = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            self._send_json(
                HTTPStatus.OK,
                {"status": "ok", "mode": "local-server"},
            )
            return

        if path == "/api/leaderboard":
            lb_path = self.ctx.results_dir / "leaderboard.json"
            if not lb_path.exists():
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "overview": {
                            "total_users": 0,
                            "total_submissions": 0,
                            "ac_submissions": 0,
                            "overall_ac_rate": 0.0,
                            "total_problems": 0,
                            "max_possible_score": 0.0,
                            "generated_at": "",
                        },
                        "problems": [],
                        "users": [],
                    },
                )
                return
            self._send_file_bytes(lb_path, "application/json; charset=utf-8")
            return

        if path == "/api/submissions":
            sub_path = self.ctx.results_dir / "submissions.json"
            if not sub_path.exists():
                self._send_json(HTTPStatus.OK, [])
                return
            self._send_file_bytes(sub_path, "application/json; charset=utf-8")
            return

        if path == "/api/problems":
            self._send_json(HTTPStatus.OK, list_problems_detailed(self.ctx.problems_dir))
            return

        if path == "/api/download/summary.xlsx":
            xlsx_path = self.ctx.results_dir / "summary_by_user.xlsx"
            self._send_file_bytes(
                xlsx_path,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                download_name="summary_by_user.xlsx",
            )
            return

        # Static files under docs/
        if path == "/":
            self.path = "/index.html"
        else:
            ctype, _ = mimetypes.guess_type(path)
            if path.endswith(".json") and ctype is None:
                self.extensions_map[".json"] = "application/json"
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path == "/api/problems":
            self._handle_post_problem()
            return
        if parsed.path != "/api/submit-excel":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Unknown API endpoint"})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length"})
            return

        if content_length <= 0 or content_length > MAX_UPLOAD_BYTES * 2:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": f"Payload size must be between 1 and {MAX_UPLOAD_BYTES * 2} bytes"},
            )
            return

        raw_body = self.rfile.read(content_length)
        content_type = (self.headers.get("Content-Type") or "").lower()

        filename = "upload.xlsx"
        excel_bytes = b""

        if "application/json" in content_type:
            try:
                payload = json.loads(raw_body.decode("utf-8"))
                filename = str(payload.get("filename") or "upload.xlsx")
                b64_data = str(payload.get("content_base64") or "")
                excel_bytes = base64.b64decode(b64_data, validate=True)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"Invalid JSON upload payload: {exc}"})
                return
        else:
            filename = self.headers.get("X-Filename") or "upload.xlsx"
            excel_bytes = raw_body

        if len(excel_bytes) > MAX_UPLOAD_BYTES:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": f"Excel file exceeds {MAX_UPLOAD_BYTES} bytes"},
            )
            return

        if not excel_bytes.startswith(_ZIP_MAGIC):
            self._send_json(
                HTTPStatus.BAD_REQUEST,
                {"error": "Uploaded file is not a valid .xlsx workbook"},
            )
            return

        stem = Path(filename).stem or "upload"
        try:
            safe_stem = sanitize_identifier(stem, "filename", max_len=48)
        except ValueError:
            safe_stem = "upload"

        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        self.ctx.inbox_dir.mkdir(parents=True, exist_ok=True)
        saved_path = self.ctx.inbox_dir / f"{ts}_{safe_stem}.xlsx"

        with self.ctx.lock:
            saved_path.write_bytes(excel_bytes)
            try:
                excel_files = collect_inbox_batches(self.ctx.inbox_dir)
                summary = grade_sources(
                    excel_files=excel_files,
                    problems_dir=self.ctx.problems_dir,
                    results_dir=self.ctx.results_dir,
                    docs_data_dir=self.ctx.docs_data_dir,
                    regrade=False,
                )
            except Exception as exc:
                if saved_path.exists():
                    saved_path.unlink(missing_ok=True)
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

        self._send_json(
            HTTPStatus.OK,
            {
                "status": "ok",
                "batch_file": saved_path.name,
                "parsed_count": summary["parsed_count"],
                "newly_graded": summary["newly_graded"],
                "skipped_cached": summary["skipped_cached"],
                "total_submissions": summary["total_submissions"],
                "overview": summary["leaderboard"]["overview"],
            },
        )

    def _handle_post_problem(self) -> None:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid Content-Length"})
            return

        if content_length <= 0 or content_length > MAX_PROBLEM_UPLOAD_BYTES * 2:
            self._send_json(
                HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                {"error": f"Payload size must be between 1 and {MAX_PROBLEM_UPLOAD_BYTES * 2} bytes"},
            )
            return

        raw_body = self.rfile.read(content_length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"JSON không hợp lệ: {exc}"})
            return

        zip_b64 = str(payload.get("tests_zip_base64") or "").strip()
        zip_bytes: bytes | None = None
        if zip_b64:
            try:
                zip_bytes = base64.b64decode(zip_b64, validate=True)
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"File zip base64 không hợp lệ: {exc}"})
                return
            if len(zip_bytes) > MAX_PROBLEM_UPLOAD_BYTES:
                self._send_json(
                    HTTPStatus.REQUEST_ENTITY_TOO_LARGE,
                    {"error": f"File zip vượt quá {MAX_PROBLEM_UPLOAD_BYTES} bytes"},
                )
                return

        inline_tests = payload.get("inline_tests")
        push_flag = bool(payload.get("push_to_github", False))
        branch = str(payload.get("branch") or "main").strip() or "main"

        with self.ctx.lock:
            try:
                info = create_or_update_problem(
                    problems_dir=self.ctx.problems_dir,
                    problem_id=str(payload.get("problem_id") or ""),
                    title=str(payload.get("title") or ""),
                    time_limit_ms=int(payload.get("time_limit_ms", 1000)),
                    memory_limit_mb=int(payload.get("memory_limit_mb", 256)),
                    max_score=float(payload.get("max_score", 100.0)),
                    scoring_mode=str(payload.get("scoring_mode") or "ioi"),
                    checker=str(payload.get("checker") or "token"),
                    float_epsilon=float(payload.get("float_epsilon", 1e-6)),
                    zip_bytes=zip_bytes,
                    inline_tests=inline_tests if isinstance(inline_tests, list) else None,
                )
                problems = load_problems(self.ctx.problems_dir)
                existing_subs = list(load_existing_submissions(self.ctx.results_dir).values())
                leaderboard = aggregate_results(existing_subs, problems, problems_dir=self.ctx.problems_dir)
                save_all_outputs(
                    existing_subs,
                    leaderboard,
                    self.ctx.results_dir,
                    self.ctx.docs_data_dir,
                    problems_dir=self.ctx.problems_dir,
                )

                commit_sha = ""
                if push_flag:
                    commit_sha = push_problem_to_git(
                        self.ctx.problems_dir.parent,
                        info["problem_id"],
                        branch=branch,
                    )
            except Exception as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
                return

        self._send_json(
            HTTPStatus.OK,
            {
                "status": "ok",
                "problem": info,
                "pushed": push_flag,
                "commit_sha": commit_sha,
            },
        )


def create_http_server(
    host: str,
    port: int,
    problems_dir: Path,
    inbox_dir: Path,
    results_dir: Path,
    docs_dir: Path,
) -> ThreadingHTTPServer:
    ctx = JudgeServerContext(
        problems_dir=problems_dir,
        inbox_dir=inbox_dir,
        results_dir=results_dir,
        docs_dir=docs_dir,
    )
    handler_cls = partial(JudgeHTTPHandler, context=ctx)
    return ThreadingHTTPServer((host, port), handler_cls)


def run_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    problems_dir: Path = Path("problems"),
    inbox_dir: Path = Path("inbox"),
    results_dir: Path = Path("results"),
    docs_dir: Path = Path("docs"),
) -> None:
    server = create_http_server(host, port, problems_dir, inbox_dir, results_dir, docs_dir)
    actual_host, actual_port = server.server_address
    print(f"OfflineJudge server running at http://{actual_host}:{actual_port}")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping OfflineJudge server...")
    finally:
        server.server_close()
