import unittest
from pathlib import Path
from unittest.mock import patch


class UploadedPdfFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_uploaded_pdf_stored_path_is_sent_to_cdm_parser(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            def __init__(self):
                self.paths: list[str] = []

            async def parse_cdm_pdf(self, file_path: str):
                self.paths.append(file_path)
                if file_path.endswith(".pdf"):
                    return {"cdm_clean": {"message_id": "CDM-20260501-001"}}
                return None

        client = FakeClient()
        tools = AgentTools(db=None, client=client)

        parsed = await tools._try_cdm_app_parse(
            [
                {"stored_path": r"D:\data\raw\task-1\notes.docx", "file_type": ".docx"},
                {"stored_path": r"D:\data\raw\task-1\warning.pdf", "file_type": ".pdf"},
            ]
        )

        self.assertEqual(parsed["cdm_clean"]["message_id"], "CDM-20260501-001")
        self.assertEqual(
            client.paths,
            [r"D:\data\raw\task-1\notes.docx", r"D:\data\raw\task-1\warning.pdf"],
        )

    async def test_text_input_extracts_cdm_fields_without_mock_fallback(self):
        from app.agent.tools import AgentTools

        text = """空间碎片“FENGYUN-1C-DEB”与测试卫星“TEST-SAT-A”发生近距离交 
会预警
2026 年 4 月 22 日，空间交会风险监测系统发布一则碰撞预警消息，消息编号为 CDM-20260423-001，
对应的交会事件编号为 CONJ-20260423-001。预警显示，NOR AD 编号为 30671 的空间碎片
FENGYUN-1C-DEB 将与 NOR AD 编号为 43210 的卫星 TEST-SAT-A 在 2026 年 4 月 23 日
11 时 45
分 00 秒 UTC 达到最近接近时刻。两目标预计最近距离约为 842.5 米，相对速
度约为
14321.9 米/秒，计算得到的碰撞概率为 0.00018。本次风险评估采用 RTN 相对坐标参考系，
且预警数据中包含协方差信息。"""

        class FakeClient:
            async def parse_cdm_pdf(self, file_path: str):
                return None

            async def post(self, path, task_id, payload):
                raise RuntimeError("internal parser unavailable")

        tools = AgentTools(db=None, client=FakeClient())
        with patch.object(Path, "exists", return_value=True), patch.object(Path, "read_text", return_value=text):
            parsed = await tools.parse_document(
                "task-text",
                {
                    "task_context": {
                        "input_files": [
                            {
                                "original_name": "chat-input.txt",
                                "stored_path": r"D:\data\raw\task-text\chat-input.txt",
                                "file_type": ".txt",
                                "size": len(text),
                            }
                        ]
                    }
                },
            )
            extracted = await tools.extract_event_fields("task-text", {"parsed_document": parsed})

        field_map = {field["name"]: field["value"] for field in extracted["fields"]}
        self.assertEqual(parsed["summary"]["source"], "text-input")
        self.assertEqual(field_map["事件编号"], "CDM-20260423-001")
        self.assertEqual(field_map["交会事件编号"], "CONJ-20260423-001")
        self.assertEqual(field_map["目标标识"], "FENGYUN-1C-DEB")
        self.assertEqual(field_map["碰撞对象"], "TEST-SAT-A")
        self.assertEqual(field_map["主目标 NORAD"], "30671")
        self.assertEqual(field_map["副目标 NORAD"], "43210")
        self.assertEqual(field_map["最近接近时间"], "2026-04-23T11:45:00Z")
        self.assertEqual(field_map["最小距离"], 842.5)
        self.assertEqual(field_map["相对速度"], 14321.9)
        self.assertEqual(field_map["碰撞概率"], 0.00018)
        self.assertEqual(field_map["参考坐标系"], "RTN")
        self.assertEqual(extracted["missing_fields"], [])
        self.assertNotIn("mineru_quality", parsed)

    async def test_text_input_recommendation_does_not_surface_mineru_quality(self):
        from app.agent.tools import AgentTools

        class FakeClient:
            async def validate_cdm(self, cdm_clean):
                return {"valid": True, "message": "ok", "error_list": []}

            async def plugin_disposal(self, task_id, payload):
                return None

        tools = AgentTools(db=None, client=FakeClient())
        recommendation = await tools.recommend_action(
            "task-text-only",
            {
                "parsed_document": {
                    "summary": {"source": "text-input"},
                    "cdm_clean": {
                        "primary_object_name": "A",
                        "secondary_object_name": "B",
                        "tca_utc": "2026-04-23T11:45:00Z",
                        "miss_distance_m": 842.5,
                        "collision_probability": 0.00018,
                    },
                },
                "extracted_fields": {
                    "fields": [
                        {"name": "最小距离", "value": 842.5, "unit": "m"},
                        {"name": "碰撞概率", "value": 0.00018, "unit": ""},
                    ],
                    "cdm_clean": {
                        "miss_distance_m": 842.5,
                        "collision_probability": 0.00018,
                    },
                },
            },
        )

        self.assertNotIn("mineru_quality", recommendation)

    async def test_pdf_parser_raw_text_is_rechecked_by_llm_and_regex_before_missing_fields(self):
        from app.agent.tools import AgentTools

        raw_text = """CDM MESSAGE
OBJECT1_OBJECT_NAME: SENTINEL-A
OBJECT1_NORAD_CAT_ID: 48274
OBJECT2_OBJECT_NAME: CZ-2D DEB
OBJECT2_NORAD_CAT_ID: 30671
TCA: 2026-06-14T09:32:10Z
MISS_DISTANCE: 842.5 m
COLLISION_PROBABILITY: 1.8e-4
"""

        class FakeClient:
            async def parse_cdm_pdf(self, file_path: str):
                return {
                    "task_id": "mineru-task-raw",
                    "pages": 1,
                    "parse_status": "completed",
                    "extractor_source": "MinerU API",
                    "raw_text": raw_text,
                    "cdm_clean": {},
                }

            async def post(self, path, task_id, payload):
                raise RuntimeError("internal extractor unavailable")

        llm_result = {
            "primary_object_name": "SENTINEL-A",
            "secondary_object_name": "CZ-2D DEB",
            "tca_utc": "2026-06-14T09:32:10Z",
            "miss_distance_m": 842.5,
            "collision_probability": 0.00018,
        }
        tools = AgentTools(db=None, client=FakeClient())
        with patch("app.agent.tools._chat_completion_json", return_value=llm_result):
            parsed = await tools.parse_document(
                "task-pdf-raw",
                {
                    "task_context": {
                        "input_files": [
                            {
                                "original_name": "warning.pdf",
                                "stored_path": r"D:\data\raw\task-pdf-raw\warning.pdf",
                                "file_type": ".pdf",
                                "size": len(raw_text),
                            }
                        ]
                    }
                },
            )
            extracted = await tools.extract_event_fields("task-pdf-raw", {"parsed_document": parsed})

        field_map = {field["name"]: field["value"] for field in extracted["fields"]}
        self.assertEqual(parsed["summary"]["extractor_source"], "MinerU API + llm")
        self.assertEqual(field_map["目标标识"], "SENTINEL-A")
        self.assertEqual(field_map["碰撞对象"], "CZ-2D DEB")
        self.assertEqual(field_map["最近接近时间"], "2026-06-14T09:32:10Z")
        self.assertEqual(field_map["最小距离"], 842.5)
        self.assertEqual(field_map["碰撞概率"], 0.00018)
        self.assertEqual(extracted["missing_fields"], [])

    async def test_pdf_upload_uses_local_pdf_text_fallback_when_cdm_app_is_unavailable(self):
        from app.agent.tools import AgentTools

        raw_text = """CDM MESSAGE
OBJECT1_OBJECT_NAME: SENTINEL-A
OBJECT1_NORAD_CAT_ID: 48274
OBJECT2_OBJECT_NAME: CZ-2D DEB
OBJECT2_NORAD_CAT_ID: 30671
TCA: 2026-06-14T09:32:10Z
MISS_DISTANCE: 842.5 m
COLLISION_PROBABILITY: 1.8e-4
"""

        class FakeClient:
            async def parse_cdm_pdf(self, file_path: str):
                return None

            async def post(self, path, task_id, payload):
                raise RuntimeError("internal parser unavailable")

        tools = AgentTools(db=None, client=FakeClient())
        with (
            patch("app.agent.tools._read_pdf_text_input_file", return_value=("warning.pdf", raw_text)),
            patch("app.agent.tools._chat_completion_json", return_value=None),
        ):
            parsed = await tools.parse_document(
                "task-local-pdf",
                {
                    "task_context": {
                        "input_files": [
                            {
                                "original_name": "warning.pdf",
                                "stored_path": r"D:\data\raw\task-local-pdf\warning.pdf",
                                "file_type": ".pdf",
                                "size": len(raw_text),
                            }
                        ]
                    }
                },
            )
            extracted = await tools.extract_event_fields("task-local-pdf", {"parsed_document": parsed})

        field_map = {field["name"]: field["value"] for field in extracted["fields"]}
        self.assertEqual(parsed["summary"]["source"], "pdf-text-fallback")
        self.assertEqual(parsed["summary"]["extractor_source"], "pdfminer.six fallback + regex")
        self.assertEqual(field_map["目标标识"], "SENTINEL-A")
        self.assertEqual(field_map["碰撞对象"], "CZ-2D DEB")
        self.assertEqual(field_map["最近接近时间"], "2026-06-14T09:32:10Z")
        self.assertEqual(field_map["最小距离"], 842.5)
        self.assertEqual(field_map["碰撞概率"], 0.00018)
        self.assertEqual(extracted["missing_fields"], [])


if __name__ == "__main__":
    unittest.main()
