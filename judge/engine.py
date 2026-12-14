"""Cross-platform sandboxed compiler, runner, and testcase grader."""

from __future__ import annotations

import json
import math
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import zipfile
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

from .checker import check_output
from .models import ProblemConfig, SubmissionInput, SubmissionResult, TestcaseResult
from .security import MAX_OUTPUT_BYTES, MAX_SOURCE_BYTES, build_sanitized_env

LANGUAGE_ALIASES = {
    "cpp": "cpp",
    "c++": "cpp",
    "cc": "cpp",
    "cxx": "cpp",
    "c": "c",
    "py": "py",
    "python": "py",
    "python3": "py",
}

VERDICT_PRIORITY = ("SE", "MLE", "TLE", "RTE", "WA", "AC")


def normalize_language(raw: str) -> str:
    key = (raw or "").strip().lower()
    return LANGUAGE_ALIASES.get(key, key)


def load_problems(problems_dir: Path) -> dict[str, ProblemConfig]:
    """Load all problem definitions from problems_dir/*/problem.json."""
    problems: dict[str, ProblemConfig] = {}
    if not problems_dir.exists():
        return problems
    for entry in sorted(problems_dir.iterdir()):
        if not entry.is_dir():
            continue
        cfg_file = entry / "problem.json"
        if not cfg_file.exists():
            continue
        raw = json.loads(cfg_file.read_text(encoding="utf-8"))
        cfg = ProblemConfig.from_dict(raw)
        problems[cfg.problem_id] = cfg
    return problems


@dataclass
class TestcaseSpec:
    test_id: str
    in_path: Path | None = None
    out_path: Path | None = None
    zip_path: Path | None = None
    zip_in_member: str = ""
    zip_out_member: str = ""


def _natural_sort_key(text: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def discover_testcases(problem_dir: Path) -> list[tuple[str, Path, Path]]:
    """Return sorted list of (test_id, input_path, expected_output_path) from tests/ directory."""
    tests_dir = problem_dir / "tests"
    if not tests_dir.exists():
        return []
    cases: list[tuple[str, Path, Path]] = []
    for in_file in sorted(tests_dir.glob("*.in"), key=lambda p: _natural_sort_key(p.stem)):
        out_file = in_file.with_suffix(".out")
        if out_file.exists():
            cases.append((in_file.stem, in_file, out_file))
    return cases


def discover_testcase_specs(problem_dir: Path) -> list[TestcaseSpec]:
    """Discover testcases from tests/ folder first, falling back to tests.zip."""
    disk_cases = discover_testcases(problem_dir)
    if disk_cases:
        return [
            TestcaseSpec(test_id=tid, in_path=ip, out_path=op)
            for tid, ip, op in disk_cases
        ]

    zip_path = problem_dir / "tests.zip"
    if not zip_path.exists():
        return []

    in_exts = {".in", ".inp"}
    out_exts = {".out", ".ans"}
    by_dir: dict[str, dict[str, tuple[str, str]]] = {}

    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            member = info.filename.replace("\\", "/")
            posix = PurePosixPath(member)
            parts = posix.parts
            if not parts or any(p.startswith(".") or p == "__MACOSX" for p in parts):
                continue
            ext = posix.suffix.lower()
            if ext not in in_exts and ext not in out_exts:
                continue
            parent = str(posix.parent)
            by_dir.setdefault(parent, {})[posix.name] = (ext, info.filename)

    raw_pairs: list[tuple[str, str, str, str]] = []
    for parent, files in by_dir.items():
        ins: dict[str, tuple[str, str]] = {}
        outs: dict[str, tuple[str, str]] = {}
        for fname, (ext, member_name) in files.items():
            stem = PurePosixPath(fname).stem.lower()
            if ext in in_exts:
                ins[stem] = (fname, member_name)
            elif ext in out_exts:
                outs[stem] = (fname, member_name)

        matched = sorted(set(ins) & set(outs), key=_natural_sort_key)
        if matched:
            for stem in matched:
                label = f"{parent}/{stem}" if parent != "." else stem
                raw_pairs.append((label, stem, ins[stem][1], outs[stem][1]))
            continue

        in_list = [(fn, m) for fn, (ext, m) in files.items() if ext in in_exts]
        out_list = [(fn, m) for fn, (ext, m) in files.items() if ext in out_exts]
        if len(in_list) == 1 and len(out_list) == 1:
            label = parent if parent != "." else PurePosixPath(in_list[0][0]).stem
            raw_pairs.append((label, PurePosixPath(label).name, in_list[0][1], out_list[0][1]))

    raw_pairs.sort(key=lambda item: _natural_sort_key(item[0]))
    width = 3 if len(raw_pairs) >= 100 else 2
    specs: list[TestcaseSpec] = []
    for idx, (_, stem, in_mem, out_mem) in enumerate(raw_pairs, start=1):
        tid = stem if stem.isdigit() else f"{idx:0{width}d}"
        if tid.isdigit():
            tid = f"{int(tid):0{width}d}"
        specs.append(
            TestcaseSpec(
                test_id=tid,
                zip_path=zip_path,
                zip_in_member=in_mem,
                zip_out_member=out_mem,
            )
        )
    return specs


def count_testcases(problem_dir: Path) -> int:
    """Count discovered testcases in tests/ or tests.zip."""
    return len(discover_testcase_specs(problem_dir))


def _terminate_process_tree(proc: subprocess.Popen[bytes]) -> None:
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
                check=False,
            )
        except Exception:
            pass
    else:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass


