# 空间碰撞预警处置智能体

面向卫星运营、空间态势感知和应急会商的碰撞预警处置系统。核心价值：将 CDM 预警消息（PDF / 文本 / TLE）解析为可计算结构，结合 MinerU 文档理解、可配置风险规则、可扩展校验 Harness 与 Skill Pack 领域能力，输出可追溯、可复核、可批量评测的处置结论。

## 核心能力

1. **MinerU 优先的文档解析**：PDF 先走 cdm-app/MinerU 链路，保留复杂版式、表格、跨页和原文溯源；外部服务不可用时，使用 `pdfminer.six` 抽取 PDF 原文，再进入规则与大模型补抽取。
2. **多模态输入**：支持 PDF、纯文本、Markdown、TLE 文件、URL 与表单策略参数。纯文本不会标记 MinerU 解析等级，避免把非 PDF 输入伪装成 MinerU 结果。
3. **Skill Pack 领域能力**：碰撞预警的字段契约、工具契约、恢复策略、示例案例和任务说明集中在 `skill_packs/collision_warning/`，便于复用、迁移和演示。
4. **Agent 编排**：基于 `AgentRunner` 的固定计划与 LLM 计划双路径，按 `context_loading → planning → document_parsing → field_extraction → action_advisory → report_generation → finalization` 流转，每步带状态机记录与 SSE 事件。
5. **可配置风险规则**：碰撞概率（Pc）+ 最小距离（D）双阈值规则，输出立即规避 / 轨道维持 / 继续观测 / 数据不足 / 数据冲突 五类结论，规则阈值可配置、可解释、可替换。
6. **可扩展 Validation Harness**：字段完整性、证据链、SGP4/TLE 物理一致性等校验通过 Harness 编排。SGP4 只是插件式校验之一，缺少 TLE 时明确跳过并说明原因。
7. **LLM + 规则补抽取**：当材料只给自然语言描述时，大模型参与字段判断；系统会把 `primary_object`、`tca`、`miss_distance` 等常见别名归一到标准字段，降低漏抽取风险。
8. **对话内嵌结果与证据追溯**：SSE `done` 事件携带完整 `report`，前端直接渲染风险、证据、命中规则、解析质量和缺失提示。

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.11+ · FastAPI · SQLAlchemy 2 · loguru · httpx · pdfminer.six · sgp4 |
| 编排 | `AgentRunner`（默认）+ LangGraph（legacy / `ORCHESTRATION_MODE=langgraph`）· sse-starlette |
| LLM | OpenAI-compatible（默认 SiliconFlow · `Qwen/Qwen3-8B`） |
| 前端 | React 19 · Vite 8 · TypeScript 6 · Tailwind CSS v4 · shadcn/ui · Zustand · react-router 7 |
| 数据库 | SQLite（`data/collision_warning.db`） |
| 外部插件 | `external/cdm-app`（MinerU/PDF 解析与 CDM 校验）· `external/collision_agent_with_physics.py`（SGP4 物理校验 + 多智能体） |

依赖清单见 `backend/requirements.txt` 与 `frontend/package.json`。

## 项目结构

