"""Data models for OfflineJudge."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ProblemConfig:
    problem_id: str
    title: str
    time_limit_ms: int = 1000
    memory_limit_mb: int = 256
    max_score: float = 100.0
    scoring_mode: str = "ioi"
    checker: str = "token"
    float_epsilon: float = 1e-6
    test_weights: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProblemConfig":
        return cls(
            problem_id=str(data["problem_id"]),
            title=str(data.get("title", data["problem_id"])),
            time_limit_ms=int(data.get("time_limit_ms", 1000)),
            memory_limit_mb=int(data.get("memory_limit_mb", 256)),
            max_score=float(data.get("max_score", 100.0)),
            scoring_mode=str(data.get("scoring_mode", "ioi")).lower(),
            checker=str(data.get("checker", "token")).lower(),
            float_epsilon=float(data.get("float_epsilon", 1e-6)),
            test_weights={str(k): float(v) for k, v in (data.get("test_weights") or {}).items()},
        )


@dataclass
class SubmissionInput:
    submission_id: str
    user_id: str
    full_name: str
    group: str
    problem_id: str
    language: str
    source_code: str
    source_path: str = ""
    submitted_at: str = ""
    batch_name: str = ""
    content_hash: str = ""
    validation_error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SubmissionInput":
        return cls(**data)


@dataclass
class TestcaseResult:
    test_id: str
    verdict: str
    time_ms: float
    memory_kb: int
    score: float
    max_score: float
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TestcaseResult":
        return cls(
            test_id=str(data["test_id"]),
            verdict=str(data["verdict"]),
            time_ms=float(data.get("time_ms", 0.0)),
            memory_kb=int(data.get("memory_kb", 0)),
            score=float(data.get("score", 0.0)),
            max_score=float(data.get("max_score", 0.0)),
            message=str(data.get("message", "")),
        )


@dataclass
class SubmissionResult:
    submission_id: str
    user_id: str
    full_name: str
    group: str
    problem_id: str
    language: str
    verdict: str
    score: float
    max_score: float
    passed_tests: int
    total_tests: int
    max_time_ms: float
    max_memory_kb: int
    submitted_at: str
    graded_at: str
    batch_name: str
    compile_output: str = ""
    content_hash: str = ""
    testcases: list[TestcaseResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["testcases"] = [tc.to_dict() for tc in self.testcases]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SubmissionResult":
        tcs = [TestcaseResult.from_dict(tc) for tc in data.get("testcases", [])]
        return cls(
            submission_id=str(data["submission_id"]),
            user_id=str(data["user_id"]),
            full_name=str(data.get("full_name", "")),
            group=str(data.get("group", "")),
            problem_id=str(data["problem_id"]),
            language=str(data["language"]),
            verdict=str(data["verdict"]),
            score=float(data.get("score", 0.0)),
            max_score=float(data.get("max_score", 0.0)),
            passed_tests=int(data.get("passed_tests", 0)),
            total_tests=int(data.get("total_tests", 0)),
            max_time_ms=float(data.get("max_time_ms", 0.0)),
            max_memory_kb=int(data.get("max_memory_kb", 0)),
            submitted_at=str(data.get("submitted_at", "")),
            graded_at=str(data.get("graded_at", "")),
            batch_name=str(data.get("batch_name", "")),
            compile_output=str(data.get("compile_output", "")),
            content_hash=str(data.get("content_hash", "")),
            testcases=tcs,
        )
