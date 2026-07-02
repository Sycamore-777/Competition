from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


DEFAULT_EVALUATION_CASES = Path(__file__).resolve().parent / "evaluation_cases" / "collision_warning_cases.json"

DEFAULT_SCORE_WEIGHTS = {
    "复杂文档解析与结构化输出": 20,
    "信息抽取、清洗与可追溯": 15,
    "难点场景攻克与技术创新": 15,
    "Agent 任务规划与自动执行": 15,
    "MinerU 工具调用与异常恢复": 15,
    "系统稳定性与工程可复现": 10,
    "开源共享与产业生态价值": 10,
}


@dataclass(frozen=True)
class EvaluationCase:
    case_id: str
    title: str
    input_mode: str
    required_fields: list[str]
    expected_recommendation: str
    require_mineru: bool
    expected_harness_checks: list[str]
    expected_rules: list[str]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EvaluationCase":
        return cls(
            case_id=str(data["case_id"]),
            title=str(data["title"]),
            input_mode=str(data.get("input_mode") or "pdf"),
            required_fields=list(data.get("required_fields") or []),
            expected_recommendation=str(data.get("expected_recommendation") or ""),
            require_mineru=bool(data.get("require_mineru")),
            expected_harness_checks=list(data.get("expected_harness_checks") or []),
            expected_rules=list(data.get("expected_rules") or []),
        )


@dataclass(frozen=True)
class DimensionScore:
    name: str
    score: float
    max_score: int
    reason: str


@dataclass(frozen=True)
class EvaluationResult:
    case_id: str
    title: str
    total_score: float
    dimensions: list[DimensionScore]

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "title": self.title,
            "total_score": round(self.total_score, 2),
            "dimensions": [
                {
                    "name": item.name,
                    "score": round(item.score, 2),
                    "max_score": item.max_score,
                    "reason": item.reason,
                }
                for item in self.dimensions
            ],
        }


