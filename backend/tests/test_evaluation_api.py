from fastapi.testclient import TestClient


def test_internal_evaluation_endpoint_exposes_skill_pack_and_cases():
    from app.main import app

    client = TestClient(app)
    response = client.get("/internal/evaluation/harness", headers={"X-API-Key": "dev-api-key"})

    assert response.status_code == 200
    data = response.json()
    assert data["skill_pack"]["pack_id"] == "collision-warning-cdm"
    assert data["score_weights"]["复杂文档解析与结构化输出"] == 20
    assert len(data["cases"]) >= 2


def test_internal_evaluation_endpoint_scores_report_payload():
    from app.main import app

    client = TestClient(app)
    payload = {
        "case_id": "text-missing-fields-cdm",
        "report": {
            "extracted_fields": [
                {"name": "目标标识", "value": "SAT-A", "unit": "", "evidence": {"source": "text", "page": 1}},
                {"name": "碰撞对象", "value": "DEBRIS-B", "unit": "", "evidence": {"source": "text", "page": 1}},
                {"name": "最近接近时间", "value": "2026-04-23T11:45:00Z", "unit": "", "evidence": {"source": "text", "page": 1}},
            ],
            "action_recommendation": {
                "recommendation_type": "data_insufficient",
                "matched_rules": [],
                "validation_harness": {
                    "summary": {"overall_status": "partial", "executed_checks": 1, "total_checks": 1},
                    "runs": [{"check_id": "cdm_schema", "status": "warning"}],
                },
                "skill_pack": {
                    "pack_id": "collision-warning-cdm",
                    "tool_contracts": ["mineru.parse_pdf", "validation.run_checks"],
                    "examples": ["text-missing-fields-cdm"],
                },
            },
            "agent_trace_summary": {"tool_call_count": 3},
            "report_markdown": "## Skill / Harness 校验摘要",
        },
    }

    response = client.post("/internal/evaluation/score", json=payload, headers={"X-API-Key": "dev-api-key"})

    assert response.status_code == 200
    data = response.json()
    assert data["total_cases"] == 1
    assert data["case_results"][0]["case_id"] == "text-missing-fields-cdm"
