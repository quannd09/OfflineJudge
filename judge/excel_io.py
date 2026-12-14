"""Excel parsing, template creation, upload packaging, and summary report export."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from .engine import normalize_language
from .models import SubmissionInput
from .security import MAX_SOURCE_BYTES, safe_resolve_under, sanitize_excel_cell, sanitize_identifier

HEADER_ALIASES = {
    "submission_id": {"submission_id", "id", "ma_bai_nop", "ma_nop", "sub_id"},
    "user_id": {
        "user_id",
        "username",
        "user",
        "ma_hoc_sinh",
        "ma_hs",
        "mhs",
        "mssv",
        "tai_khoan",
        "hoc_sinh",
        "ma_thi_sinh",
    },
    "full_name": {"full_name", "fullname", "name", "ho_ten", "ho_va_ten", "ten"},
    "group": {"group", "class", "lop", "nhom", "don_vi", "truong", "team"},
    "problem_id": {"problem_id", "problem", "ma_bai", "bai", "de_bai", "prob_id"},
    "language": {"language", "lang", "ngon_ngu", "nn"},
    "source_code": {"source_code", "code", "source", "ma_nguon", "bai_lam"},
    "source_path": {"source_path", "file_path", "path", "duong_dan", "file"},
    "submitted_at": {
        "submitted_at",
        "timestamp",
        "time",
        "thoi_gian",
        "thoi_gian_nop",
        "ngay_nop",
        "dau_thoi_gian",
    },
}

EXT_TO_LANG = {
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".c": "c",
    ".py": "py",
}

EMERALD_FILL = PatternFill("solid", fgColor="047857")
SLATE_SUBHEADER_FILL = PatternFill("solid", fgColor="F4F4F5")
AC_FILL = PatternFill("solid", fgColor="DCFCE7")
PARTIAL_FILL = PatternFill("solid", fgColor="FEF3C7")
ZERO_FILL = PatternFill("solid", fgColor="FEE2E2")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Calibri", size=10, color="18181B")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="18181B")
THIN_SIDE = Side(style="thin", color="E4E4E7")
CELL_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)


def _normalize_header(raw: Any) -> str:
    if raw is None:
        return ""
    text = str(raw).strip()
    text = text.replace("đ", "d").replace("Đ", "D")
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_text).strip("_").lower()
    return cleaned


def _map_columns(header_row: tuple[Any, ...]) -> dict[str, int]:
    col_map: dict[str, int] = {}
    for idx, cell_val in enumerate(header_row):
        norm = _normalize_header(cell_val)
        if not norm:
            continue
        for canonical, aliases in HEADER_ALIASES.items():
            if canonical in col_map:
                continue
            if (
                norm in aliases
                or norm == canonical
                or norm.endswith(f"_{canonical}")
                or norm.startswith(f"{canonical}_")
            ):
                col_map[canonical] = idx
                break
    return col_map


def _cell_str(row: tuple[Any, ...], idx: Optional[int]) -> str:
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    val = row[idx]
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    return str(val).strip()


def _cell_code_str(row: tuple[Any, ...], idx: Optional[int]) -> str:
    if idx is None or idx >= len(row) or row[idx] is None:
        return ""
    return str(row[idx]).replace("\r\n", "\n").replace("\r", "\n")


def _select_submission_sheet(wb: openpyxl.Workbook):
    for name in wb.sheetnames:
        if name.strip().lower() in ("submissions", "bai_nop", "bainop"):
            return wb[name]
    return wb.active


def _build_submission_input(
    *,
    row_num: int,
    raw_sub_id: str,
    raw_user: str,
    full_name: str,
    group: str,
    raw_prob: str,
    raw_lang: str,
    source_code: str,
    source_path: str,
    submitted_at: str,
    batch: str,
    resolved_code_root: Path,
    seen_ids: set[str],
    now_iso: str,
) -> SubmissionInput:
    """Validate fields, resolve optional source_path, and build a normalized SubmissionInput."""
    validation_errors: list[str] = []
    try:
        user_id = sanitize_identifier(raw_user, "user_id")
    except ValueError as exc:
        user_id = raw_user or f"invalid_row_{row_num}"
        validation_errors.append(f"Row {row_num}: {exc}")

    try:
        problem_id = sanitize_identifier(raw_prob, "problem_id")
    except ValueError as exc:
        problem_id = raw_prob or "UNKNOWN"
        validation_errors.append(f"Row {row_num}: {exc}")

    norm_code = (source_code or "").replace("\r\n", "\n").replace("\r", "\n")
    if not norm_code and source_path:
        try:
            resolved = safe_resolve_under(resolved_code_root, source_path)
            if not resolved.exists() or not resolved.is_file():
                validation_errors.append(
                    f"Row {row_num}: source_path not found: {source_path}"
                )
            else:
                raw_bytes = resolved.read_bytes()
                if len(raw_bytes) > MAX_SOURCE_BYTES:
                    validation_errors.append(
                        f"Row {row_num}: source_path exceeds {MAX_SOURCE_BYTES} bytes"
                    )
                else:
                    norm_code = (
                        raw_bytes.decode("utf-8", errors="replace")
                        .replace("\r\n", "\n")
                        .replace("\r", "\n")
                    )
                    if not raw_lang:
                        raw_lang = EXT_TO_LANG.get(resolved.suffix.lower(), "")
        except ValueError as exc:
            validation_errors.append(f"Row {row_num}: {exc}")

    if not raw_lang and source_path:
        raw_lang = EXT_TO_LANG.get(Path(source_path).suffix.lower(), "")
    language = normalize_language(raw_lang)

    digest_input = f"{user_id}|{problem_id}|{language}|{norm_code}"
    content_hash = hashlib.sha256(digest_input.encode("utf-8")).hexdigest()[:16]

    if raw_sub_id:
        try:
            submission_id = sanitize_identifier(raw_sub_id, "submission_id")
        except ValueError as exc:
            submission_id = f"SUB-ROW{row_num}"
            validation_errors.append(f"Row {row_num}: {exc}")
    else:
        base_id = f"SUB-{content_hash[:12].upper()}"
        submission_id = base_id
        suffix = 2
        while submission_id in seen_ids:
            submission_id = f"{base_id}-{suffix}"
            suffix += 1

    seen_ids.add(submission_id)
    return SubmissionInput(
        submission_id=submission_id,
        user_id=user_id,
        full_name=full_name or raw_user,
        group=group,
        problem_id=problem_id,
        language=language,
        source_code=norm_code,
        source_path=source_path,
        submitted_at=submitted_at or now_iso,
        batch_name=batch,
        content_hash=content_hash,
        validation_error="; ".join(validation_errors),
    )


def _parse_tabular_rows(
    header_row: tuple[Any, ...],
    rows_iter,
    source_label: str,
    resolved_code_root: Path,
    batch: str,
) -> list[SubmissionInput]:
    col_map = _map_columns(header_row)
    required_cols = ("user_id", "problem_id")
    missing = [c for c in required_cols if c not in col_map]
    if missing:
        raise ValueError(
            f"Missing required columns in {source_label}: {', '.join(missing)}"
        )

    submissions: list[SubmissionInput] = []
    seen_ids: set[str] = set()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for row_num, row in enumerate(rows_iter, start=2):
        if row is None or all(v is None or str(v).strip() == "" for v in row):
            continue
        raw_user = _cell_str(row, col_map.get("user_id"))
        if raw_user.startswith("#"):
            continue
        submissions.append(
            _build_submission_input(
                row_num=row_num,
                raw_sub_id=_cell_str(row, col_map.get("submission_id")),
                raw_user=raw_user,
                full_name=_cell_str(row, col_map.get("full_name")),
                group=_cell_str(row, col_map.get("group")),
                raw_prob=_cell_str(row, col_map.get("problem_id")),
                raw_lang=_cell_str(row, col_map.get("language")),
                source_code=_cell_code_str(row, col_map.get("source_code")),
                source_path=_cell_str(row, col_map.get("source_path")),
                submitted_at=_cell_str(row, col_map.get("submitted_at")),
                batch=batch,
                resolved_code_root=resolved_code_root,
                seen_ids=seen_ids,
                now_iso=now_iso,
            )
        )
    return submissions


def parse_excel_submissions(
    excel_path: Path,
    code_root: Optional[Path] = None,
    batch_name: Optional[str] = None,
) -> list[SubmissionInput]:
    """Read and validate submissions from an Excel workbook."""
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel file not found: {excel_path}")

    resolved_code_root = (code_root or excel_path.parent).resolve()
    batch = batch_name or excel_path.name

    wb = openpyxl.load_workbook(excel_path, data_only=True, read_only=True)
    try:
        ws = _select_submission_sheet(wb)
        rows_iter = ws.iter_rows(values_only=True)
        try:
            header_row = next(rows_iter)
        except StopIteration:
            return []
        return _parse_tabular_rows(
            header_row=header_row,
            rows_iter=rows_iter,
            source_label=excel_path.name,
            resolved_code_root=resolved_code_root,
            batch=batch,
        )
    finally:
        wb.close()


def parse_csv_submissions(
    csv_path: Path,
    code_root: Optional[Path] = None,
    batch_name: Optional[str] = None,
) -> list[SubmissionInput]:
    """Read and validate submissions from a UTF-8 CSV file (e.g. Google Sheets export)."""
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    resolved_code_root = (code_root or csv_path.parent).resolve()
    batch = batch_name or csv_path.name

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header_row = tuple(next(reader))
        except StopIteration:
            return []
        return _parse_tabular_rows(
            header_row=header_row,
            rows_iter=(tuple(r) for r in reader),
            source_label=csv_path.name,
            resolved_code_root=resolved_code_root,
            batch=batch,
        )


def parse_json_submissions(
    json_path: Path,
    code_root: Optional[Path] = None,
    batch_name: Optional[str] = None,
) -> list[SubmissionInput]:
    """Read and validate submissions from a JSON batch file (e.g. Google Apps Script push)."""
    if not json_path.exists():
        raise FileNotFoundError(f"JSON file not found: {json_path}")

    resolved_code_root = (code_root or json_path.parent).resolve()
    raw = json.loads(json_path.read_text(encoding="utf-8"))
    if isinstance(raw, dict):
        items = raw.get("submissions") or []
        batch = batch_name or str(raw.get("batch_name") or json_path.name)
    elif isinstance(raw, list):
        items = raw
        batch = batch_name or json_path.name
    else:
        raise ValueError(f"Unsupported JSON batch structure in {json_path.name}")

    submissions: list[SubmissionInput] = []
    seen_ids: set[str] = set()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        raw_user = str(item.get("user_id") or "").strip()
        if raw_user.startswith("#"):
            continue
        submissions.append(
            _build_submission_input(
                row_num=idx,
                raw_sub_id=str(item.get("submission_id") or "").strip(),
                raw_user=raw_user,
                full_name=str(item.get("full_name") or "").strip(),
                group=str(item.get("group") or "").strip(),
                raw_prob=str(item.get("problem_id") or "").strip(),
                raw_lang=str(item.get("language") or "").strip(),
                source_code=str(item.get("source_code") or ""),
                source_path=str(item.get("source_path") or "").strip(),
                submitted_at=str(item.get("submitted_at") or "").strip(),
                batch=batch,
                resolved_code_root=resolved_code_root,
                seen_ids=seen_ids,
                now_iso=now_iso,
            )
        )
    return submissions


def parse_submission_batch(
    batch_path: Path,
    code_root: Optional[Path] = None,
    batch_name: Optional[str] = None,
) -> list[SubmissionInput]:
    """Dispatch submission batch parsing by file extension (.xlsx, .csv, .json)."""
    ext = batch_path.suffix.lower()
    if ext == ".json":
        return parse_json_submissions(batch_path, code_root=code_root, batch_name=batch_name)
    if ext == ".csv":
        return parse_csv_submissions(batch_path, code_root=code_root, batch_name=batch_name)
    return parse_excel_submissions(batch_path, code_root=code_root, batch_name=batch_name)


def _style_header_row(ws, num_cols: int) -> None:
    ws.row_dimensions[1].height = 26
    for col_idx in range(1, num_cols + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = EMERALD_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = CELL_BORDER


def _autofit_columns(ws, min_width: int = 12, max_width: int = 44) -> None:
    for col_idx in range(1, ws.max_column + 1):
        max_len = 0
        for row_idx in range(1, ws.max_row + 1):
            val = ws.cell(row=row_idx, column=col_idx).value
            if val is None:
                continue
            first_line = str(val).splitlines()[0] if str(val) else ""
            max_len = max(max_len, len(first_line))
        ws.column_dimensions[get_column_letter(col_idx)].width = max(
            min_width, min(max_width, max_len + 4)
        )


def create_submission_template(output_path: Path) -> Path:
    """Generate a ready-to-use Excel submission template with sample rows and instructions."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Submissions"

    headers = [
        "submission_id",
        "user_id",
        "full_name",
        "group",
        "problem_id",
        "language",
        "source_code",
        "source_path",
        "submitted_at",
    ]
    ws.append(headers)
    _style_header_row(ws, len(headers))
    ws.freeze_panes = "A2"

    samples = [
        [
            "SUB-001",
            "hs001",
            "Nguyen Minh Anh",
            "11A1",
            "APLUSB",
            "cpp",
            "#include <iostream>\nusing namespace std;\nint main() {\n  long long a, b;\n  if (cin >> a >> b) cout << (a + b) << '\\n';\n  return 0;\n}",
            "",
            "2026-12-14 08:10:00",
        ],
        [
            "SUB-002",
            "hs001",
            "Nguyen Minh Anh",
            "11A1",
            "ARRAY_SUM",
            "py",
            "import sys\ndata = list(map(int, sys.stdin.read().split()))\nn = data[0]\narr = data[1:1+n]\nprint(sum(arr), max(arr))\n",
            "",
            "2026-12-14 08:15:00",
        ],
        [
            "SUB-003",
            "hs001",
            "Nguyen Minh Anh",
            "11A1",
            "FLOAT_AVG",
            "py",
            "import sys\ndata = list(map(float, sys.stdin.read().split()))\nn = int(data[0])\narr = data[1:1+n]\nprint(f'{sum(arr)/n:.6f}')\n",
            "",
            "2026-12-14 08:20:00",
        ],
        [
            "SUB-004",
            "hs002",
            "Tran Gia Bao",
            "11A1",
            "APLUSB",
            "cpp",
            "#include <iostream>\nusing namespace std;\nint main() {\n  int a, b;\n  if (cin >> a >> b) cout << (a + b) << '\\n';\n  return 0;\n}",
            "",
            "2026-12-14 08:12:00",
        ],
        [
            "SUB-005",
            "hs002",
            "Tran Gia Bao",
            "11A1",
            "ARRAY_SUM",
            "cpp",
            "#include <iostream>\nusing namespace std;\nint main() {\n  int n; cin >> n;\n  long long s = 0, mx = 0;\n  for (int i = 0; i < n; ++i) {\n    long long x; cin >> x;\n    s += x;\n    if (i == 0 || x > mx) mx = x;\n  }\n  cout << s << ' ' << mx << '\\n';\n  return 0;\n}",
            "",
            "2026-12-14 08:25:00",
        ],
        [
            "SUB-006",
            "hs003",
            "Le Hoang Nam",
            "11A2",
            "APLUSB",
            "py",
            "a, b = map(int, input().split())\nprint(a + b)\n",
            "",
            "2026-12-14 08:18:00",
        ],
        [
            "SUB-007",
            "hs003",
            "Le Hoang Nam",
            "11A2",
            "FLOAT_AVG",
            "cpp",
            "#include <iostream>\nint main() { std::cout << missing_var; return 0; }",
            "",
            "2026-12-14 08:30:00",
        ],
    ]

    for row_data in samples:
        ws.append(row_data)

    for row_idx in range(2, ws.max_row + 1):
        ws.row_dimensions[row_idx].height = 42
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.font = BODY_FONT
            cell.border = CELL_BORDER
            cell.alignment = Alignment(
                vertical="top",
                wrap_text=(col_idx == 7),
            )

    dv = DataValidation(type="list", formula1='"cpp,c,py"', allow_blank=True)
    ws.add_data_validation(dv)
    dv.add("F2:F500")

    _autofit_columns(ws, min_width=14, max_width=48)
    ws.column_dimensions["G"].width = 52

    guide = wb.create_sheet("HuongDan")
    guide.append(["Cot", "Bat buoc", "Mo ta"])
    _style_header_row(guide, 3)
    guide_rows = [
        ["submission_id", "Khong", "Ma bai nop duy nhat. Neu de trong, he thong tu sinh theo noi dung bai nop."],
        ["user_id", "Co", "Ma thi sinh / hoc sinh (chi gom chu, so, dau gach duoi, gach ngang, dau cham)."],
        ["full_name", "Khuyen nghi", "Ho va ten day du de hien thi tren bang xep hang."],
        ["group", "Khong", "Lop, nhom hoac don vi cua thi sinh."],
        ["problem_id", "Co", "Ma bai tap khop voi thu muc trong problems/ (vi du: APLUSB, ARRAY_SUM, FLOAT_AVG)."],
        ["language", "Co*", "Ngon ngu: cpp, c, py. Neu dung source_path co duoi file, he thong co the tu suy ra."],
        ["source_code", "Co*", "Ma nguon dan truc tiep vao o Excel (hoac dung source_path de tro toi file code)."],
        ["source_path", "Khong", "Duong dan tuong doi toi file code tren may. Khi dung lenh submit, he thong tu dong goi noi dung file vao source_code."],
        ["submitted_at", "Khong", "Thoi gian nop bai (YYYY-MM-DD HH:MM:SS)."],
    ]
    for r in guide_rows:
        guide.append(r)
    for row_idx in range(2, guide.max_row + 1):
        for col_idx in range(1, 4):
            c = guide.cell(row=row_idx, column=col_idx)
            c.font = BODY_FONT
            c.border = CELL_BORDER
            c.alignment = Alignment(vertical="top", wrap_text=True)
    _autofit_columns(guide, min_width=16, max_width=64)

    wb.save(output_path)
    return output_path


