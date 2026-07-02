---
name: "collision-warning-cdm"
description: "解析空间碰撞预警 CDM，调用 MinerU 与校验工具，生成可解释、可复核的处置建议。"
---

# Collision Warning CDM Skill

本 Skill Pack 用于解析空间碰撞预警 CDM，编排 MinerU 文档理解、字段抽取、风险规则和校验 Harness，输出可解释、可复核的处置建议。

Use this skill when the input is a space conjunction warning document, CDM-style text, TLE-assisted conjunction case, or a PDF that may contain collision probability, TCA, miss distance, and object identifiers.

## Goal

Turn unstructured warning material into a traceable operational decision:

1. Parse the source document. PDF inputs must try MinerU first.
2. Normalize CDM fields into the domain profile in `profile.json`.
3. Preserve evidence for extracted fields whenever the parser provides page, paragraph, or source text.
4. Run the configured validation checks through the Evaluation/Validation Harness contracts.
5. Apply the risk rules from the profile and produce a recommendation with matched rules.
6. Degrade to data conflict or data insufficient when checks disagree or required fields are missing.

## Required Output

The final result must include:

- `extracted_fields`
- `action_recommendation.recommendation_type`
- `action_recommendation.matched_rules`
- `action_recommendation.skill_pack`
- `action_recommendation.skill_profile`
- `action_recommendation.validation_harness`
- `report_markdown`
- `agent_trace_summary`

## Tool Contracts

Tool contracts live in `tool_contracts/`. The runtime must not call ad hoc tools without recording a compatible contract result.

## Recovery Policy

Recovery rules live in `recovery_policy.json`. They define how to continue when MinerU, field extraction, or orbit validation is incomplete.
