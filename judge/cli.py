"""Command-line interface for OfflineJudge."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from .excel_io import create_submission_template, package_excel_for_upload
from .github_client import (
    download_summary_from_github,
    upload_excel_to_github,
    upload_excel_to_http_server,
    wait_for_workflow_run,
)
from .problems_io import create_or_update_problem, push_problem_to_git
from .security import sanitize_identifier
from .server import run_server
from .storage import collect_inbox_batches, collect_inbox_excels, grade_sources


def _print_leaderboard(leaderboard: dict) -> None:
    users = leaderboard.get("users", [])
    overview = leaderboard.get("overview", {})
    print(
        f"\nOverview: {overview.get('total_users', 0)} users | "
        f"{overview.get('total_submissions', 0)} submissions | "
        f"AC rate: {overview.get('overall_ac_rate', 0.0)}% | "
        f"Problems: {overview.get('total_problems', 0)}"
    )
    if not users:
        print("No graded submissions yet.")
        return

    header = f"{'Rank':>4}  {'User ID':<12}  {'Full Name':<22}  {'Group':<8}  {'Score':>7}  {'Solved':>6}  {'Subs':>4}  {'Time(ms)':>9}"
    print("-" * len(header))
    print(header)
    print("-" * len(header))
    for u in users:
        name = (u.get("full_name") or "")[:22]
        group = (u.get("group") or "-")[:8]
        print(
            f"{u['rank']:>4}  {u['user_id']:<12}  {name:<22}  {group:<8}  "
            f"{u['total_score']:>7.2f}  {u['solved_count']:>6}  "
            f"{u['total_submissions']:>4}  {u['total_best_time_ms']:>9.2f}"
        )
    print("-" * len(header))


def _cmd_init_template(args: argparse.Namespace) -> int:
    out_path = Path(args.output)
    created = create_submission_template(out_path)
    print(f"Created Excel submission template: {created}")
    return 0


def _cmd_grade(args: argparse.Namespace) -> int:
    problems_dir = Path(args.problems)
    results_dir = Path(args.results)
    docs_data_dir = Path(args.docs_data) if args.docs_data else None
    code_root = Path(args.code_root) if args.code_root else None

    if args.excel:
        excel_files = [Path(p) for p in args.excel]
    else:
        excel_files = collect_inbox_batches(Path(args.inbox))

    if not excel_files:
        print("No submission batch files (.xlsx/.json/.csv) found to grade.")
        return 0

    summary = grade_sources(
        excel_files=excel_files,
        problems_dir=problems_dir,
        results_dir=results_dir,
        docs_data_dir=docs_data_dir,
        regrade=args.regrade,
        code_root=code_root,
    )
    print(
        f"Graded {summary['newly_graded']} new/changed submission(s) "
        f"(cached: {summary['skipped_cached']}, total stored: {summary['total_submissions']})."
    )
    print(f"Summary Excel saved to: {results_dir / 'summary_by_user.xlsx'}")
    _print_leaderboard(summary["leaderboard"])
    return 0


def _cmd_submit(args: argparse.Namespace) -> int:
    input_excel = Path(args.excel)
    if not input_excel.exists():
        print(f"Error: Excel file not found: {input_excel}", file=sys.stderr)
        return 1

    code_root = Path(args.code_root) if args.code_root else input_excel.parent

    with tempfile.TemporaryDirectory(prefix="oj_pkg_") as tmp:
        safe_stem = sanitize_identifier(input_excel.stem, "filename", max_len=48)
        packaged_path = Path(tmp) / f"{safe_stem}.xlsx"
        _, count = package_excel_for_upload(input_excel, packaged_path, code_root=code_root)
        print(f"Packaged {count} submission(s) into self-contained workbook.")

        mode = args.mode
        if mode == "github":
            token = args.token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
            if not args.repo:
                print("Error: --repo (owner/repo) is required for --mode github", file=sys.stderr)
                return 1
            res = upload_excel_to_github(
                packaged_path,
                repo=args.repo,
                token=token,
                branch=args.branch,
                remote_dir=args.remote_dir,
            )
            print(f"Uploaded to GitHub: {res['remote_path']} (commit {res['commit_sha'][:8]})")
            if res.get("html_url"):
                print(f"File URL: {res['html_url']}")

            if args.wait:
                print("Waiting for GitHub Actions grading workflow to complete...")
                run = wait_for_workflow_run(
                    repo=args.repo,
                    token=token,
                    commit_sha=res["commit_sha"],
                    timeout_sec=args.timeout,
                )
                print(
                    f"Workflow status={run.get('status')} conclusion={run.get('conclusion')} "
                    f"url={run.get('html_url')}"
                )
                if args.download_summary and run.get("conclusion") == "success":
                    out_xlsx = Path(args.download_summary)
                    download_summary_from_github(
                        repo=args.repo,
                        token=token,
                        branch=args.branch,
                        output_path=out_xlsx,
                    )
                    print(f"Downloaded summary Excel: {out_xlsx}")
            return 0

        if mode == "git":
            git_bin = shutil.which("git") or "git"
            inbox_dir = Path(args.inbox)
            inbox_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            dest = inbox_dir / f"{ts}_{safe_stem}.xlsx"
            shutil.copy2(packaged_path, dest)
            subprocess.run([git_bin, "add", str(dest)], check=True)
            subprocess.run(
                [git_bin, "commit", "-m", f"chore(inbox): submit {dest.name}"],
                check=True,
            )
            subprocess.run([git_bin, "push", "origin", args.branch], check=True)
            print(f"Pushed {dest} to origin/{args.branch}.")
            return 0

        if mode == "http":
            resp = upload_excel_to_http_server(packaged_path, server_url=args.server)
            print(
                f"Server graded batch '{resp.get('batch_file')}': "
                f"newly_graded={resp.get('newly_graded')}, total={resp.get('total_submissions')}"
            )
            return 0

        if mode == "local":
            inbox_dir = Path(args.inbox)
            inbox_dir.mkdir(parents=True, exist_ok=True)
            ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
            dest = inbox_dir / f"{ts}_{safe_stem}.xlsx"
            shutil.copy2(packaged_path, dest)
            excel_files = collect_inbox_excels(inbox_dir)
            summary = grade_sources(
                excel_files=excel_files,
                problems_dir=Path(args.problems),
                results_dir=Path(args.results),
                docs_data_dir=Path(args.docs_data),
                regrade=False,
            )
            print(f"Saved batch to {dest} and graded locally.")
            _print_leaderboard(summary["leaderboard"])
            return 0

        print(f"Error: Unsupported submit mode {mode!r}", file=sys.stderr)
        return 1


def _cmd_serve(args: argparse.Namespace) -> int:
    run_server(
        host=args.host,
        port=args.port,
        problems_dir=Path(args.problems),
        inbox_dir=Path(args.inbox),
        results_dir=Path(args.results),
        docs_dir=Path(args.docs),
    )
    return 0


def _cmd_add_problem(args: argparse.Namespace) -> int:
    problems_dir = Path(args.problems)
    zip_bytes = Path(args.tests_zip).read_bytes() if args.tests_zip else None
    source_dir = Path(args.tests_dir) if args.tests_dir else None

    info = create_or_update_problem(
        problems_dir=problems_dir,
        problem_id=args.id,
        title=args.title,
        time_limit_ms=args.time_limit,
        memory_limit_mb=args.memory_limit,
        max_score=args.max_score,
        scoring_mode=args.scoring,
        checker=args.checker,
        float_epsilon=args.epsilon,
        zip_bytes=zip_bytes,
        source_dir=source_dir,
    )
    print(
        f"Created/updated problem {info['problem_id']} ({info['title']}): "
        f"{info['test_count']} test(s), {info['time_limit_ms']}ms, {info['memory_limit_mb']}MB, "
        f"mode={info['scoring_mode']}, checker={info['checker']}."
    )
    if args.push:
        sha = push_problem_to_git(problems_dir.resolve().parent, info["problem_id"], branch=args.branch)
        print(f"Pushed problems/{info['problem_id']} to origin/{args.branch} (commit {sha}).")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="judge",
        description="OfflineJudge - Excel submission judge for local server and GitHub Actions",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_init = subparsers.add_parser("init-template", help="Create a styled Excel submission template")
    p_init.add_argument(
        "-o",
        "--output",
        default="templates/submissions_template.xlsx",
        help="Output .xlsx template path",
    )
    p_init.set_defaults(func=_cmd_init_template)

    p_grade = subparsers.add_parser("grade", help="Grade Excel submissions and generate leaderboard + Excel report")
    p_grade.add_argument("--excel", nargs="+", help="One or more .xlsx files to grade")
    p_grade.add_argument("--inbox", default="inbox", help="Directory containing .xlsx batches")
    p_grade.add_argument("--problems", default="problems", help="Problems directory")
    p_grade.add_argument("--results", default="results", help="Results output directory")
    p_grade.add_argument("--docs-data", default="docs/data", help="Mirror directory for web dashboard")
    p_grade.add_argument("--regrade", action="store_true", help="Ignore cache and regrade all submissions")
    p_grade.add_argument("--code-root", default=None, help="Base folder for relative source_path cells")
    p_grade.set_defaults(func=_cmd_grade)

    p_submit = subparsers.add_parser("submit", help="Package an Excel submission file and send it to judge server")
    p_submit.add_argument("--excel", required=True, help="Path to submission .xlsx file")
    p_submit.add_argument(
        "--mode",
        choices=["github", "git", "http", "local"],
        default="github",
        help="Delivery mode: github (API), git (push), http (LAN server), local (copy + grade)",
    )
    p_submit.add_argument("--repo", default="", help="GitHub repo owner/name (for --mode github)")
    p_submit.add_argument("--branch", default="main", help="Git branch (default: main)")
    p_submit.add_argument("--remote-dir", default="inbox", help="Remote inbox directory in repo")
    p_submit.add_argument("--token", default="", help="GitHub PAT (defaults to GITHUB_TOKEN env var)")
    p_submit.add_argument("--wait", action="store_true", help="Wait for GitHub Actions workflow completion")
    p_submit.add_argument("--timeout", type=int, default=240, help="Wait timeout in seconds")
    p_submit.add_argument(
        "--download-summary",
        default="",
        help="Optional local path to save summary_by_user.xlsx after workflow completes",
    )
    p_submit.add_argument("--server", default="http://127.0.0.1:8000", help="Server URL for --mode http")
    p_submit.add_argument("--inbox", default="inbox", help="Local inbox folder for --mode git/local")
    p_submit.add_argument("--problems", default="problems", help="Problems folder for --mode local")
    p_submit.add_argument("--results", default="results", help="Results folder for --mode local")
    p_submit.add_argument("--docs-data", default="docs/data", help="Dashboard data folder for --mode local")
    p_submit.add_argument("--code-root", default=None, help="Base folder for relative source_path cells")
    p_submit.set_defaults(func=_cmd_submit)

    p_serve = subparsers.add_parser("serve", help="Start local web server + Excel upload API")
    p_serve.add_argument("--host", default="127.0.0.1", help="Bind address")
    p_serve.add_argument("--port", type=int, default=8000, help="Port number")
    p_serve.add_argument("--problems", default="problems", help="Problems directory")
    p_serve.add_argument("--inbox", default="inbox", help="Inbox directory")
    p_serve.add_argument("--results", default="results", help="Results directory")
    p_serve.add_argument("--docs", default="docs", help="Dashboard directory")
    p_serve.set_defaults(func=_cmd_serve)

    p_add_prob = subparsers.add_parser(
        "add-problem",
        help="Create or update a problem and import testcases from a .zip or folder",
    )
    p_add_prob.add_argument("--id", required=True, help="Problem ID (e.g. TWO_SUM)")
    p_add_prob.add_argument("--title", required=True, help="Problem title")
    src_group = p_add_prob.add_mutually_exclusive_group(required=True)
    src_group.add_argument("--tests-zip", help="Path to .zip file containing testcases")
    src_group.add_argument("--tests-dir", help="Path to directory containing testcases")
    p_add_prob.add_argument("--time-limit", type=int, default=1000, help="Time limit in ms (default: 1000)")
    p_add_prob.add_argument("--memory-limit", type=int, default=256, help="Memory limit in MB (default: 256)")
    p_add_prob.add_argument("--max-score", type=float, default=100.0, help="Max score (default: 100)")
    p_add_prob.add_argument("--scoring", choices=["ioi", "icpc"], default="ioi", help="Scoring mode")
    p_add_prob.add_argument("--checker", choices=["token", "exact", "float"], default="token", help="Output checker")
    p_add_prob.add_argument("--epsilon", type=float, default=1e-6, help="Tolerance for float checker")
    p_add_prob.add_argument("--problems", default="problems", help="Problems directory")
    p_add_prob.add_argument("--push", action="store_true", help="Commit and push problem to GitHub origin")
    p_add_prob.add_argument("--branch", default="main", help="Git branch for --push (default: main)")
    p_add_prob.set_defaults(func=_cmd_add_problem)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
