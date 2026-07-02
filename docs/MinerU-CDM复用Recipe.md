# MinerU-CDM 复用 Recipe

## 目标

将航天交会预警 PDF 转换为可复用的 `cdm_clean` 中间表示，并保留字段来源、解析质量和校验结果。这个 Recipe 面向发布后的复用场景：其他团队或业务系统可以沿用 MinerU 文档理解入口，不必重写空间碰撞预警全链路。

## 输入

- CDM PDF：正式预警文档、扫描件、跨页表格、低质量 OCR 文档。
- 文本材料：值班记录、邮件正文、Markdown 纪要。
- TLE：主目标与交会目标的两行根数。

注意：只有 PDF 路径会展示 `MinerU 解析质量`。纯文本输入不会经过 MinerU，因此不输出 MinerU 等级，避免把文本抽取质量误报为 PDF 解析质量。

## 输出 Schema

```json
{
  "message_id": "CDM-20260614-042",
  "conjunction_id": "CONJ-20260614-LEO-042",
  "primary_object_name": "EARTH-OBS-7",
  "secondary_object_name": "CZ-2D DEB",
  "primary_norad_id": "48274",
  "secondary_norad_id": "30671",
  "tca_utc": "2026-06-14T09:32:10Z",
  "miss_distance_m": 482.0,
  "relative_speed_mps": 14210.0,
  "collision_probability": 0.0017,
  "reference_frame": "RTN",
  "covariance_present": true,
  "tle_sets": {
    "48274": {
      "line1": "1 48274U ...",
      "line2": "2 48274 ...",
      "source": "warning.pdf"
    }
  }
}
```

## 推荐流程

1. MinerU API 优先解析 PDF，保留页码、表格、段落和原文证据。
2. API 不可用或质量不足时，降级到 `magic-pdf txt/auto`。
3. 扫描件或表格恢复不足时，降级到 `magic-pdf ocr`。
4. 外部解析链路仍不可用时，使用 `pdfminer.six` 抽取 PDF 原文，保留低质量标记并继续进入字段补抽取。
5. 将 PDF 原文和文本输入统一抽取为 `cdm_clean`，规则抽取不足时由 LLM 判断自然语言里的目标、TCA、距离和碰撞概率。
6. 对 LLM 返回的 `primary_object`、`secondary_object`、`tca`、`miss_distance` 等别名做标准字段归一。
7. 用 Skill profile 执行字段口径、阈值和规则。
8. 用 Validation Harness 执行 CDM schema、SGP4/TLE 和后续扩展校验。

## 质量画像

每次解析都应输出：

- `quality_grade`：A/B/C。
- `field_coverage`：必需 CDM 字段覆盖率。
- `evidence_coverage`：字段是否有来源页码/原文片段。
- `fallback_level`：MinerU API、magic-pdf、OCR、pdfminer.six fallback 或其他本地原文抽取。
- `recovery_summary`：面向用户的恢复路径说明。

## 样例集建议

| 样例 | 目的 |
| --- | --- |
| 标准 CCSDS CDM | 验证结构化字段和单位转换 |
| 低质量扫描 OCR | 验证 MinerU OCR 和降级恢复 |
| 跨页表格 PDF | 验证表格字段不丢失 |
| 缺少碰撞概率 | 验证数据不足结论 |
| CDM 与 TLE 冲突 | 验证 Harness 冲突降级 |
| 多事件批处理 | 验证风险队列和批量评测 |

## 本项目提供的测试案例

| 文件 | 用途 | SGP4 预期 |
| --- | --- | --- |
| `examples/pdf/cdm_high_risk_operational_case.pdf` | 高风险业务 CDM，验证 PDF 上传和原文兜底 | 未提供 TLE 时 SGP4 跳过 |
| `examples/pdf/cdm_low_quality_missing_probability_case.pdf` | 低质量/缺字段 PDF，验证数据不足结论 | 未提供 TLE 时 SGP4 跳过 |
| `examples/pdf/cdm_sgp4_consistent_reference_case.pdf` | 合成 SGP4 一致性参考样例 | 同源 TLE，作为校验链路 sanity check |
| `backend/tests/fixtures/sgp4_consistent_reference_case.txt` | 合成 SGP4 一致性参考样例 | 同源 TLE，作为校验链路 sanity check |

## 复用价值

- 对 MinerU：提供垂直行业 PDF 解析样例和质量评测口径。
- 对航天业务：形成 CDM 文档到处置建议的标准中间层。
- 对开源生态：其他场景可替换 Skill profile 和 Harness check，复用 Agent 编排框架。
