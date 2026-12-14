"""Persistent JSON and Excel storage plus incremental batch grading."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Optional

from .aggregator import aggregate_results
from .engine import grade_submission, load_problems
from .excel_io import export_summary_excel, parse_submission_batch


def load_existing_submissions(results_dir: Path) -> dict[str, dict[str, Any]]:
    """Load previously graded submissions keyed by submission_id."""
    sub_file = results_dir / "submissions.json"
    if not sub_file.exists():
        return {}
    raw = json.loads(sub_file.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else raw.get("submissions", [])
    return {str(item["submission_id"]): item for item in items if "submission_id" in item}


def save_all_outputs(
    submissions: list[dict[str, Any]],
    leaderboard: dict[str, Any],
    results_dir: Path,
    docs_data_dir: Optional[Path] = None,
    problems_dir: Optional[Path] = None,
) -> None:
    """Write submissions.json, leaderboard.json, summary_by_user.xlsx (and mirror to docs/data)."""
    results_dir.mkdir(parents=True, exist_ok=True)
    sub_json_path = results_dir / "submissions.json"
    lb_json_path = results_dir / "leaderboard.json"
    summary_xlsx_path = results_dir / "summary_by_user.xlsx"

    sorted_subs = sorted(
        submissions,
        key=lambda s: (str(s.get("submitted_at", "")), str(s.get("submission_id", ""))),
        reverse=True,
    )

    sub_json_path.write_text(
        json.dumps(sorted_subs, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    lb_json_path.write_text(
        json.dumps(leaderboard, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    export_summary_excel(leaderboard, sorted_subs, summary_xlsx_path)

    if docs_data_dir is not None:
        docs_data_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(sub_json_path, docs_data_dir / "submissions.json")
        shutil.copy2(lb_json_path, docs_data_dir / "leaderboard.json")
        shutil.copy2(summary_xlsx_path, docs_data_dir / "summary_by_user.xlsx")
        if problems_dir is not None and problems_dir.exists():
            stmt_out_dir = docs_data_dir / "statements"
            if stmt_out_dir.exists():
                shutil.rmtree(stmt_out_dir)
            stmt_out_dir.mkdir(parents=True, exist_ok=True)
            for pdir in sorted(problems_dir.iterdir()):
                if not pdir.is_dir():
                    continue
                stmt_file = pdir / "statement.md"
                if stmt_file.exists():
                    shutil.copy2(stmt_file, stmt_out_dir / f"{pdir.name}.md")


def collect_inbox_batches(inbox_dir: Path) -> list[Path]:
    """Return sorted list of .xlsx, .json, and .csv files under inbox_dir."""
    if not inbox_dir.exists():
        return []
    supported = {".xlsx", ".json", ".csv"}
    files = [
        p
        for p in sorted(inbox_dir.rglob("*"))
        if p.is_file() and p.suffix.lower() in supported and not p.name.startswith("~$")
    ]
    return files


def collect_inbox_excels(inbox_dir: Path) -> list[Path]:
    """Return sorted list of .xlsx files under inbox_dir, ignoring Excel temp lock files."""
    if not inbox_dir.exists():
        return []
    return [
        p
        for p in sorted(inbox_dir.rglob("*.xlsx"))
        if p.is_file() and not p.name.startswith("~$")
    ]


def grade_sources(
    excel_files: list[Path],
    problems_dir: Path,
    results_dir: Path,
    docs_data_dir: Optional[Path] = None,
    regrade: bool = False,
    code_root: Optional[Path] = None,
) -> dict[str, Any]:
    """Parse batch files (.xlsx/.csv/.json), grade ungraded/changed submissions, and persist outputs."""
    problems = load_problems(problems_dir)
    existing: dict[str, dict[str, Any]] = {} if regrade else load_existing_submissions(results_dir)

    parsed_submissions = []
    for batch_path in excel_files:
        parsed_submissions.extend(
            parse_submission_batch(batch_path, code_root=code_root)
        )

    newly_graded = 0
    skipped_cached = 0

    for sub in parsed_submissions:
        cached = existing.get(sub.submission_id)
        if (
            not regrade
            and cached is not None
            and cached.get("content_hash") == sub.content_hash
            and cached.get("problem_id") == sub.problem_id
            and not sub.validation_error
        ):
            skipped_cached += 1
            continue

        result = grade_submission(sub, problems, problems_dir)
        existing[sub.submission_id] = result.to_dict()
        newly_graded += 1

    all_submissions = list(existing.values())
    leaderboard = aggregate_results(all_submissions, problems, problems_dir=problems_dir)
    save_all_outputs(
        all_submissions,
        leaderboard,
        results_dir,
        docs_data_dir,
        problems_dir=problems_dir,
    )

    return {
        "excel_files_count": len(excel_files),
        "parsed_count": len(parsed_submissions),
        "newly_graded": newly_graded,
        "skipped_cached": skipped_cached,
        "total_submissions": len(all_submissions),
        "leaderboard": leaderboard,
    }
