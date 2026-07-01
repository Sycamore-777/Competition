from __future__ import annotations

from collections import Counter
from typing import Any


MISSING_STATUSES = {"skipped", "insufficient_data", "not_supported"}


def evaluate_harness_reports(reports: list[dict[str, Any]]) -> dict[str, Any]:
    total_cases = len(reports)
    status_counts: Counter[str] = Counter()
    case_results: list[dict[str, Any]] = []
    total_checks = 0
    executed_checks = 0
    conflict_cases = 0
    missing_data_cases = 0

    for index, report in enumerate(reports, start=1):
        summary = report.get("summary") or {}
        runs = report.get("runs") or []
        overall = str(summary.get("overall_status") or _overall_from_runs(runs))
        status_counts[overall] += 1

        case_total = int(summary.get("total_checks") or len(runs))
        case_executed = int(
            summary.get("executed_checks")
            if summary.get("executed_checks") is not None
            else len([run for run in runs if run.get("status") not in MISSING_STATUSES])
        )
        missing_checks = [
            str(run.get("check_id"))
            for run in runs
            if str(run.get("status") or "") in MISSING_STATUSES
        ]
        has_conflict = overall == "conflict" or any(run.get("status") == "conflict" for run in runs)

        total_checks += case_total
        executed_checks += case_executed
        if has_conflict:
            conflict_cases += 1
        if missing_checks:
            missing_data_cases += 1
        case_results.append(
            {
                "case_index": index,
                "overall_status": overall,
                "executed_checks": case_executed,
                "total_checks": case_total,
                "missing_checks": missing_checks,
                "conflict": has_conflict,
            }
        )

    return {
        "total_cases": total_cases,
        "status_counts": dict(status_counts),
        "check_execution_rate": _safe_rate(executed_checks, total_checks),
        "conflict_rate": _safe_rate(conflict_cases, total_cases),
        "missing_data_rate": _safe_rate(missing_data_cases, total_cases),
        "case_results": case_results,
    }


def format_harness_evaluation_markdown(evaluation: dict[str, Any]) -> str:
    return "\n".join(
        [
            "## Harness 批量评测",
            "",
            f"- 总样例数: {evaluation.get('total_cases', 0)}",
            f"- 校验执行率: {_percent(evaluation.get('check_execution_rate'))}",
            f"- 冲突率: {_percent(evaluation.get('conflict_rate'))}",
            f"- 缺失数据率: {_percent(evaluation.get('missing_data_rate'))}",
            f"- 状态分布: {evaluation.get('status_counts', {})}",
        ]
    )


def _overall_from_runs(runs: list[dict[str, Any]]) -> str:
    statuses = {str(run.get("status") or "") for run in runs}
    if "conflict" in statuses:
        return "conflict"
    if statuses & {"failed", "unavailable", "timeout"}:
        return "degraded"
    if statuses & {"warning", "skipped", "insufficient_data"}:
        return "partial"
    return "passed"


def _safe_rate(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    return numerator / denominator


def _percent(value: Any) -> str:
    try:
        return f"{float(value) * 100:.1f}%"
    except (TypeError, ValueError):
        return "0.0%"
