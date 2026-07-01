# 空间碰撞预警处置智能体

面向空间碎片交会预警业务的多模态输入解析、Agent 编排、风险分级与处置建议生成系统。核心价值：将 CDM 预警消息（PDF / 文本 / TLE）解析为可计算结构，结合规则阈值、SGP4 物理校验插件与多智能体协同，输出可追溯、可复核的处置结论，并在对话流中内嵌可视化结果。

## 核心能力

1. **多模态输入**：支持 PDF（走 cdm-app 解析服务）、纯文本 / Markdown / TLE 文件（本地正则 + LLM 双通道抽取），以及 URL 与表单策略参数。
2. **Agent 编排**：基于 `AgentRunner` 的固定计划与 LLM 计划双路径，按 `context_loading → planning → document_parsing → field_extraction → action_advisory → report_generation → finalization` 流转，每步带状态机记录与 SSE 事件。
3. **风险分级**：碰撞概率（Pc）+ 最小距离（D）双阈值规则，输出立即规避 / 轨道维持 / 继续观测 / 数据不足 / 数据冲突 五类结论。
4. **SGP4 物理校验**：从输入中提取两行根数（TLE），通过处置建议插件用 SGP4 推算最小距离与 TCA，与外部 CDM 比对，冲突时降级为 `data_conflict_review`。
5. **对话内嵌结果**：SSE `done` 事件携带完整 `report`，前端 `ChatResultCard` + `RiskGauge` 在对话流内直接渲染仪表盘、命中规则与缺失提示。
6. **证据追溯**：每个抽取字段携带 `evidence`（来源 / 页码 / 段落 / 文本），报告 Markdown 与 JSON 同时落盘 `data/report/{task_id}.json`。

## 技术栈

| 层 | 技术 |
|---|---|
| 后端 | Python 3.11+ · FastAPI · SQLAlchemy 2 · loguru · httpx · sgp4 |
| 编排 | `AgentRunner`（默认）+ LangGraph（legacy / `ORCHESTRATION_MODE=langgraph`）· sse-starlette |
| LLM | OpenAI-compatible（默认 SiliconFlow · `Qwen/Qwen3-8B`） |
| 前端 | React 19 · Vite 8 · TypeScript 6 · Tailwind CSS v4 · shadcn/ui · Zustand · react-router 7 |
| 数据库 | SQLite（`data/collision_warning.db`） |
| 外部插件 | `external/cdm-app`（PDF 解析与 CDM 校验）· `external/collision_agent_with_physics.py`（SGP4 物理校验 + 多智能体） |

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
│   │   │   ├── report_builder.py  # 报告与 Markdown 组装
│   │   │   ├── policy.py          # ALLOWED_TOOLS / DEFAULT_PLAN_STEPS / FIELD_ALIASES
│   │   │   ├── prompts.py         # 系统提示词
│   │   │   └── schemas.py         # AgentPlan / ToolCall / StepStatus Pydantic
│   │   ├── orchestrator/          # LangGraph legacy 编排 + SSE 接口（端口 8001）
│   │   │   ├── api.py             # /orchestrator/* 路由
│   │   │   ├── graph.py           # compiled_graph
│   │   │   ├── nodes.py           # 节点定义
│   │   │   └── state.py
│   │   ├── api/
│   │   │   ├── v1/tasks.py        # 外部 API：/api/v1/tasks*
│   │   │   └── internal/          # 内部工具接口（parser/extractor/validator/report）
│   │   ├── models/task.py         # Task / AgentPlan / AgentToolCall / TaskArtifact
│   │   ├── schemas/common.py      # TaskType / TaskStatus / StepName 枚举
│   │   ├── services/              # task_service / pipeline_service
│   │   ├── pipeline/              # 旧四步管线（mock 兜底）
│   │   └── utils/                 # logger / mock_data
│   ├── tests/
│   │   ├── fixtures/sgp4_conjunction_case.txt   # SGP4 测试工况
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
├── docs/方案设计.md                # 详细设计文档
└── 测试样例及测试结果/             # 5 套真实测试样本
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

可选：CDM 解析服务（8002）与处置建议插件（8003）见 `external/cdm-app/README.md` 与 `external/collision_agent_with_physics.py`。Windows 下也可直接运行 `scripts/start-dev.ps1`。

### 2. 前端

```bash
cd frontend
npm install
npm run dev
```

访问 http://localhost:5173 ；`/api` 请求经 Vite 代理转发到 `localhost:9000`。

> `.env` 必须配置：未填 `OPENAI_API_KEY` 时主 Agent 退化为固定计划（`fixed_fallback`），不调用 LLM 抽取与处置插件 LLM 通道。

## 测试工况说明

| 工况 | 输入 | 验证点 |
|---|---|---|
| 标准文本 | 中文 CDM 预警消息（事件编号 / TCA / 距离 / 概率） | 正则通道抽全关键字段，无 `missing_fields`，结论为 `orbit_maintain` 或 `continue_observe` |
| SGP4 物理校验 | `backend/tests/fixtures/sgp4_conjunction_case.txt`（含两套 TLE：FENGYUN-1C-DEB 30671 / TEST-SAT-A 43210） | `_extract_tle_sets` 抽出 2 套 TLE，`plugin_physics_check` 返回 `consistent` 或 `conflict`，命中规则包含 `R-PHY-001` 时结论为 `data_conflict_review` |
| 高风险 | Pc ≥ 1e-3 或 D ≤ 500 m（如 Hubble 极高风险样本） | 命中 `R-001` / `R-003`，结论 `immediate_evade`，置信度 0.9，前端红色 LED |
| 缺字段 | 缺失 `miss_distance_m` 或 `collision_probability` | 结论 `data_insufficient`（置信度 0.45），`summary.missing_info.warnings` 反馈字段，**不触发人工复核**，`manual_review_required = false` |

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