def _make_posix_preexec(time_limit_ms: int, memory_limit_mb: int, is_python: bool):
    if os.name != "posix":
        return None
    import resource

    cpu_limit = max(1, math.ceil(time_limit_ms / 1000.0) + 1)
    effective_mem_mb = max(memory_limit_mb, 512) if is_python else max(memory_limit_mb, 64)
    mem_bytes = effective_mem_mb * 1024 * 1024

    def _apply_limits() -> None:
        os.setsid()
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_limit, cpu_limit))
        try:
            resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
        except (ValueError, resource.error):
            pass
        resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024 * 1024, 16 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))

    return _apply_limits


def _run_process(
    cmd: list[str],
    stdin_bytes: bytes,
    work_dir: Path,
    time_limit_ms: int,
    memory_limit_mb: int,
    is_python: bool,
) -> tuple[str, float, int, str, str]:
    """Execute compiled or interpreted command and return (status, time_ms, memory_kb, stdout, stderr)."""
    env = build_sanitized_env(work_dir)
    timeout_sec = max(0.2, (time_limit_ms / 1000.0) + 0.05)

    popen_kwargs: dict = {
        "cwd": str(work_dir),
        "env": env,
        "stdin": subprocess.PIPE,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
    }
    if os.name == "posix":
        popen_kwargs["preexec_fn"] = _make_posix_preexec(time_limit_ms, memory_limit_mb, is_python)
    elif os.name == "nt":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

    start = time.perf_counter()
    proc = subprocess.Popen(cmd, **popen_kwargs)
    timed_out = False
    stdout_bytes = b""
    stderr_bytes = b""
    try:
        stdout_bytes, stderr_bytes = proc.communicate(input=stdin_bytes, timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        timed_out = True
        _terminate_process_tree(proc)
        try:
            stdout_bytes, stderr_bytes = proc.communicate(timeout=2)
        except Exception:
            stdout_bytes, stderr_bytes = b"", b""
    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)

    if len(stdout_bytes) > MAX_OUTPUT_BYTES:
        stdout_bytes = stdout_bytes[:MAX_OUTPUT_BYTES]
    if len(stderr_bytes) > MAX_OUTPUT_BYTES:
        stderr_bytes = stderr_bytes[:MAX_OUTPUT_BYTES]

    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    stderr_text = stderr_bytes.decode("utf-8", errors="replace")

    if timed_out or elapsed_ms > time_limit_ms * 1.15 and proc.returncode in (-9, -signal.SIGXCPU if hasattr(signal, "SIGXCPU") else -9):
        return "TLE", float(time_limit_ms), 0, stdout_text, stderr_text

    rc = proc.returncode or 0
    if rc != 0:
        err_lower = stderr_text.lower()
        if "memoryerror" in err_lower or "bad_alloc" in err_lower:
            return "MLE", elapsed_ms, memory_limit_mb * 1024, stdout_text, stderr_text
        if os.name == "posix" and rc < 0:
            sig = -rc
            if hasattr(signal, "SIGXCPU") and sig == signal.SIGXCPU:
                return "TLE", float(time_limit_ms), 0, stdout_text, stderr_text
            if sig == signal.SIGKILL and elapsed_ms >= time_limit_ms * 0.9:
                return "TLE", float(time_limit_ms), 0, stdout_text, stderr_text
        return "RTE", elapsed_ms, 0, stdout_text, stderr_text

    return "OK", elapsed_ms, 0, stdout_text, stderr_text


