# Skill Pack / Harness 产品化改造说明

## 结论

当前项目已经从“借用 Skill / Harness 概念”升级为更贴近官方口径的落地形态：

- **Skill Pack**：一个可复用能力包，包含 `SKILL.md`、领域 profile、工具契约、恢复策略和样例。
- **Domain Skill Profile**：Skill Pack 内部的业务配置，负责字段、别名、阈值、规则和 check 列表。
- **Validation Harness**：运行时校验框架，负责执行 CDM schema、SGP4 以及后续扩展 check。
- **Evaluation Harness**：评测外壳，负责加载案例、按产品评测维度打分、输出 scorecard 和 Markdown 评测报告。

这样讲更严谨：系统不是简单把 JSON 叫 Skill，也不是把 SGP4 函数叫 Harness，而是把“可复用能力包”和“可复现评测外壳”都落到了代码里。

## 本次已落地的代码改造

| 文件 | 作用 |
| --- | --- |
| `backend/app/agent/skill_packs/collision_warning/SKILL.md` | Skill Pack 的触发条件、执行步骤、必需输出和恢复原则 |
| `backend/app/agent/skill_packs/collision_warning/profile.json` | 领域 profile：字段、阈值、规则、Harness check 和扩展点 |
| `backend/app/agent/skill_packs/collision_warning/tool_contracts/*.json` | MinerU、校验、报告等工具的输入输出契约 |
| `backend/app/agent/skill_packs/collision_warning/recovery_policy.json` | MinerU 不可用、纯文本输入、字段缺失、物理冲突时的恢复策略 |
| `backend/app/agent/skill_packs/collision_warning/examples/*.json` | Skill Pack 自带样例，用于复用和评测 |
| `backend/app/agent/skill_pack.py` | Skill Pack 加载器，支持 `AGENT_SKILL_PACK_PATH` 切换 |
| `backend/app/agent/validation_harness.py` | 运行时 Validation Harness，执行 profile 中配置的 check |
| `backend/app/agent/evaluation_harness.py` | Evaluation Harness，按评测维度生成 scorecard |
| `backend/app/agent/evaluation_cases/collision_warning_cases.json` | 默认评测案例 |
| `backend/app/api/internal/evaluation.py` | 内部评测 API：暴露 harness 元数据和评测入口 |
| `backend/tests/test_skill_pack_runtime.py` | 验证 Skill Pack 形态和运行时挂载 |
| `backend/tests/test_evaluation_harness_runtime.py` | 验证 Evaluation Harness 案例加载、评测和 Markdown 输出 |
| `backend/tests/test_evaluation_api.py` | 验证内部评测 API 可用 |

## 架构变化

```mermaid
flowchart LR
    Input["CDM PDF / 文本 / TLE"] --> MinerU["MinerU / magic-pdf\nPDF 文档理解"]
    Input --> PdfText["pdfminer.six\nPDF 原文兜底"]
    Input --> Text["文本正则 + LLM 抽取"]
    MinerU --> Clean["cdm_clean\n统一中间表示"]
    PdfText --> Clean
    Text --> Clean
    Clean --> Pack["Skill Pack\nSKILL.md / profile / contracts / examples"]
    Pack --> Rules["可配置风险规则"]
    Pack --> Validation["Validation Harness"]
    Validation --> Schema["CDM schema"]
    Validation --> SGP4["SGP4"]
    Validation --> Future["精密星历 / 雷达 / 光学 / 协方差"]
    Rules --> Decision["处置建议 + 证据链"]
    Schema --> Decision
    SGP4 --> Decision
    Future --> Decision
    Decision --> Report["JSON + Markdown 报告"]
    Report --> Eval["Evaluation Harness\n产品评测 scorecard"]
```

## 为什么这会让项目更像产品

1. **可复用**
   能力不再散落在代码里，而是以 Skill Pack 形式组织，包含说明、配置、契约、恢复策略和样例。

2. **可配置**
   风险阈值、必需字段、规则名称和校验项由 profile 管理，可通过 `AGENT_SKILL_PACK_PATH` 或 `AGENT_SKILL_PROFILE_PATH` 切换。

3. **可扩展**
   SGP4 只是 Validation Harness 的一个 check。后续可接入精密星历、雷达观测、光学观测和协方差一致性。

4. **可评测**
   Evaluation Harness 将产品评测维度固化为 scorecard，支持案例级得分、维度平均分和 Markdown 评测报告。

5. **可审计**
   最终报告展示 Skill Pack、规则命中、Harness check、MinerU 质量画像和 Agent 工具调用摘要。

## 面向产品评测的新增改进

| 评测维度 | 已补强能力 | 产品价值 |
| --- | --- | --- |
| 复杂文档解析与结构化输出 | Skill Pack 强制 PDF 输入优先经过 MinerU，Evaluation Harness 检查字段覆盖 | 证明复杂文档能进入统一结构 |
| 信息抽取、清洗与可追溯 | 报告输出字段证据链、规则命中和 Harness 摘要 | 能回答“字段从哪里来、为什么影响结论” |
| 难点场景攻克与技术创新 | Skill Pack + Validation Harness + Evaluation Harness 组合 | 从工具调用升级为可复用、可评测智能系统 |
| Agent 任务规划与自动执行 | Skill Pack 定义执行步骤和必需输出，报告记录工具调用 | Agent 行为有契约，不靠临场 prompt |
| MinerU 工具调用与异常恢复 | `recovery_policy.json` 明确 MinerU 失败、OCR、fallback 和文本输入策略 | MinerU 使用与降级路径可解释 |
| 系统稳定性与工程可复现 | 内部 API 可输出 scorecard，测试覆盖运行时和评测入口 | 产品演示和回归测试可复现 |
| 开源共享与产业生态价值 | Skill Pack 文件夹可复用，Recipe 文档可迁移到其他 CDM 场景 | 具备行业复用价值 |

## 本轮质量修正

- 纯文本输入不再展示 MinerU 解析等级，因为该路径未经过 MinerU PDF 解析。
- 后端运行环境补齐 `pdfminer.six`，MinerU/cdm-app 不可用时仍可从文本型 PDF 抽取原文。
- LLM 返回 `primary_object`、`secondary_object`、`tca`、`miss_distance` 等别名时会归一到标准 CDM 字段。
- 业务 PDF 样例不再夹带未验证 TLE，避免 SGP4 递推出现伪冲突。
- SGP4 只在 TLE 充分时执行；缺 TLE 时明确跳过并保留解释。
- 前端结果页收敛为“处置判读 / 校验与可信度 / 命中规则 / 降级说明”，移除重复的旧物理插件展示块。
- 当前回归基线：后端 `61` 个 unittest 用例通过，前端 lint 和 build 通过。

## 当前可调用入口

- `GET /internal/evaluation/harness`：返回 Skill Pack 摘要、评测权重和默认案例。
- `POST /internal/evaluation/score`：输入 `case_id` 和报告 JSON，返回 scorecard 与 Markdown 评测报告。

## 后续建议

- 将 Skill Pack 管理做成后台配置页，允许业务人员调整阈值但保留版本记录。
- 将 Evaluation Harness scorecard 接入前端驾驶舱。
- 将 MinerU 页级质量、表格抽取质量和 OCR 置信度纳入 Evaluation Harness。
- 为精密星历、雷达观测、光学观测各新增一个 Validation Harness check。