```
Competition/
├── backend/                       # FastAPI 后端
│   ├── app/
│   │   ├── main.py                # 应用入口（端口 9000）
│   │   ├── config.py              # Settings 配置（.env 驱动）
│   │   ├── database.py            # SQLAlchemy 会话
│   │   ├── agent/                 # 主 Agent
│   │   │   ├── runner.py          # AgentRunner 编排核心
│   │   │   ├── planner.py         # LLM / 固定计划生成
│   │   │   ├── tools.py           # parse_document / extract_event_fields / recommend_action / generate_report
│   │   │   ├── tool_client.py     # cdm-app + 处置插件 HTTP 客户端
│   │   │   ├── skill_pack.py      # Skill Pack 加载与运行时
│   │   │   ├── validation_harness.py # 字段、规则、SGP4 和证据校验
│   │   │   ├── evaluation_harness.py # 批量评测与指标映射
│   │   │   ├── mineru_quality.py  # MinerU 解析质量画像
│   │   │   ├── report_builder.py  # 报告与 Markdown 组装
│   │   │   ├── policy.py          # ALLOWED_TOOLS / DEFAULT_PLAN_STEPS / FIELD_ALIASES
│   │   │   ├── prompts.py         # 系统提示词
│   │   │   ├── schemas.py         # AgentPlan / ToolCall / StepStatus Pydantic
│   │   │   └── skill_packs/       # collision_warning 能力包、工具契约和示例
│   │   ├── orchestrator/          # LangGraph legacy 编排 + SSE 接口（端口 8001）
│   │   │   ├── api.py             # /orchestrator/* 路由
│   │   │   ├── graph.py           # compiled_graph
│   │   │   ├── nodes.py           # 节点定义
│   │   │   └── state.py
│   │   ├── api/
│   │   │   ├── v1/tasks.py        # 外部 API：/api/v1/tasks*
│   │   │   └── internal/          # 内部工具接口（parser/extractor/validator/report/evaluation）
│   │   ├── models/task.py         # Task / AgentPlan / AgentToolCall / TaskArtifact
│   │   ├── schemas/common.py      # TaskType / TaskStatus / StepName 枚举
│   │   ├── services/              # task_service / pipeline_service
│   │   ├── pipeline/              # 旧四步管线（mock 兜底）
│   │   └── utils/                 # logger / mock_data
│   ├── tests/
│   │   ├── fixtures/sgp4_consistent_reference_case.txt # SGP4 一致性参考工况
│   │   ├── test_skill_pack_runtime.py           # Skill Pack 运行时
│   │   ├── test_evaluation_harness_runtime.py   # 批量评测 Harness
│   │   ├── test_pdf_case_assets.py              # PDF 样例原文兜底
│   │   ├── test_agent_recommendation.py        # 处置建议 / 物理校验冲突
│   │   ├── test_agent_runner_review_policy.py  # 缺字段不触发人工复核
│   │   ├── test_sgp4_fixture.py                # TLE 提取
│   │   └── test_pdf_upload_flow.py             # PDF 上传链路
│   ├── .env.example
│   └── requirements.txt
├── external/
│   ├── cdm-app/                   # CDM PDF 解析与校验服务（端口 8002）
│   └── collision_agent_with_physics.py  # 处置建议插件（端口 8003）
├── frontend/
│   ├── src/
│   │   ├── pages/
│   │   │   ├── Chat.tsx           # 对话内嵌结果页
│   │   │   ├── TaskSubmit.tsx     # 任务提交
│   │   │   ├── TaskMonitor.tsx    # 状态监控
│   │   │   └── TaskResult.tsx     # 完整结果
│   │   ├── components/
│   │   │   ├── ChatResultCard.tsx # 对话内嵌结果卡片
│   │   │   ├── RiskGauge.tsx      # 碰撞概率仪表盘
│   │   │   ├── EvidencePanel.tsx  # 证据追溯
│   │   │   ├── FieldTable.tsx
│   │   │   └── StepTimeline.tsx
│   │   ├── store/useTaskStore.ts  # Zustand
│   │   ├── api/task.ts            # axios 封装
│   │   └── constants/index.ts     # STEP / RECOMMENDATION 配置
│   ├── package.json
│   └── vite.config.ts
├── scripts/start-dev.ps1          # 一键启动（Windows）
├── docs/
│   ├── 方案设计.md                # 架构与关键链路
│   ├── MinerU-CDM复用Recipe.md    # MinerU/CDM 复用说明
│   └── Skill-Harness产品化改造.md # Skill Pack 与 Harness 说明
└── examples/pdf/                  # 可发布 PDF 样例
```

## 快速启动