def _compile_submission(
    language: str,
    source_code: str,
    work_dir: Path,
) -> tuple[bool, list[str], str]:
    """Prepare runnable command in work_dir. Returns (ok, run_cmd, compile_output)."""
    env = build_sanitized_env(work_dir)
    if language == "cpp":
        src_path = work_dir / "main.cpp"
        bin_name = "main.exe" if os.name == "nt" else "main"
        bin_path = work_dir / bin_name
        src_path.write_text(source_code, encoding="utf-8")
        cmd = ["g++", "-O2", "-std=gnu++17", "-pipe", str(src_path), "-o", str(bin_path)]
    elif language == "c":
        src_path = work_dir / "main.c"
        bin_name = "main.exe" if os.name == "nt" else "main"
        bin_path = work_dir / bin_name
        src_path.write_text(source_code, encoding="utf-8")
        cmd = ["gcc", "-O2", "-std=gnu11", "-pipe", str(src_path), "-o", str(bin_path)]
    elif language == "py":
        src_path = work_dir / "main.py"
        src_path.write_text(source_code, encoding="utf-8")
        cmd = [sys.executable, "-m", "py_compile", str(src_path)]
    else:
        return False, [], f"Unsupported language: {language!r}"

    try:
        res = subprocess.run(
            cmd,
            cwd=str(work_dir),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=15,
            check=False,
        )
    except FileNotFoundError as exc:
        return False, [], f"Compiler/interpreter not found: {exc}"
    except subprocess.TimeoutExpired:
        return False, [], "Compilation timed out after 15s"

    compile_out = res.stdout.decode("utf-8", errors="replace")[:4000]
    if res.returncode != 0:
        return False, [], compile_out or f"Compile failed with exit code {res.returncode}"

    if language == "py":
        return True, [sys.executable, "-I", str(src_path)], compile_out
    return True, [str(bin_path)], compile_out


def _compute_test_weights(problem: ProblemConfig, test_ids: list[str]) -> list[float]:
    if not test_ids:
        return []
    if problem.test_weights:
        return [float(problem.test_weights.get(tid, 0.0)) for tid in test_ids]
    n = len(test_ids)
    per = problem.max_score / n
    weights = [round(per, 4) for _ in test_ids]
    diff = round(problem.max_score - sum(weights), 4)
    if weights:
        weights[-1] = round(weights[-1] + diff, 4)
    return weights


