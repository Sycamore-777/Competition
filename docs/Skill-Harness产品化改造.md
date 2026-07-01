# Skill / Harness 产品化改造说明

## 结论

这个项目适合融入 Skill 和 Harness 技术，而且这是从比赛 demo 走向产品化智能系统的关键一步。

- **Skill** 负责沉淀领域知识：字段口径、风险阈值、规则名称、证据要求、MinerU 解析定位、可采信等级。
- **Harness** 负责统一验证过程：CDM schema 校验、SGP4 物理校验，以及未来的精密星历、雷达观测、光学观测、协方差一致性校验。

改造后，系统不再只是“Agent 调几个工具”，而是变成“领域 Skill 驱动的 Agent + 可扩展验证 Harness”。这更接近真实产品：可配置、可评测、可扩展、可审计。

## 本次已落地的代码改造

| 文件 | 作用 |
| --- | --- |
| `backend/app/agent/skills/collision_warning_v1.json` | 默认领域 Skill，定义 MinerU 角色、必需字段、风险阈值、规则、Harness 校验项和扩展点 |
| `backend/app/agent/domain_skill.py` | Skill profile 加载器，支持通过 `AGENT_SKILL_PROFILE_PATH` 切换领域配置 |
| `backend/app/agent/validation_harness.py` | Validation Harness，统一调度 CDM schema 校验和 SGP4 物理校验 |
| `backend/app/agent/tools.py` | `recommend_action` 改为先跑 Harness，再按 Skill 阈值生成规则结论 |
| `backend/app/agent/report_builder.py` | Markdown 报告新增 Skill / Harness 校验摘要 |
| `backend/app/schemas/task.py` | API response schema 新增 `skill_profile`、`validation_harness`、`plugin_llm_usage` 等字段 |
| `frontend/src/types/task.ts` | 前端类型补齐 Skill / Harness 字段 |
| `backend/tests/test_skill_harness_productization.py` | 验证阈值可配置和 Harness 校验项输出 |

## 架构变化

```mermaid
flowchart LR
    Input["CDM PDF / 文本 / TLE"] --> MinerU["MinerU / cdm-app\nPDF 文档理解"]
    Input --> Text["文本正则 + LLM"]
    MinerU --> Skill["Collision Warning Skill\n字段 / 阈值 / 规则 / 证据口径"]
    Text --> Skill
    Skill --> Harness["Validation Harness"]
    Harness --> Schema["CDM schema 校验"]
    Harness --> SGP4["SGP4 物理校验"]
    Harness --> Future["精密星历 / 雷达 / 光学 / 协方差"]
    Skill --> Rules["可配置风险规则"]
    Schema --> Decision["处置建议 + 可采信等级"]
    SGP4 --> Decision
    Future --> Decision
    Rules --> Decision
    Decision --> Report["JSON + Markdown + 审计日志"]
```

## 为什么这会让项目更像产品

1. **配置化**  
   风险阈值、必需字段、规则名称和校验项不再散落在代码里，可通过 Skill profile 调整。

2. **可扩展**  
   SGP4 不再是唯一校验方式，而是 Harness 中的一个 check。后续可接入精密星历、雷达观测、光学观测和协方差校验。

3. **可评测**  
   每个校验项都有 `check_id`、状态、说明和输出。系统可以统计哪些样例通过、哪些冲突、哪些跳过。

4. **可解释**  
   最终报告同时展示规则命中和 Harness 校验摘要，能说明“为什么这么建议”和“这个建议是否可信”。

5. **可迁移**  
   将来要扩展到发射窗口分析、在轨异常处置、轨道保持评估，只需要新增 Skill profile 和 Harness check，而不是重写 Agent。

## 后续建议

## 面向评分规则的新增产品改进

| 评分维度 | 已补强能力 | 产品价值 |
| --- | --- | --- |
| 复杂文档解析与结构化输出 | 新增真实 CDM 文本样例，覆盖 CCSDS 风格字段、表格残片、OCR 恢复文本和 TLE | 不再依赖“答案已经整理好”的测试输入 |
| 信息抽取、清洗与可追溯 | 报告新增字段证据链，连接字段来源、规则命中和 Harness check | 可回答“字段从哪里来、为什么影响结论” |
| 难点场景攻克与技术创新 | Skill + Harness + MinerU 质量画像组合 | 从工具调用升级为可评测智能系统 |
| Agent 任务规划与自动执行 | 解析结果携带恢复路径和质量等级 | 异常恢复不再隐藏在日志中 |
| MinerU 工具调用与异常恢复 | 新增 `mineru_quality`，记录 API、magic-pdf、OCR、PyMuPDF fallback 路径 | 让 MinerU 在产品界面和报告中成为显性能力 |
| 系统稳定性与工程可复现 | 新增 Harness 批量评测模块，可统计执行率、冲突率、缺失数据率 | 支撑样例集回归和比赛验收 |
| 开源共享与产业生态价值 | 新增 `docs/MinerU-CDM复用Recipe.md` | 将项目沉淀为可复用行业 Recipe |

## 本轮质量修正

- 纯文本输入不再展示 MinerU 解析等级，因为该路径未经过 MinerU PDF 解析。
- 业务 PDF 样例不再夹带未验证 TLE，避免 SGP4 递推出现伪冲突。
- SGP4 单独提供一致性参考 PDF，用于验证校验链路是否可执行。
- 前端结果页收敛为“处置判读 / 校验与可信度 / 命中规则 / 降级说明”，移除重复的旧物理插件展示块。

## 当前新增建议

- 将 Skill profile 管理做成后台配置页，允许业务人员调整阈值但保留版本记录。
- 将 Harness 批量评测命令接入前端或 CLI，对测试样例集输出通过率、冲突率、跳过率和证据完整率。
- 将 MinerU 解析质量进一步纳入 Harness，例如页数、表格抽取、文本覆盖率、字段来源质量。
- 增加 `trust_level` 字段，综合字段完整性、规则命中、校验一致性和证据质量，输出 A/B/C 三档可采信等级。