class EvaluationHarness:
    def __init__(
        self,
        *,
        cases: list[EvaluationCase],
        score_weights: dict[str, int] | None = None,
    ) -> None:
        self.cases = cases
        self.score_weights = score_weights or dict(DEFAULT_SCORE_WEIGHTS)

    def evaluate_report(self, case: EvaluationCase, report: dict[str, Any]) -> EvaluationResult:
        fields = _fields(report)
        recommendation = report.get("action_recommendation") or {}
        dimensions = [
            self._document_structure(case, report, fields),
            self._traceability(case, fields, recommendation),
            self._innovation(recommendation),
            self._agent_execution(case, report, recommendation),
            self._mineru_usage(case, recommendation),
            self._stability(case, recommendation),
            self._ecosystem(report, recommendation),
        ]
        return EvaluationResult(
            case_id=case.case_id,
            title=case.title,
            total_score=sum(item.score for item in dimensions),
            dimensions=dimensions,
        )

    def evaluate_reports(self, reports: list[tuple[EvaluationCase, dict[str, Any]]]) -> dict[str, Any]:
        results = [self.evaluate_report(case, report) for case, report in reports]
        dimension_totals: dict[str, float] = {name: 0.0 for name in self.score_weights}
        for result in results:
            for dimension in result.dimensions:
                dimension_totals[dimension.name] += dimension.score
        total_cases = len(results)
        return {
            "total_cases": total_cases,
            "average_score": round(_safe_div(sum(result.total_score for result in results), total_cases), 2),
            "dimension_averages": {
                name: round(_safe_div(score, total_cases), 2)
                for name, score in dimension_totals.items()
            },
            "case_results": [result.to_dict() for result in results],
        }

    def format_markdown(self, scorecard: dict[str, Any]) -> str:
        lines = [
            "## Evaluation Harness 评测报告",
            "",
            f"- 样例数: {scorecard.get('total_cases', 0)}",
            f"- 平均分: {scorecard.get('average_score', 0)} / 100",
            "",
            "### 评测维度",
        ]
        for name, score in (scorecard.get("dimension_averages") or {}).items():
            lines.append(f"- {name}: {score}")
        lines.extend(["", "### 样例结果"])
        for result in scorecard.get("case_results") or []:
            lines.append(f"- {result.get('title')}: {result.get('total_score')} / 100")
        return "\n".join(lines)

    def _document_structure(self, case: EvaluationCase, report: dict[str, Any], fields: list[dict[str, Any]]) -> DimensionScore:
        found = _field_names(fields)
        field_rate = _safe_div(len([name for name in case.required_fields if name in found]), len(case.required_fields))
        has_structured_report = bool(report.get("report_markdown")) and bool(fields)
        score = self.score_weights["复杂文档解析与结构化输出"] * ((field_rate * 0.8) + (0.2 if has_structured_report else 0))
        return DimensionScore("复杂文档解析与结构化输出", score, 20, f"必需字段覆盖率 {field_rate:.0%}")

    def _traceability(self, case: EvaluationCase, fields: list[dict[str, Any]], recommendation: dict[str, Any]) -> DimensionScore:
        evidence_rate = _safe_div(len([field for field in fields if isinstance(field.get("evidence"), dict)]), len(fields))
        rule_ids = {str(rule.get("rule_id")) for rule in recommendation.get("matched_rules") or []}
        rule_rate = _safe_div(len([rule for rule in case.expected_rules if rule in rule_ids]), len(case.expected_rules))
        score = self.score_weights["信息抽取、清洗与可追溯"] * ((evidence_rate * 0.65) + (rule_rate * 0.35))
        return DimensionScore("信息抽取、清洗与可追溯", score, 15, f"证据覆盖率 {evidence_rate:.0%}，规则覆盖率 {rule_rate:.0%}")

    def _innovation(self, recommendation: dict[str, Any]) -> DimensionScore:
        skill_pack = recommendation.get("skill_pack") or {}
        harness = recommendation.get("validation_harness") or {}
        mineru_quality = recommendation.get("mineru_quality") or {}
        parts = [bool(skill_pack), bool(harness.get("runs")), bool(mineru_quality)]
        score = self.score_weights["难点场景攻克与技术创新"] * _safe_div(len([item for item in parts if item]), len(parts))
        return DimensionScore("难点场景攻克与技术创新", score, 15, "Skill Pack、Harness、MinerU 质量画像组合")

    def _agent_execution(self, case: EvaluationCase, report: dict[str, Any], recommendation: dict[str, Any]) -> DimensionScore:
        trace = report.get("agent_trace_summary") or {}
        tool_call_count = int(trace.get("tool_call_count") or 0)
        expected = recommendation.get("recommendation_type") == case.expected_recommendation
        score = self.score_weights["Agent 任务规划与自动执行"] * ((0.55 if expected else 0) + (0.45 if tool_call_count >= 3 else 0))
        return DimensionScore("Agent 任务规划与自动执行", score, 15, f"建议匹配={expected}，工具调用数={tool_call_count}")

    def _mineru_usage(self, case: EvaluationCase, recommendation: dict[str, Any]) -> DimensionScore:
        quality = recommendation.get("mineru_quality") or {}
        if not case.require_mineru:
            text_input_ok = not quality or quality.get("fallback_level") == "text_input"
            score = self.score_weights["MinerU 工具调用与异常恢复"] if text_input_ok else 10
            return DimensionScore("MinerU 工具调用与异常恢复", score, 15, "文本样例不强制 MinerU PDF 等级")
        grade = str(quality.get("quality_grade") or "")
        fallback = str(quality.get("fallback_level") or "")
        score = 0.0
        if grade in {"A", "B"}:
            score += 8
        if fallback in {"mineru_api", "magic_pdf", "magic_pdf_ocr", "pdfminer_fallback", "local_parser_fallback"}:
            score += 5
        if quality.get("field_coverage") is not None:
            score += 2
        return DimensionScore("MinerU 工具调用与异常恢复", score, 15, f"MinerU 等级={grade or '缺失'}，路径={fallback or '缺失'}")

    def _stability(self, case: EvaluationCase, recommendation: dict[str, Any]) -> DimensionScore:
        harness = recommendation.get("validation_harness") or {}
        runs = harness.get("runs") or []
        run_ids = {str(run.get("check_id")) for run in runs}
        check_rate = _safe_div(len([check for check in case.expected_harness_checks if check in run_ids]), len(case.expected_harness_checks))
        healthy = len([run for run in runs if run.get("status") not in {"failed", "timeout", "unavailable"}])
        health_rate = _safe_div(healthy, len(runs))
        score = self.score_weights["系统稳定性与工程可复现"] * ((check_rate * 0.6) + (health_rate * 0.4))
        return DimensionScore("系统稳定性与工程可复现", score, 10, f"Harness check 覆盖率 {check_rate:.0%}")

    def _ecosystem(self, report: dict[str, Any], recommendation: dict[str, Any]) -> DimensionScore:
        skill_pack = recommendation.get("skill_pack") or {}
        markdown = str(report.get("report_markdown") or "")
        has_reusable_pack = bool(skill_pack.get("tool_contracts")) and bool(skill_pack.get("examples"))
        has_shareable_output = "Skill" in markdown and "Harness" in markdown
        score = self.score_weights["开源共享与产业生态价值"] * ((0.55 if has_reusable_pack else 0) + (0.45 if has_shareable_output else 0))
        return DimensionScore("开源共享与产业生态价值", score, 10, "Skill Pack 可复用，Harness 报告可共享")


def load_default_evaluation_harness(path: str | Path | None = None) -> EvaluationHarness:
    case_path = Path(path or DEFAULT_EVALUATION_CASES)
    data = json.loads(case_path.read_text(encoding="utf-8"))
    cases = [EvaluationCase.from_dict(item) for item in data.get("cases") or []]
    return EvaluationHarness(cases=cases, score_weights=dict(DEFAULT_SCORE_WEIGHTS))


def _fields(report: dict[str, Any]) -> list[dict[str, Any]]:
    return list(report.get("extracted_fields") or [])


def _field_names(fields: list[dict[str, Any]]) -> set[str]:
    return {str(field.get("name")) for field in fields}


def _safe_div(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 1.0
    return numerator / denominator
