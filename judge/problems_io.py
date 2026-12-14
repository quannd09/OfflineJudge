"""Problem creation, testcase pairing (.zip / folder / inline), and git push helpers."""

from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any

from .engine import count_testcases, load_problems
from .security import sanitize_identifier

MAX_ZIP_ENTRIES = 500
MAX_ZIP_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_PROBLEM_UPLOAD_BYTES = 40 * 1024 * 1024

INPUT_EXTS = {".in", ".inp"}
OUTPUT_EXTS = {".out", ".ans"}


def _natural_sort_key(text: str) -> list[Any]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def _pair_test_files(entries: list[tuple[str, bytes]]) -> list[tuple[str, bytes, bytes]]:
    """Pair input/output test files supporting flat (.in/.out, .inp/.ans) and Themis subfolders."""
    by_dir: dict[str, dict[str, tuple[str, bytes]]] = {}
    for raw_name, content in entries:
        posix = PurePosixPath(raw_name.replace("\\", "/"))
        parts = posix.parts
        if not parts or any(p.startswith(".") or p == "__MACOSX" for p in parts):
            continue
        ext = posix.suffix.lower()
        if ext not in INPUT_EXTS and ext not in OUTPUT_EXTS:
            continue
        parent = str(posix.parent)
        by_dir.setdefault(parent, {})[posix.name] = (ext, content)

    discovered: list[tuple[str, bytes, bytes]] = []

    for parent, files in by_dir.items():
        inputs_by_stem: dict[str, tuple[str, bytes]] = {}
        outputs_by_stem: dict[str, tuple[str, bytes]] = {}
        for fname, (ext, content) in files.items():
            stem = PurePosixPath(fname).stem.lower()
            if ext in INPUT_EXTS:
                inputs_by_stem[stem] = (fname, content)
            elif ext in OUTPUT_EXTS:
                outputs_by_stem[stem] = (fname, content)

        matched_stems = sorted(set(inputs_by_stem) & set(outputs_by_stem), key=_natural_sort_key)
        if matched_stems:
            for stem in matched_stems:
                sort_label = f"{parent}/{stem}" if parent != "." else stem
                discovered.append((sort_label, inputs_by_stem[stem][1], outputs_by_stem[stem][1]))
            continue

        # Fallback for Themis-style folders: Test01/BAI.INP + Test01/BAI.OUT (or different stems)
        in_items = [(fname, c) for fname, (ext, c) in files.items() if ext in INPUT_EXTS]
        out_items = [(fname, c) for fname, (ext, c) in files.items() if ext in OUTPUT_EXTS]
        if len(in_items) == 1 and len(out_items) == 1:
            sort_label = parent if parent != "." else PurePosixPath(in_items[0][0]).stem
            discovered.append((sort_label, in_items[0][1], out_items[0][1]))

    if not discovered:
        raise ValueError(
            "Không tìm thấy cặp file test hợp lệ (.in/.out, .inp/.out, .in/.ans hoặc thư mục Test01/*.inp + *.out)."
        )

    discovered.sort(key=lambda item: _natural_sort_key(item[0]))
    width = 3 if len(discovered) >= 100 else 2
    return [
        (f"{idx:0{width}d}", in_bytes, out_bytes)
        for idx, (_, in_bytes, out_bytes) in enumerate(discovered, start=1)
    ]


def extract_test_pairs_from_zip(zip_bytes: bytes) -> list[tuple[str, bytes, bytes]]:
    """Safely inspect and extract paired testcases from a .zip archive in memory."""
    if not zip_bytes.startswith(b"PK\x03\x04"):
        raise ValueError("File tải lên không phải định dạng .zip hợp lệ.")

    entries: list[tuple[str, bytes]] = []
    total_size = 0
    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ValueError(f"File zip vượt quá giới hạn {MAX_ZIP_ENTRIES} mục.")
        for info in infos:
            if info.is_dir():
                continue
            member_name = info.filename.replace("\\", "/")
            if member_name.startswith("/") or ".." in PurePosixPath(member_name).parts:
                raise ValueError(f"Đường dẫn không an toàn trong file zip: {info.filename!r}")
            total_size += info.file_size
            if total_size > MAX_ZIP_UNCOMPRESSED_BYTES:
                raise ValueError("Tổng dung lượng giải nén vượt quá 50 MB.")
            entries.append((member_name, zf.read(info.filename)))

    return _pair_test_files(entries)


def extract_test_pairs_from_dir(source_dir: Path) -> list[tuple[str, bytes, bytes]]:
    """Collect and pair testcases from a local folder."""
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Không tìm thấy thư mục bộ test: {source_dir}")
    entries: list[tuple[str, bytes]] = []
    for path in sorted(source_dir.rglob("*")):
        if path.is_file():
            rel = path.relative_to(source_dir).as_posix()
            entries.append((rel, path.read_bytes()))
    return _pair_test_files(entries)