def package_excel_for_upload(
    input_excel: Path,
    output_excel: Path,
    code_root: Optional[Path] = None,
) -> tuple[Path, int]:
    """Resolve external source_path references and write a self-contained Excel file."""
    submissions = parse_excel_submissions(input_excel, code_root=code_root)
    output_excel.parent.mkdir(parents=True, exist_ok=True)

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Submissions"
    headers = [
        "submission_id",
        "user_id",
        "full_name",
        "group",
        "problem_id",
        "language",
        "source_code",
        "submitted_at",
    ]
    ws.append(headers)
    _style_header_row(ws, len(headers))
    ws.freeze_panes = "A2"

    for sub in submissions:
        if sub.validation_error:
            raise ValueError(sub.validation_error)
        ws.append(
            [
                sub.submission_id,
                sub.user_id,
                sub.full_name,
                sub.group,
                sub.problem_id,
                sub.language,
                sub.source_code,
                sub.submitted_at,
            ]
        )

    for row_idx in range(2, ws.max_row + 1):
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=row_idx, column=col_idx)
            c.font = BODY_FONT
            c.border = CELL_BORDER
            c.alignment = Alignment(vertical="top", wrap_text=(col_idx == 7))

    _autofit_columns(ws, min_width=14, max_width=48)
    ws.column_dimensions["G"].width = 52
    wb.save(output_excel)
    return output_excel, len(submissions)


