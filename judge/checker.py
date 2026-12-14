"""Output checkers: token, exact, and float comparisons."""

from __future__ import annotations

import math


def _preview(text: str, limit: int = 80) -> str:
    clean = text.replace("\r", "\\r").replace("\n", "\\n")
    if len(clean) <= limit:
        return clean
    return clean[: limit - 3] + "..."


def check_output(
    expected: str,
    actual: str,
    checker_type: str = "token",
    epsilon: float = 1e-6,
) -> tuple[bool, str]:
    """Compare actual program output against expected output."""
    mode = (checker_type or "token").strip().lower()
    if mode == "exact":
        return _check_exact(expected, actual)
    if mode == "float":
        return _check_float(expected, actual, epsilon)
    return _check_token(expected, actual)


def _check_token(expected: str, actual: str) -> tuple[bool, str]:
    exp_tokens = expected.split()
    act_tokens = actual.split()
    if len(exp_tokens) != len(act_tokens):
        return (
            False,
            f"Token count mismatch: expected {len(exp_tokens)}, got {len(act_tokens)}",
        )
    for idx, (exp_tok, act_tok) in enumerate(zip(exp_tokens, act_tokens), start=1):
        if exp_tok != act_tok:
            return (
                False,
                f"Token #{idx} mismatch: expected '{_preview(exp_tok, 40)}', got '{_preview(act_tok, 40)}'",
            )
    return True, "OK"


def _normalize_exact_lines(text: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def _check_exact(expected: str, actual: str) -> tuple[bool, str]:
    exp_lines = _normalize_exact_lines(expected)
    act_lines = _normalize_exact_lines(actual)
    if len(exp_lines) != len(act_lines):
        return (
            False,
            f"Line count mismatch: expected {len(exp_lines)}, got {len(act_lines)}",
        )
    for idx, (exp_line, act_line) in enumerate(zip(exp_lines, act_lines), start=1):
        if exp_line != act_line:
            return (
                False,
                f"Line #{idx} mismatch: expected '{_preview(exp_line, 50)}', got '{_preview(act_line, 50)}'",
            )
    return True, "OK"


def _check_float(expected: str, actual: str, epsilon: float) -> tuple[bool, str]:
    exp_tokens = expected.split()
    act_tokens = actual.split()
    if len(exp_tokens) != len(act_tokens):
        return (
            False,
            f"Token count mismatch: expected {len(exp_tokens)}, got {len(act_tokens)}",
        )
    for idx, (exp_tok, act_tok) in enumerate(zip(exp_tokens, act_tokens), start=1):
        try:
            exp_val = float(exp_tok)
        except ValueError:
            if exp_tok != act_tok:
                return (
                    False,
                    f"Token #{idx} mismatch: expected '{_preview(exp_tok, 40)}', got '{_preview(act_tok, 40)}'",
                )
            continue

        try:
            act_val = float(act_tok)
        except ValueError:
            return (
                False,
                f"Token #{idx} expected float '{exp_tok}', got '{_preview(act_tok, 40)}'",
            )

        if math.isnan(act_val) or math.isinf(act_val):
            if math.isnan(exp_val) and math.isnan(act_val):
                continue
            if math.isinf(exp_val) and act_val == exp_val:
                continue
            return False, f"Token #{idx} non-finite value '{act_tok}'"

        tol = max(epsilon, epsilon * abs(exp_val))
        if abs(act_val - exp_val) > tol:
            return (
                False,
                f"Token #{idx} float diff: expected {exp_val}, got {act_val} (tol={tol:g})",
            )
    return True, "OK"