def grade_submission(
    submission: SubmissionInput,
    problems: dict[str, ProblemConfig],
    problems_dir: Path,
) -> SubmissionResult:
    """Compile and execute a single submission against all problem testcases."""
    graded_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    lang = normalize_language(submission.language)
    problem = problems.get(submission.problem_id)

    def _error_result(verdict: str, message: str, max_score: float = 0.0) -> SubmissionResult:
        return SubmissionResult(
            submission_id=submission.submission_id,
            user_id=submission.user_id,
            full_name=submission.full_name,
            group=submission.group,
            problem_id=submission.problem_id,
            language=lang or submission.language,
            verdict=verdict,
            score=0.0,
            max_score=max_score,
            passed_tests=0,
            total_tests=0,
            max_time_ms=0.0,
            max_memory_kb=0,
            submitted_at=submission.submitted_at,
            graded_at=graded_at,
            batch_name=submission.batch_name,
            compile_output=message,
            content_hash=submission.content_hash,
            testcases=[],
        )

    if submission.validation_error:
        return _error_result("SE", submission.validation_error)
    if problem is None:
        return _error_result("SE", f"Unknown problem_id: {submission.problem_id!r}")
    if lang not in ("cpp", "c", "py"):
        return _error_result("SE", f"Unsupported language: {submission.language!r}", problem.max_score)
    if not submission.source_code or not submission.source_code.strip():
        return _error_result("SE", "Empty source_code", problem.max_score)
    if len(submission.source_code.encode("utf-8")) > MAX_SOURCE_BYTES:
        return _error_result("SE", f"Source exceeds {MAX_SOURCE_BYTES} bytes", problem.max_score)

    testcases = discover_testcase_specs(problems_dir / problem.problem_id)
    if not testcases:
        return _error_result("SE", f"No testcases found for {problem.problem_id}", problem.max_score)

    with tempfile.TemporaryDirectory(prefix="oj_work_") as tmp:
        work_dir = Path(tmp)
        ok_compile, run_cmd, compile_out = _compile_submission(lang, submission.source_code, work_dir)
        if not ok_compile:
            return SubmissionResult(
                submission_id=submission.submission_id,
                user_id=submission.user_id,
                full_name=submission.full_name,
                group=submission.group,
                problem_id=problem.problem_id,
                language=lang,
                verdict="CE",
                score=0.0,
                max_score=problem.max_score,
                passed_tests=0,
                total_tests=len(testcases),
                max_time_ms=0.0,
                max_memory_kb=0,
                submitted_at=submission.submitted_at,
                graded_at=graded_at,
                batch_name=submission.batch_name,
                compile_output=compile_out,
                content_hash=submission.content_hash,
                testcases=[],
            )

        weights = _compute_test_weights(problem, [t.test_id for t in testcases])
        tc_results: list[TestcaseResult] = []
        passed = 0
        max_time = 0.0
        max_mem = 0

        zip_source = testcases[0].zip_path if testcases and testcases[0].zip_path else None
        zip_ctx = zipfile.ZipFile(zip_source, "r") if zip_source else nullcontext(None)
        with zip_ctx as zf:
            for spec, weight in zip(testcases, weights):
                test_id = spec.test_id
                if zf is not None:
                    stdin_bytes = zf.read(spec.zip_in_member)
                    expected_text = zf.read(spec.zip_out_member).decode("utf-8", errors="replace")
                else:
                    assert spec.in_path is not None and spec.out_path is not None
                    stdin_bytes = spec.in_path.read_bytes()
                    expected_text = spec.out_path.read_text(encoding="utf-8", errors="replace")

                run_status, elapsed_ms, mem_kb, stdout_text, stderr_text = _run_process(
                    run_cmd,
                    stdin_bytes,
                    work_dir,
                    problem.time_limit_ms,
                    problem.memory_limit_mb,
                    is_python=(lang == "py"),
                )
                max_time = max(max_time, elapsed_ms)
                max_mem = max(max_mem, mem_kb)

                if run_status != "OK":
                    msg = run_status
                    if run_status == "RTE" and stderr_text.strip():
                        first_err = stderr_text.strip().splitlines()[-1][:140]
                        msg = f"RTE: {first_err}"
                    tc_results.append(
                        TestcaseResult(
                            test_id=test_id,
                            verdict=run_status,
                            time_ms=elapsed_ms,
                            memory_kb=mem_kb,
                            score=0.0,
                            max_score=weight,
                            message=msg,
                        )
                    )
                    continue

                is_ac, check_msg = check_output(
                    expected_text,
                    stdout_text,
                    checker_type=problem.checker,
                    epsilon=problem.float_epsilon,
                )
                if is_ac:
                    passed += 1
                    tc_results.append(
                        TestcaseResult(
                            test_id=test_id,
                            verdict="AC",
                            time_ms=elapsed_ms,
                            memory_kb=mem_kb,
                            score=weight,
                            max_score=weight,
                            message="OK",
                        )
                    )
                else:
                    tc_results.append(
                        TestcaseResult(
                            test_id=test_id,
                            verdict="WA",
                            time_ms=elapsed_ms,
                            memory_kb=mem_kb,
                            score=0.0,
                            max_score=weight,
                            message=check_msg,
                        )
                    )

        total_tests = len(testcases)
        if passed == total_tests:
            overall_verdict = "AC"
            total_score = round(problem.max_score, 2)
        else:
            verdict_set = {tc.verdict for tc in tc_results}
            overall_verdict = next((v for v in VERDICT_PRIORITY if v in verdict_set), "WA")
            if problem.scoring_mode == "icpc":
                total_score = 0.0
            else:
                total_score = round(sum(tc.score for tc in tc_results), 2)

        return SubmissionResult(
            submission_id=submission.submission_id,
            user_id=submission.user_id,
            full_name=submission.full_name,
            group=submission.group,
            problem_id=problem.problem_id,
            language=lang,
            verdict=overall_verdict,
            score=total_score,
            max_score=problem.max_score,
            passed_tests=passed,
            total_tests=total_tests,
            max_time_ms=round(max_time, 2),
            max_memory_kb=max_mem,
            submitted_at=submission.submitted_at,
            graded_at=graded_at,
            batch_name=submission.batch_name,
            compile_output=compile_out,
            content_hash=submission.content_hash,
            testcases=tc_results,
        )