def create_or_update_problem(
    *,
    problems_dir: Path,
    problem_id: str,
    title: str,
    time_limit_ms: int = 1000,
    memory_limit_mb: int = 256,
    max_score: float = 100.0,
    scoring_mode: str = "ioi",
    checker: str = "token",
    float_epsilon: float = 1e-6,
    zip_bytes: bytes | None = None,
    source_dir: Path | None = None,
    inline_tests: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create or update problems/<problem_id>/problem.json and tests/*.in, *.out."""
    clean_id = sanitize_identifier(problem_id, "problem_id", max_len=48)
    clean_title = (title or "").strip() or clean_id

    t_ms = int(time_limit_ms)
    m_mb = int(memory_limit_mb)
    m_score = float(max_score)
    mode = (scoring_mode or "ioi").strip().lower()
    chk = (checker or "token").strip().lower()
    eps = float(float_epsilon)

    if not (100 <= t_ms <= 30000):
        raise ValueError("time_limit_ms phải nằm trong khoảng 100..30000 ms.")
    if not (16 <= m_mb <= 2048):
        raise ValueError("memory_limit_mb phải nằm trong khoảng 16..2048 MB.")
    if m_score <= 0:
        raise ValueError("max_score phải lớn hơn 0.")
    if mode not in ("ioi", "icpc"):
        raise ValueError("scoring_mode phải là 'ioi' hoặc 'icpc'.")
    if chk not in ("token", "exact", "float"):
        raise ValueError("checker phải là 'token', 'exact' hoặc 'float'.")

    if zip_bytes is not None:
        pairs = extract_test_pairs_from_zip(zip_bytes)
    elif source_dir is not None:
        pairs = extract_test_pairs_from_dir(source_dir)
    elif inline_tests:
        pairs = []
        width = 3 if len(inline_tests) >= 100 else 2
        for idx, item in enumerate(inline_tests, start=1):
            in_str = str(item.get("input", ""))
            out_str = str(item.get("output", ""))
            if not out_str.strip() and not in_str.strip():
                continue
            tid = f"{idx:0{width}d}"
            pairs.append((tid, in_str.encode("utf-8"), out_str.encode("utf-8")))
        if not pairs:
            raise ValueError("Cần ít nhất 1 test có dữ liệu Input/Output.")
    else:
        raise ValueError("Cần cung cấp file .zip bộ test, thư mục test hoặc danh sách test nhập tay.")

    prob_dir = problems_dir / clean_id
    prob_dir.mkdir(parents=True, exist_ok=True)
    tests_dir = prob_dir / "tests"
    if tests_dir.exists():
        shutil.rmtree(tests_dir)
    tests_dir.mkdir(parents=True, exist_ok=True)

    cfg = {
        "problem_id": clean_id,
        "title": clean_title,
        "time_limit_ms": t_ms,
        "memory_limit_mb": m_mb,
        "max_score": round(m_score, 2) if m_score != int(m_score) else int(m_score),
        "scoring_mode": mode,
        "checker": chk,
    }
    if chk == "float":
        cfg["float_epsilon"] = eps

    (prob_dir / "problem.json").write_text(
        json.dumps(cfg, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    for tid, in_bytes, out_bytes in pairs:
        (tests_dir / f"{tid}.in").write_bytes(in_bytes)
        (tests_dir / f"{tid}.out").write_bytes(out_bytes)

    return {
        **cfg,
        "float_epsilon": eps,
        "test_count": len(pairs),
    }


def list_problems_detailed(problems_dir: Path) -> list[dict[str, Any]]:
    """Return all configured problems with their discovered testcase count and statement status."""
    problems = load_problems(problems_dir)
    out: list[dict[str, Any]] = []
    for pid in sorted(problems.keys()):
        cfg = problems[pid]
        pdir = problems_dir / pid
        d = cfg.to_dict()
        d["test_count"] = count_testcases(pdir)
        d["has_statement"] = (pdir / "statement.md").exists()
        out.append(d)
    return out


def push_problem_to_git(repo_dir: Path, problem_id: str, branch: str = "main") -> str:
    """Stage problems/<problem_id>, commit if changed, pull --rebase, and push to origin."""
    clean_id = sanitize_identifier(problem_id, "problem_id", max_len=48)
    git_bin = shutil.which("git") or "git"
    rel_target = f"problems/{clean_id}"

    subprocess.run([git_bin, "-C", str(repo_dir), "add", rel_target], check=True)
    diff_res = subprocess.run(
        [git_bin, "-C", str(repo_dir), "diff", "--cached", "--quiet"],
        check=False,
    )
    if diff_res.returncode != 0:
        subprocess.run(
            [git_bin, "-C", str(repo_dir), "commit", "-m", f"feat(problems): add or update {clean_id}"],
            check=True,
        )
    subprocess.run(
        [git_bin, "-C", str(repo_dir), "pull", "--rebase", "origin", branch],
        check=True,
    )
    subprocess.run(
        [git_bin, "-C", str(repo_dir), "push", "origin", branch],
        check=True,
    )
    sha_res = subprocess.run(
        [git_bin, "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=True,
    )
    return sha_res.stdout.strip()