def export_summary_excel(
    leaderboard: dict[str, Any],
    submissions: list[dict[str, Any]],
    output_path: Path,
) -> Path:
    """Export 3-sheet summary workbook (Leaderboard, Submissions, Problem Stats)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()

    # Sheet 1: Leaderboard
    ws_lb = wb.active
    ws_lb.title = "Leaderboard"
    problem_ids = [p["problem_id"] for p in leaderboard.get("problems", [])]
    lb_headers = [
        "Rank",
        "User ID",
        "Full Name",
        "Group",
        "Total Score",
        "Max Score",
        "Solved",
        "Attempted",
        "Submissions",
        "AC Rate (%)",
        "Best Time (ms)",
        "Last Submitted",
        *problem_ids,
    ]
    ws_lb.append(lb_headers)
    _style_header_row(ws_lb, len(lb_headers))
    ws_lb.freeze_panes = "A2"

    for user in leaderboard.get("users", []):
        row_vals: list[Any] = [
            user["rank"],
            sanitize_excel_cell(user["user_id"]),
            sanitize_excel_cell(user["full_name"]),
            sanitize_excel_cell(user["group"]),
            round(float(user["total_score"]), 2),
            round(float(user["max_possible_score"]), 2),
            user["solved_count"],
            user["attempted_count"],
            user["total_submissions"],
            round(float(user["ac_rate"]), 1),
            round(float(user["total_best_time_ms"]), 2),
            sanitize_excel_cell(user["last_submitted_at"]),
        ]
        user_probs = user.get("problems", {})
        for pid in problem_ids:
            pinfo = user_probs.get(pid)
            if pinfo is None:
                row_vals.append("-")
            else:
                row_vals.append(round(float(pinfo["best_score"]), 2))
        ws_lb.append(row_vals)

        row_idx = ws_lb.max_row
        for col_idx in range(1, len(lb_headers) + 1):
            cell = ws_lb.cell(row=row_idx, column=col_idx)
            cell.font = BOLD_FONT if col_idx in (1, 5) else BODY_FONT
            cell.border = CELL_BORDER
            if col_idx >= 5 and col_idx != 12:
                cell.alignment = Alignment(horizontal="right", vertical="center")
            else:
                cell.alignment = Alignment(vertical="center")

        # Highlight per-problem score cells
        for offset, pid in enumerate(problem_ids):
            col_idx = 13 + offset
            pinfo = user_probs.get(pid)
            cell = ws_lb.cell(row=row_idx, column=col_idx)
            cell.alignment = Alignment(horizontal="right", vertical="center")
            if pinfo is None:
                continue
            if pinfo.get("solved"):
                cell.fill = AC_FILL
            elif float(pinfo.get("best_score", 0.0)) > 0:
                cell.fill = PARTIAL_FILL
            else:
                cell.fill = ZERO_FILL

    _autofit_columns(ws_lb, min_width=11, max_width=32)

    # Sheet 2: Submissions
    ws_sub = wb.create_sheet("Submissions")
    sub_headers = [
        "Submission ID",
        "User ID",
        "Full Name",
        "Group",
        "Problem ID",
        "Language",
        "Verdict",
        "Score",
        "Max Score",
        "Passed Tests",
        "Total Tests",
        "Max Time (ms)",
        "Batch",
        "Submitted At",
        "Note",
    ]
    ws_sub.append(sub_headers)
    _style_header_row(ws_sub, len(sub_headers))
    ws_sub.freeze_panes = "A2"

    for sub in submissions:
        note = ""
        if sub.get("compile_output"):
            note = str(sub["compile_output"]).splitlines()[0][:180]
        ws_sub.append(
            [
                sanitize_excel_cell(sub["submission_id"]),
                sanitize_excel_cell(sub["user_id"]),
                sanitize_excel_cell(sub.get("full_name", "")),
                sanitize_excel_cell(sub.get("group", "")),
                sanitize_excel_cell(sub["problem_id"]),
                sanitize_excel_cell(sub["language"]),
                sanitize_excel_cell(sub["verdict"]),
                round(float(sub["score"]), 2),
                round(float(sub["max_score"]), 2),
                int(sub["passed_tests"]),
                int(sub["total_tests"]),
                round(float(sub["max_time_ms"]), 2),
                sanitize_excel_cell(sub.get("batch_name", "")),
                sanitize_excel_cell(sub.get("submitted_at", "")),
                sanitize_excel_cell(note),
            ]
        )
        r_idx = ws_sub.max_row
        for c_idx in range(1, len(sub_headers) + 1):
            c = ws_sub.cell(row=r_idx, column=c_idx)
            c.font = BODY_FONT
            c.border = CELL_BORDER
            if c_idx == 7:
                c.alignment = Alignment(horizontal="center", vertical="center")
                verdict = sub["verdict"]
                if verdict == "AC":
                    c.fill = AC_FILL
                elif float(sub["score"]) > 0:
                    c.fill = PARTIAL_FILL
                else:
                    c.fill = ZERO_FILL
            elif c_idx in (8, 9, 10, 11, 12):
                c.alignment = Alignment(horizontal="right", vertical="center")
            else:
                c.alignment = Alignment(vertical="center")

    _autofit_columns(ws_sub, min_width=11, max_width=40)

    # Sheet 3: Problem Stats
    ws_ps = wb.create_sheet("Problem Stats")
    ps_headers = [
        "Problem ID",
        "Title",
        "Max Score",
        "Scoring Mode",
        "Total Submissions",
        "Unique Users",
        "Solved Users",
        "User AC Rate (%)",
        "Avg Best Score",
    ]
    ws_ps.append(ps_headers)
    _style_header_row(ws_ps, len(ps_headers))
    ws_ps.freeze_panes = "A2"

    for prob in leaderboard.get("problems", []):
        ws_ps.append(
            [
                sanitize_excel_cell(prob["problem_id"]),
                sanitize_excel_cell(prob["title"]),
                round(float(prob["max_score"]), 2),
                sanitize_excel_cell(prob["scoring_mode"].upper()),
                prob["total_submissions"],
                prob["unique_users"],
                prob["solved_users"],
                round(float(prob["user_ac_rate"]), 1),
                round(float(prob["avg_best_score"]), 2),
            ]
        )
        r_idx = ws_ps.max_row
        for c_idx in range(1, len(ps_headers) + 1):
            c = ws_ps.cell(row=r_idx, column=c_idx)
            c.font = BODY_FONT
            c.border = CELL_BORDER
            if c_idx >= 3 and c_idx != 4:
                c.alignment = Alignment(horizontal="right", vertical="center")
            else:
                c.alignment = Alignment(vertical="center")

    _autofit_columns(ws_ps, min_width=13, max_width=40)

    wb.save(output_path)
    return output_path
