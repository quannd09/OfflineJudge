"""Aggregate graded submissions into per-user leaderboard and problem statistics."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .engine import count_testcases
from .models import ProblemConfig


def aggregate_results(
    submissions: list[dict[str, Any]],
    problems: dict[str, ProblemConfig],
    problems_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Build user-level leaderboard, per-problem stats, and contest overview."""
    ordered_problem_ids = sorted(problems.keys())
    max_possible_score = round(sum(problems[pid].max_score for pid in ordered_problem_ids), 2)

    users_map: dict[str, dict[str, Any]] = {}
    for sub in submissions:
        uid = sub["user_id"]
        entry = users_map.setdefault(
            uid,
            {
                "user_id": uid,
                "full_name": sub.get("full_name") or uid,
                "group": sub.get("group") or "",
                "total_submissions": 0,
                "ac_submissions": 0,
                "last_submitted_at": "",
                "problems": {},
            },
        )
        if sub.get("full_name"):
            entry["full_name"] = sub["full_name"]
        if sub.get("group"):
            entry["group"] = sub["group"]

        entry["total_submissions"] += 1
        if sub.get("verdict") == "AC":
            entry["ac_submissions"] += 1
        submitted_at = str(sub.get("submitted_at") or "")
        if submitted_at > entry["last_submitted_at"]:
            entry["last_submitted_at"] = submitted_at

        pid = sub["problem_id"]
        score = float(sub.get("score", 0.0))
        is_ac = sub.get("verdict") == "AC"
        max_time = float(sub.get("max_time_ms", 0.0))
        prob_max = (
            problems[pid].max_score if pid in problems else float(sub.get("max_score", 0.0))
        )

        prob_slot = entry["problems"].get(pid)
        candidate_rank = (score, 1 if is_ac else 0, -max_time, submitted_at)
        if prob_slot is None:
            entry["problems"][pid] = {
                "problem_id": pid,
                "attempts": 1,
                "best_score": round(score, 2),
                "max_score": round(prob_max, 2),
                "best_verdict": sub.get("verdict", ""),
                "best_time_ms": round(max_time, 2),
                "best_submission_id": sub["submission_id"],
                "solved": is_ac,
                "_rank": candidate_rank,
            }
        else:
            prob_slot["attempts"] += 1
            if candidate_rank > prob_slot["_rank"]:
                prob_slot.update(
                    {
                        "best_score": round(score, 2),
                        "max_score": round(prob_max, 2),
                        "best_verdict": sub.get("verdict", ""),
                        "best_time_ms": round(max_time, 2),
                        "best_submission_id": sub["submission_id"],
                        "solved": is_ac,
                        "_rank": candidate_rank,
                    }
                )

    users_list: list[dict[str, Any]] = []
    for uid, entry in users_map.items():
        clean_probs: dict[str, dict[str, Any]] = {}
        total_score = 0.0
        solved_count = 0
        total_best_time = 0.0

        for pid, pinfo in entry["problems"].items():
            pinfo.pop("_rank", None)
            clean_probs[pid] = pinfo
            total_score += float(pinfo["best_score"])
            if pinfo["solved"]:
                solved_count += 1
            total_best_time += float(pinfo["best_time_ms"])

        total_subs = entry["total_submissions"]
        ac_subs = entry["ac_submissions"]
        ac_rate = round((ac_subs / total_subs) * 100.0, 1) if total_subs > 0 else 0.0

        users_list.append(
            {
                "rank": 0,
                "user_id": uid,
                "full_name": entry["full_name"],
                "group": entry["group"],
                "total_score": round(total_score, 2),
                "max_possible_score": max_possible_score,
                "solved_count": solved_count,
                "attempted_count": len(clean_probs),
                "total_submissions": total_subs,
                "ac_submissions": ac_subs,
                "ac_rate": ac_rate,
                "total_best_time_ms": round(total_best_time, 2),
                "last_submitted_at": entry["last_submitted_at"],
                "problems": clean_probs,
            }
        )

    users_list.sort(
        key=lambda u: (
            -u["total_score"],
            -u["solved_count"],
            u["total_best_time_ms"],
            u["total_submissions"],
            u["user_id"],
        )
    )

    prev_tie_key = None
    prev_rank = 0
    for idx, user in enumerate(users_list, start=1):
        tie_key = (user["total_score"], user["solved_count"], user["total_best_time_ms"])
        if tie_key == prev_tie_key:
            user["rank"] = prev_rank
        else:
            user["rank"] = idx
            prev_rank = idx
            prev_tie_key = tie_key

    # Problem stats
    problem_stats: list[dict[str, Any]] = []
    for pid in ordered_problem_ids:
        prob = problems[pid]
        prob_subs = [s for s in submissions if s["problem_id"] == pid]
        attempting_users = [u for u in users_list if pid in u["problems"]]
        solved_users = sum(1 for u in attempting_users if u["problems"][pid]["solved"])
        unique_users = len(attempting_users)
        avg_best = (
            round(sum(u["problems"][pid]["best_score"] for u in attempting_users) / unique_users, 2)
            if unique_users > 0
            else 0.0
        )
        user_ac_rate = round((solved_users / unique_users) * 100.0, 1) if unique_users > 0 else 0.0
        pdir = (problems_dir / pid) if problems_dir is not None else None
        prob_entry: dict[str, Any] = {
            "problem_id": pid,
            "title": prob.title,
            "max_score": prob.max_score,
            "scoring_mode": prob.scoring_mode,
            "checker": prob.checker,
            "time_limit_ms": prob.time_limit_ms,
            "memory_limit_mb": prob.memory_limit_mb,
            "total_submissions": len(prob_subs),
            "unique_users": unique_users,
            "solved_users": solved_users,
            "user_ac_rate": user_ac_rate,
            "avg_best_score": avg_best,
        }
        if pdir is not None:
            prob_entry["test_count"] = count_testcases(pdir)
            prob_entry["has_statement"] = (pdir / "statement.md").exists()
        problem_stats.append(prob_entry)

    total_subs_all = len(submissions)
    ac_subs_all = sum(1 for s in submissions if s.get("verdict") == "AC")
    overall_ac_rate = round((ac_subs_all / total_subs_all) * 100.0, 1) if total_subs_all > 0 else 0.0

    return {
        "overview": {
            "total_users": len(users_list),
            "total_submissions": total_subs_all,
            "ac_submissions": ac_subs_all,
            "overall_ac_rate": overall_ac_rate,
            "total_problems": len(ordered_problem_ids),
            "max_possible_score": max_possible_score,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        },
        "problems": problem_stats,
        "users": users_list,
    }