### 1. 后端（主服务 + Agent 编排）

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate              # Windows
# source .venv/bin/activate         # macOS / Linux
pip install -r requirements.txt
copy .env.example .env              # macOS: cp .env.example .env
```

编辑 `backend/.env`，至少填写 `OPENAI_API_KEY`；其余变量见 `.env.example`。

启动主后端（端口 9000）：

```bash
uvicorn app.main:app --reload --reload-dir app --port 9000
```

启动 Agent 编排服务（端口 8001，提供 SSE 流）：

```bash
uvicorn app.orchestrator.api:app --reload --reload-dir app --port 8001
```

可选：CDM 解析服务（8002）与处置建议插件（8003）见 `external/cdm-app/README.md` 与 `external/collision_agent_with_physics.py`。Windows 下也可直接运行：

```powershell
.\scripts\start-dev.ps1 -StopExisting
```

### 2. 前端

```bash
cd frontend
npm install
npm run dev
```

访问 http://localhost:5173 ；`/api` 请求经 Vite 代理转发到 `localhost:9000`。

> `.env` 必须配置：未填 `OPENAI_API_KEY` 时主 Agent 退化为固定计划（`fixed_fallback`），不调用 LLM 抽取与处置插件 LLM 通道。

## 测试工况说明

后端全量回归：

```powershell
$env:PYTHONPATH='backend'
backend\.venv\Scripts\python.exe -m unittest discover -s backend\tests -p 'test_*.py'
```

前端质量检查：

```powershell
cd frontend
npm run lint
npm run build
```

| 工况 | 输入 | 验证点 |
|---|---|---|
| PDF 高风险样例 | `examples/pdf/cdm_high_risk_operational_case.pdf` | MinerU/cdm-app 优先；不可用时由 `pdfminer.six` 抽取原文并进入补抽取，输出 `immediate_evade` |
| PDF 低质量样例 | `examples/pdf/cdm_low_quality_missing_probability_case.pdf` | 缺失碰撞概率时输出数据不足，不给出过强处置结论 |
| 标准文本 | 中文 CDM 预警消息（事件编号 / TCA / 距离 / 概率） | 正则 + LLM 双通道抽取，无 PDF 输入时不生成 MinerU 解析等级 |
| SGP4 物理校验 | `backend/tests/fixtures/sgp4_consistent_reference_case.txt` | 有 TLE 时执行插件式物理一致性校验；缺 TLE 时状态为 `skipped` 并写明原因 |
| 低质量多源材料 | `backend/tests/fixtures/realistic_cdm_low_quality_multisource.txt` | 字段缺失、冲突信息、原文证据和恢复策略可追溯 |
| 字段别名归一 | 大模型返回 `primary_object`、`secondary_object`、`tca`、`miss_distance` 等自然字段名 | 归一到 `primary_object_name`、`secondary_object_name`、`tca_utc`、`miss_distance_m`，避免前端误判缺失 |

当前验证基线：后端 `61` 个 unittest 用例通过；前端 `npm run lint` 和 `npm run build` 通过。Vite 在受限沙箱内可能因 Windows 原生依赖出现 `spawn EPERM`，非沙箱构建通过。

## 项目亮点

1. **MinerU 是结构化入口和质量信号**：不仅解析 PDF，还参与版面还原、原文溯源、质量画像和异常恢复。
2. **Skill 让领域能力产品化**：碰撞预警不是一次性 Prompt，而是可迁移的 Skill Pack，包含契约、示例、恢复策略和工具说明。
3. **Harness 让智能系统可验证**：字段、规则、物理一致性和报告质量可批量评测，减少“模型说了算”。
4. **规则灵活、校验可插拔**：风险阈值可配置，SGP4 只是当前校验插件，后续可接入 STK、外部轨道服务或人工复核节点。

## API 概览

### 外部接口（主后端 `:9000/api/v1`）

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/tasks` | 提交任务（multipart：task_type / url / text_input / strategy_config / files） |
| GET | `/api/v1/tasks` | 任务列表 |
| GET | `/api/v1/tasks/{task_id}` | 查询任务状态、步骤状态、输入文件、策略配置 |
| GET | `/api/v1/tasks/{task_id}/result` | 获取结果（extracted_fields / action_recommendation / summary / report_path） |
| POST | `/api/v1/tasks/{task_id}/retry` | 重试失败任务 |

### Agent 编排接口（`:8001/orchestrator`）

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/orchestrator/health` | 健康检查 |
| POST | `/orchestrator/tasks/{task_id}/run` | 异步触发 Agent 执行 |
| GET | `/orchestrator/tasks/{task_id}/state` | 读取当前 Agent 状态（步骤 / 工具调用 / 工件） |
| GET | `/orchestrator/tasks/{task_id}/stream` | SSE 流：`agent_started` / `plan_created` / `step_started` / `tool_call_started` / `tool_call_completed` / `artifact_saved` / `step_completed` / `done` / `error` |

`done` 事件 payload：`task_id`、`report_path`、`summary`、`total_elapsed`、`missing_info`，前端据此渲染 `ChatResultCard`。详细设计见 [docs/方案设计.md](docs/方案设计.md)。
