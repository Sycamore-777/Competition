# 项目详细分析报告

分析日期：2026-07-01  
分析范围：基于当前工作区文件状态进行静态分析，未修改任何代码文件，未启动服务，未执行测试命令。  
产出说明：本文件为新增分析文档。仓库当前已有大量未提交修改和未跟踪文件，本报告将它们视为当前项目状态的一部分。

## 1. 一句话结论

这是一个面向空间碎片交会预警 CDM 业务的全栈 Agent 系统。它以 FastAPI 后端为任务与编排中心，使用 AgentRunner 生成/执行工具计划，接入 CDM PDF 解析服务和 SGP4 物理校验插件，最终向 React 前端输出实时 SSE 进度、结构化字段、风险分级、处置建议、证据映射和 Markdown 分析简报。

当前项目已经具备较完整的 demo/比赛展示形态：任务提交、文档解析、字段抽取、规则处置、物理校验、报告落盘、运行轨迹和前端可视化基本闭环。但它仍有明显工程边界：外部 CDM 服务是内存任务表，SQLite 无迁移体系，URL 输入未真正接入，legacy LangGraph 路径与默认 Agent 路径存在契约偏差，部分后端结果字段会被 response model 过滤。

## 2. 项目定位

项目名称在配置中为 `Collision Warning Document Analysis Agent`，README 中对外定位为“空间碰撞预警处置智能体”。核心目标不是普通文档解析，而是把空间交会预警资料转成可计算、可追溯、可展示的处置结论。

业务输入包括：

- CDM PDF。
- 纯文本、Markdown、TLE 文件。
- 对话框中的文本输入。
- URL 字段，但当前默认 Agent 路径没有真正 fetch URL。
- 策略参数，例如重试、超时、解析精度。

业务输出包括：

- `cdm_clean` 统一中间表示。
- 结构化字段列表与证据映射。
- 风险分级与处置建议。
- SGP4 物理一致性校验结果。
- JSON 报告文件。
- Markdown 分析简报。
- Agent plan、tool calls、artifacts、step statuses 等审计轨迹。

## 3. 当前仓库概览

顶层目录职责如下：

| 路径 | 职责 |
| --- | --- |
| `backend/` | 主 FastAPI 后端、AgentRunner、内部 API、legacy pipeline、LangGraph orchestrator、测试 |
| `frontend/` | React + Vite 前端，对话式任务提交、状态监控、结果页 |
| `external/cdm-app/` | CDM PDF 解析服务，MinerU / PyMuPDF / LLM / 正则抽取 |
| `external/collision_agent_with_physics.py` | 处置建议插件，SGP4 轨道递推 + 多 LLM agent + 规则兜底 |
| `scripts/start-dev.ps1` | Windows 本地一键启动五个服务 |
| `docs/` | 设计文档、PPT 设计、Agent 改造方案 |
| `测试样例及测试结果/` | 6 组样例输入、报告、运行日志和测试记录 |
| `data/` | SQLite、上传文件、报告等运行数据，按 `.gitignore` 设计为本地生成物 |
| `logs/` | 运行日志，按 `.gitignore` 设计为本地生成物 |

静态盘点中主要文件类型数量：

| 类型 | 数量 |
| --- | ---: |
| Python `.py` | 66 |
| React `.tsx` | 28 |
| TypeScript `.ts` | 7 |
| Markdown `.md` | 19 |
| JSON `.json` | 32 |
| PDF `.pdf` | 8 |
| 文本 `.txt` | 18 |
| Word `.docx` | 2 |

## 4. 技术栈

后端：

- Python 3.11+。
- FastAPI。
- SQLAlchemy 2。
- Pydantic v2 / pydantic-settings。
- httpx。
- sse-starlette。
- loguru。
- SQLite。
- LangGraph 作为 legacy orchestrator。
- OpenAI-compatible Chat Completions。
- sgp4。

前端：

- React 19。
- Vite 8。
- TypeScript 6。
- Tailwind CSS v4。
- shadcn/ui 风格组件。
- Zustand。
- axios。
- react-router 7。
- lucide-react。
- sonner。

外部解析与插件：

- `external/cdm-app` 使用 MinerU、magic-pdf、PyMuPDF fallback、OpenAI-compatible LLM 和正则引擎。
- `external/collision_agent_with_physics.py` 使用 sgp4 和 OpenAI SDK。

## 5. 运行拓扑

本地开发部署由 4 个后端服务和 1 个前端服务组成：

| 服务 | 默认端口 | 入口 | 作用 |
| --- | ---: | --- | --- |
| 主后端 | 9000 | `backend/app/main.py` | 任务 API、数据库、internal API、Agent 任务启动 |
| Agent 编排服务 | 8001 | `backend/app/orchestrator/api.py` | SSE 进度流、Agent state 查询、legacy LangGraph 入口 |
| CDM 解析服务 | 8002 | `external/cdm-app/main.py` | PDF 上传、异步解析、CDM 校验 |
| 处置建议插件 | 8003 | `external/collision_agent_with_physics.py` | SGP4 物理校验、多智能体处置建议 |
| 前端 | 5173 | `frontend/vite.config.ts` | Web UI |

`scripts/start-dev.ps1` 会读取 `backend/.env`，检查端口，启动上述服务，并将 Python 子进程设置为 UTF-8 输出。脚本支持：

- `-DryRun` 只打印启动命令。
- `-SkipCdm` 跳过 CDM 服务。
- `-SkipPlugin` 跳过处置插件。
- `-SkipFrontend` 跳过前端。
- `-StopExisting` 停止看起来属于当前工作区的占用进程。

需要注意：两个外部服务源码中的 `if __name__ == "__main__"` 默认端口仍是 8000；实际开发部署依赖 uvicorn 命令覆盖到 8002/8003。

## 6. 核心架构

```mermaid
flowchart TD
    UI["React 前端\nChat / Monitor / Result"] -->|HTTP / multipart| API["主后端 :9000\n/api/v1/tasks"]
    UI -->|EventSource| SSE["编排服务 :8001\n/orchestrator/tasks/{id}/stream"]
    API --> DB["SQLite\nTask / AgentPlan / AgentToolCall / Artifact"]
    API --> Runner["AgentRunner\nplanner + tool dispatch"]
    SSE --> DB
    Runner --> Tools["AgentTools\nparse / extract / recommend / report"]
    Tools --> CDM["cdm-app :8002\nPDF parse / validate"]
    Tools --> Plugin["physics plugin :8003\nSGP4 + LLM agents"]
    Tools --> Report["report_builder\nJSON + Markdown"]
    Report --> Files["data/report/{task_id}.json"]
    Files --> API
    API --> UI
```

分层看，项目的设计相对清晰：

- 接入层：React 前端，提供对话提交、状态监控、结果报告。
- API 层：主 FastAPI，负责任务创建、文件保存、查询、重试、结果读取。
- 编排层：默认 `AgentRunner`，legacy `LangGraph` 保留。
- 工具层：`AgentTools` 暴露四个核心业务工具，planner 中允许五个工具名，但 `get_task_context` 会在规划前预加载，不进入实际 plan steps。
- 插件层：CDM PDF 解析服务和 SGP4 处置插件。
- 存储层：SQLite 表 + JSON 文本字段 + `data/report/*.json` 文件。

## 7. 默认任务执行链路

当前 `.env.example` 默认 `ORCHESTRATION_MODE=agent`，所以新任务走 `AgentRunner`，不是 legacy pipeline。

主路径如下：

1. 前端通过 `POST /api/v1/tasks` 提交 multipart 表单。
2. 主后端保存文件到 `data/raw/{task_id}/`。
3. 主后端创建 `Task` 行，初始化所有 `StepName` 状态为 `wait`。
4. `start_agent_task(task.id)` 在当前 event loop 中创建后台协程。
5. `AgentRunner.run()` 将任务置为 `running`。
6. `AgentTools.get_task_context()` 读取任务上下文。
7. `AgentPlanner.build_plan()` 尝试用 LLM 生成 JSON plan。
8. 若没有 `OPENAI_API_KEY` 或 LLM 失败，planner 使用固定四步计划。
9. Runner 顺序执行 `parse_document`、`extract_event_fields`、`recommend_action`、`generate_report`。
10. 每次工具调用写入 `AgentToolCall`，每个产物写入 `TaskArtifact`。
11. `report_builder.build_report()` 写入 `data/report/{task_id}.json`。
12. Runner 调用 `_finalize()`，写 `Task.result`，任务置为 `completed`。
13. 前端通过 SSE 或轮询看到状态变化，并通过 `/api/v1/tasks/{task_id}/result` 读取结果。

工具重试机制：

- 每个工具最多尝试 3 次，即首次执行 + 2 次重试。
- 指数退避初始 0.5 秒，倍率 2。
- 重试耗尽后写失败 tool call、失败 step、任务 `failed`。

## 8. Agent 规划机制

`backend/app/agent/planner.py` 采用“LLM 只产计划，后端执行工具”的模式。

优点：

- 不依赖模型原生 function calling。
- 工具白名单在代码中硬限制。
- 状态写入、重试、失败处理都由后端控制。
- 没有保存完整思维链，只保存结构化 plan 和 usage。

计划白名单：

- `get_task_context`
- `parse_document`
- `extract_event_fields`
- `recommend_action`
- `generate_report`

实际执行中，`get_task_context` 会在规划前预加载，planner 归一化时会剔除该工具。因此默认固定计划实际只有四步：

- `document_parsing`
- `field_extraction`
- `action_advisory`
- `report_generation`

这和部分文档中“5 个工具调用”说法有差异。代码当前以“上下文预加载 + 四个业务工具”的执行模式为准。

## 9. 数据模型

`backend/app/models/task.py` 中定义了五类表：

| 表 | 用途 |
| --- | --- |
| `tasks` | 主任务表，保存输入、状态、步骤 JSON、结果 JSON、错误、重试次数 |
| `agent_plans` | Agent 执行计划，保存目标、步骤、原始计划 JSON |
| `agent_tool_calls` | 工具调用审计，保存工具名、输入摘要、输出摘要、耗时、错误 |
| `task_artifacts` | 中间产物记录，例如 parsed document、extracted fields、report |
| `manual_review_records` | 人工复核记录，当前主路径基本不主动进入 |

状态枚举：

- `pending`
- `running`
- `completed`
- `failed`
- `manual_review`

步骤枚举：

- `context_loading`
- `planning`
- `document_parsing`
- `field_extraction`
- `action_advisory`
- `report_generation`
- `result_generation`
- `manual_review`
- `finalization`

当前没有 Alembic 迁移体系，`init_db()` 只调用 `Base.metadata.create_all(bind=engine)`。这对新库可用，但对已有 SQLite 表结构变更不可靠。

## 10. 文档解析策略

`AgentTools.parse_document()` 有三层路径：

1. 尝试将 PDF 文件送到 `cdm-app`。
2. 如果有 `.txt`、`.md`、`.tle`，走本地文本解析。
3. 如果前两者失败，尝试 internal `/parser/parse`；当前该接口是 mock。

PDF 路径：

- `ToolClient.parse_cdm_pdf()` 调用 `POST /api/v1/cdm/upload`。
- 轮询 `GET /api/v1/cdm/query`。
- 成功后读取 `cdm_clean`。
- 同时会从用户输入文本文件中提取 TLE 并合并到 `cdm_clean.tle_sets`。

文本路径：

- `_try_parse_text_inputs()` 读取 `.txt`、`.md`、`.tle`。
- `_extract_cdm_from_text()` 同时尝试正则与 LLM。
- LLM 成功时优先使用 LLM 字段。
- 正则补齐 LLM 缺失字段。
- TLE 始终从正则解析器提取，避免 LLM 改写 TLE。

正则解析支持：

- `CDM-YYYYMMDD-NNN`
- `CONJ-YYYYMMDD-NNN`
- 中文引号中的主副目标名。
- `NORAD 编号为 ...`。
- 中文 UTC 时间。
- 最小距离、相对速度、碰撞概率、参考系、协方差信息。
- TLE line1/line2 成对解析。

## 11. 字段抽取与 `cdm_clean`

统一中间表示 `cdm_clean` 是整个项目的数据核心。典型字段：

| 字段 | 含义 |
| --- | --- |
| `message_id` | CDM 消息编号 |
| `conjunction_id` | 交会事件编号 |
| `primary_object_name` | 主目标名称 |
| `secondary_object_name` | 副目标名称 |
| `primary_norad_id` | 主目标 NORAD |
| `secondary_norad_id` | 副目标 NORAD |
| `tca_utc` | 最近接近时刻 |
| `miss_distance_m` | 最小距离，米 |
| `relative_speed_mps` | 相对速度，米/秒 |
| `collision_probability` | 碰撞概率 |
| `reference_frame` | 参考系 |
| `covariance_present` | 是否有协方差 |
| `tle_sets` | TLE 集合 |

`extract_event_fields()` 优先把 `cdm_clean` 直接映射成中文字段列表：

- 事件编号
- 交会事件编号
- 目标标识
- 碰撞对象
- 主目标 NORAD
- 副目标 NORAD
- 最近接近时间
- 最小距离
- 相对速度
- 碰撞概率
- 参考坐标系
- 协方差信息

如果缺关键字段，整体置信度从 0.95 降为 0.65，并在 `missing_fields` 中记录：

- `primary_object_name`
- `secondary_object_name`
- `tca_utc`
- `miss_distance_m`
- `collision_probability`

## 12. 风险分级与处置建议

`_rule_based_recommendation()` 是本地确定性规则核心。

规则阈值：

| 规则 | 条件 | 结论影响 |
| --- | --- | --- |
| `R-001` | `Pc >= 1e-3` | 高概率，立即规避 |
| `R-002` | `Pc >= 1e-4` | 概率预警，轨道维持 |
| `R-003` | `D <= 500 m` | 近距离，立即规避 |
| `R-004` | `D <= 1000 m` | 安全包络预警，轨道维持 |
| `R-PHY-001` | SGP4 与外部 CDM 显著冲突 | 改写为数据冲突 |

结论类型：

| 类型 | 中文含义 | 典型触发 |
| --- | --- | --- |
| `immediate_evade` | 立即规避 | 高碰撞概率或极近距离 |
| `orbit_maintain` | 轨道维持 | 中等概率或 1 km 内 |
| `continue_observe` | 继续观测 | 未命中风险阈值 |
| `data_insufficient` | 数据不足 | 缺 Pc 或最小距离 |
| `data_conflict_review` | 数据冲突 | SGP4 和 CDM 偏差超阈值 |

重要设计取向：

- 当前代码不再因为缺字段自动进入人工复核。
- 缺字段时任务仍完成，报告中写 `missing_info` 和补充提示。
- SGP4 冲突时不要求人工复核状态，而是输出 `data_conflict_review`。

这和部分历史文档、样例记录中的“人工复核”表述不完全一致。

## 13. SGP4 物理校验插件

`external/collision_agent_with_physics.py` 是独立 FastAPI 服务，主接口：

- `POST /api/v1/plugin/disposal`

主逻辑：

1. 从主后端传入的 payload 中读取 NORAD、TCA、miss distance、collision probability、TLE。
2. 如果两个目标都提供了 TLE，使用 sgp4 在 TCA 前后 10 分钟内以 10 秒步长递推。
3. 计算最小距离、相对速度、计算 TCA。
4. 与外部 CDM 的最小距离和 TCA 对比。
5. 判断一致、冲突、跳过、数据不足或不可用。
6. 尝试运行四个 LLM agent：
   - 风险评估智能体。
   - 约束核查智能体。
   - 策略匹配智能体。
   - 共识决策智能体。
7. LLM 不可用时走确定性兜底输出。
8. 如果物理校验冲突，强制最终建议为“数据冲突”，置信度不高于 0.6。

冲突阈值：

- 距离倍率 `>= 10`。
- 或 TCA 差异 `>= 300s`。

需要注意：

- 插件只使用用户提供的 TLE 做正式物理校验。
- 内置 `satellite_db` 只用于约束核查，不用于正式 SGP4。
- 插件没有独立鉴权。
- 如果直接运行脚本，默认监听 8000；本项目脚本通过 uvicorn 覆盖到 8003。

## 14. CDM PDF 解析服务

`external/cdm-app` 是独立服务，主要 API：

| API | 作用 |
| --- | --- |
| `POST /api/v1/cdm/upload` | 上传 PDF，创建异步解析任务 |
| `GET /api/v1/cdm/query` | 查询解析状态和 `cdm_clean` |
| `POST /api/v1/cdm/validate` | 校验 `cdm_clean` |
| `GET /api/v1/cdm/debug_text` | 查看解析出的原始文本 |

解析链路：

1. `main.py` 接收 PDF，限制 10MB。
2. `tasks.py` 创建内存任务。
3. `mineru.py` 尝试 MinerU Python API。
4. 失败后尝试 `magic-pdf` CLI 的 `txt`、`auto`、`ocr` 模式。
5. 再失败则 PyMuPDF fallback。
6. `extractor.py` 优先 LLM 抽取，失败后正则抽取。
7. 返回 `cdm_clean`、`llm_usage`、`extractor_source`。

工程边界：

- 任务表在内存中，服务重启后任务状态丢失。
- task id 用当前内存任务数生成，重启后序号重置。
- 正则抽取要求字段完整，缺字段时可能导致解析失败，而不是返回部分字段。
- `validator.py` 当前只接受 `reference_frame == RTN`，但 README/设计中出现了 RIN/RIC 的支持描述，存在契约不一致。

## 15. API 分析

主外部 API 位于 `backend/app/api/v1/tasks.py`：

| 方法 | 路径 | 作用 |
| --- | --- | --- |
| POST | `/api/v1/tasks` | 创建任务，上传文件或文本 |
| GET | `/api/v1/tasks` | 最近 20 条任务 |
| GET | `/api/v1/tasks/{task_id}` | 任务状态 |
| GET | `/api/v1/tasks/{task_id}/result` | 任务结果 |
| POST | `/api/v1/tasks/{task_id}/manual-review/approve` | 人工确认并生成报告 |
| POST | `/api/v1/tasks/{task_id}/retry` | 重试失败或复核任务 |

internal API 位于 `backend/app/api/internal/`：

- `/internal/tasks/{task_id}/context`
- `/internal/tasks/{task_id}/plan`
- `/internal/tasks/{task_id}/steps/{step_name}`
- `/internal/tasks/{task_id}/tool-calls`
- `/internal/tasks/{task_id}/manual-review`
- `/internal/tasks/{task_id}/artifacts`
- `/internal/tasks/{task_id}/finalize`
- `/internal/tasks/{task_id}/fail`
- `/internal/tasks/{task_id}/agent-state`
- `/internal/parser/*`
- `/internal/extractor/*`
- `/internal/validator/*`
- `/internal/report/*`

鉴权现状：

- 主 API 和 internal API 都依赖 `X-API-Key`。
- 默认 key 是 `dev-api-key`。
- 前端请求拦截器默认也使用 `dev-api-key`。
- CDM 服务和物理插件没有同等鉴权。

这适合本地 demo，不适合直接暴露到不可信网络。

## 16. Orchestrator 与 legacy pipeline

项目里存在三种执行形态：

| 形态 | 入口 | 当前状态 |
| --- | --- | --- |
| 默认 AgentRunner | `backend/app/agent/runner.py` | 当前主路径 |
| legacy pipeline | `backend/app/services/pipeline_service.py` | `ORCHESTRATION_MODE != agent` 时使用 |
| legacy LangGraph orchestrator | `backend/app/orchestrator/graph.py` | 保留，默认 agent 模式下主要由 `api.py` 轮询数据库转 SSE |

默认 agent 模式下：

- `GET /orchestrator/tasks/{task_id}/stream` 不直接执行 LangGraph。
- 它调用 `_stream_agent_state()`，每 0.5 秒从数据库读取任务、plan、tool_calls、artifacts。
- 根据状态合成 SSE 事件。

legacy LangGraph 路径仍可用，但存在风险：

- `state.extracted_fields` 类型标注为 list，但 extractor 当前返回 dict。
- `advise_node()` 将 dict 作为 `fields` 传给 validator，可能触发 422。
- internal mock API 的 envelope 与部分 client 调用方式并不完全一致。

因此生产或展示应明确使用默认 AgentRunner 路径。

## 17. 前端分析

前端路由：

| 路径 | 页面 |
| --- | --- |
| `/` | 跳转 `/submit` |
| `/submit` | `Chat` |
| `/monitor` | `TaskMonitor` |
| `/monitor/:taskId` | `TaskMonitor` |
| `/result/:taskId` | `TaskResult` |

实际主入口是 `Chat.tsx`，而不是 `TaskSubmit.tsx`。`TaskSubmit` 组件仍存在，但当前没有被路由引用。

用户主流程：

1. 在 `/submit` 输入文本或上传文件。
2. 前端创建任务。
3. 建立 EventSource 连接到 `/orchestrator/tasks/{taskId}/stream`。
4. 实时展示 plan、step、tool call。
5. done 后调用 `/api/v1/tasks/{taskId}/result` 拉取完整结果。
6. 在对话流中渲染 `ChatResultCard`。
7. 用户可跳转完整报告或运行日志。

结果页能力：

- 展示分析简报。
- 展示结构化字段。
- 展示处置建议、命中规则、物理校验。
- 展示证据映射。
- 展示运行日志、步骤耗时、token usage、tool calls、artifacts。
- 下载 Markdown、JSON、运行日志。

状态页能力：

- 查询任务 ID。
- 展示 StepTimeline。
- 展示 Agent plan 和 tool calls。
- 展示历史任务。
- 对 `manual_review` 任务提供确认生成报告按钮。

前端契约风险：

- `StepStatus` 类型只声明 `wait | running | completed | failed`，但后端 schema 允许 `skipped`。
- `TaskSubmit` 支持 URL 输入，但当前路由主入口 Chat 不提供 URL 模式。
- `MarkdownReport` 是轻量自定义 Markdown 渲染器，只支持项目生成的简单结构。

## 18. 报告生成与落盘

`backend/app/agent/report_builder.py` 负责最终报告。

报告结构：

- `task_id`
- `extracted_fields`
- `action_recommendation`
- `evidence_map`
- `summary`
- `report_markdown`
- `agent_trace_summary`
- `report_path`

落盘路径：

- `data/report/{task_id}.json`

Markdown 章节：

1. 事件概览。
2. 关键信息。
3. 风险与处置建议。
4. 证据映射。
5. Agent 执行摘要。

如果存在 `missing_info`，Runner 会重新生成 Markdown 并覆盖报告文件，在报告中加入“数据补充提示”。

一个细节风险：`TaskResultResponse.action_recommendation` 使用 Pydantic 的 `ActionRecommendation` 模型，该模型没有声明 `manual_review_required`、`manual_review_reason`、`cdm_validation`、`plugin_llm_usage` 等字段。FastAPI response model 可能会过滤这些额外字段，导致 API 返回与落盘 JSON 不完全一致。

## 19. 测试与样例材料

仓库有一组较有针对性的后端测试：

| 文件 | 覆盖重点 |
| --- | --- |
| `test_agent_recommendation.py` | 规则建议、插件状态中文化、TLE payload、物理冲突改写、文本解析 |
| `test_pdf_upload_flow.py` | PDF stored path 传递、文本输入字段抽取 |
| `test_sgp4_fixture.py` | TLE 解析正确性 |
| `test_external_service_startup.py` | env loader、插件依赖、物理一致性、插件兜底 |
| `test_config_simplification.py` | 统一 OpenAI-compatible 配置、API key、上传文件名安全 |
| `test_report_encoding.py` | UTF-8、中文 Markdown、物理冲突报告 |
| `test_frontend_chat_behavior.py` | Chat 不再使用 fake reply |
| `test_start_dev_script.py` | PowerShell 启动脚本行为 |

测试样例目录包含 1 到 6 号样例：

- 样例 1：PDF 端到端已完成记录。
- 样例 2：商业星座低风险 PDF。
- 样例 3：火箭末级与地观卫星 PDF。
- 样例 4：哈勃望远镜极高风险 PDF。
- 样例 5：GEO 废星与北斗交会 PDF。
- 样例 6：SGP4 物理校验文本样例，当前是期望结果文档。

测试覆盖优点：

- 对核心规则和 TLE/SGP4 关键风险有单测。
- 对“缺字段不触发人工复核”的当前策略有测试。
- 对“插件冲突应改写为数据冲突”有测试。
- 对报告 UTF-8 和中文内容有测试。
- 对启动脚本有静态行为测试。

测试覆盖缺口：

- 没有真实多服务端到端测试。
- 没有前端浏览器自动化测试。
- 没有真实 PDF + MinerU + cdm-app + 主后端 + 插件的集成测试。
- 没有数据库迁移/旧库升级测试。
- 没有并发任务和服务重启恢复测试。

## 20. 项目优势

1. 业务目标清晰  
   代码和文档都围绕“空间交会预警 CDM 到处置建议”展开，没有泛化成普通文档解析平台。

2. 中间表示统一  
   `cdm_clean` 连接 PDF 解析、文本解析、字段抽取、风险规则、物理插件和报告生成，降低了多通道输入的复杂度。

3. Agent 执行权收敛在后端  
   LLM 负责规划，后端负责执行和状态写入，这是适合比赛 demo 的稳健设计。

4. 可追溯性较好  
   Plan、tool calls、artifacts、step statuses、report JSON 都有持久化或可下载展示。

5. 对缺字段有产品化处理  
   不因字段不全阻塞任务，而是在结果和对话里提示补充，减少用户工作流中断。

6. SGP4 不是展示噱头  
   插件确实接入 sgp4，根据用户 TLE 递推并与 CDM 比对，冲突会影响最终结论。

7. 前端主体验完整  
   Chat 页面将提交、流式进度、结果卡和跳转入口合在一起，适合演示。

8. 本地启动脚本考虑了工程细节  
   包括 UTF-8、端口检查、子进程日志流、跳过服务、DryRun 和安全停止。

## 21. 主要风险与问题

### P0 级风险

1. URL 输入未形成真实闭环  
   后端 `Task` 支持 `input_url`，`TaskSubmit` 支持 URL，但默认主入口 Chat 不支持 URL，AgentTools 也没有实际 fetch URL。只提交 URL 时大概率落入 mock parser 或数据不足。

2. CDM `reference_frame` 契约不一致  
   文档中出现 RTN/RIN/RIC，前端和报告也没有限制，但 `external/cdm-app/validator.py` 当前只接受 RTN。使用 RIN/RIC 的真实 CDM 可能被校验失败。

3. API 返回字段可能被 response model 过滤  
   `action_recommendation` 中的 `cdm_validation`、`manual_review_required`、`plugin_llm_usage` 等运行时字段未在 `ActionRecommendation` schema 中声明。结果页和外部消费者拿到的 API 数据可能少于报告 JSON。

4. 生产持久化不足  
   主系统用 SQLite + JSON text，CDM 解析服务用内存任务表，没有迁移、锁、任务恢复和任务清理机制。

### P1 级风险

5. legacy LangGraph 路径与当前 internal API 契约存在偏差  
   如果把 `ORCHESTRATION_MODE` 切到非 agent，legacy path 可能因 extractor/validator payload 类型不匹配而异常。

6. 文档、样例和代码策略有历史偏差  
   部分测试记录仍描述“人工复核”或旧模型/旧规则输出，而当前代码将缺字段完成为 `data_insufficient`，将物理冲突完成为 `data_conflict_review`。

7. 默认安全配置仅适合本地  
   `dev-api-key` 默认写在前端，internal 和 external 边界没有严格区分，外部插件和 cdm-app 无鉴权。

8. 文件上传命名仍有覆盖风险  
   `_safe_upload_name()` 去掉路径片段，但同一任务内相同文件名会写到同一路径，后者覆盖前者。

9. 真实长文档抽取可能截断  
   主 Agent 文本 LLM 抽取只传前 6000 字符，cdm-app LLM 抽取只传前 4000 字符。关键信息在后文时可能漏抽。

10. `manual_review` 支持处于半保留状态  
    internal API、状态页和 approve 接口仍支持人工复核，但默认 Runner 不再主动进入该状态。需要明确这是保留能力还是历史遗留。

### P2 级风险

11. `TaskSubmit` 可能是未使用页面  
    当前 `/submit` 路由指向 Chat，传统提交页面没有入口，后续维护可能出现重复实现。

12. 前端类型与后端 schema 有小差异  
    前端 `StepStatus` 没有 `skipped`，后端允许 `skipped`。

13. 报告证据粒度仍偏粗  
    `cdm_clean` 映射出的 evidence 多为第 1 页第 0 段，文本为字段 key，而不是原文片段。它是可追溯框架，但证据质量还有提升空间。

14. CDM 服务失败后主系统可能降级过重  
    PDF 路径中，如果 cdm-app 返回解析失败，主系统缺少可用 PDF 本地解析 fallback，容易退到 internal mock/数据不足。

15. 并发与资源管理未充分验证  
    CDM 解析 ThreadPool、SQLite、SSE 轮询和多服务并发没有专门压力测试。

## 22. 建议后续改进顺序

### 第一优先级

1. 明确并修复 URL 输入  
   如果要支持 URL，应在 AgentTools 中加入 URL fetch/下载/解析路径；如果不支持，应从 UI 和 API 文档中降级说明。

2. 统一 CDM schema  
   明确 `reference_frame` 是否允许 RTN/RIN/RIC。若允许，应修复 validator；若不允许，应更新所有文档、测试样例和前端显示。

3. 补全 API response schema  
   将运行时会返回的 recommendation 字段加入 Pydantic schema，或将 `action_recommendation` 改为更宽的 `dict[str, Any]`。

4. 明确默认执行模式  
   将 README、方案文档、测试记录中的“AgentRunner 默认路径”和“legacy 路径”差异写清楚，避免误切模式。

### 第二优先级

5. 给 SQLite 加迁移体系  
   引入 Alembic，至少对 `tasks` 和 agent 审计表做版本化。

6. CDM 服务任务持久化  
   将 `TaskManager` 从内存迁到 SQLite/文件状态，避免服务重启丢任务。

7. 改进证据映射  
   从 cdm-app 返回原始文本位置或句子片段，让 evidence 不只是字段 key。

8. 将人工复核策略产品化  
   决定缺字段、低置信、物理冲突分别是“完成提示”“复核阻塞”还是“冲突结论”，并统一代码、文案、测试。

9. 清理或接入 `TaskSubmit`  
   如果 Chat 是唯一入口，删除或隐藏传统提交页；如果还需要 URL/高级配置，则给它增加路由入口。

### 第三优先级

10. 增加真实 E2E 验证  
    用小 PDF fixture 跑主后端、orchestrator、cdm-app、plugin、前端的完整链路。

11. 增加前端自动化测试  
    覆盖 Chat 提交、SSE 完成、结果卡渲染、报告页下载。

12. 增加并发和长耗时测试  
    覆盖多个任务同时解析、SSE 断线、插件超时、CDM 服务慢查询。

13. 增加部署隔离  
    为 external 服务加入鉴权、健康检查、超时、日志结构和 docker-compose。

## 23. 当前适用场景判断

适合：

- 比赛演示。
- 本机 demo。
- CDM 文本/PDF 样例分析。
- 展示 Agent 规划、工具调用、SSE 状态和报告输出。
- 验证 TLE/SGP4 与 CDM 数据冲突处理。

不建议直接用于：

- 多用户生产环境。
- 不可信网络暴露。
- 大规模并发任务。
- 需要严格任务恢复和审计合规的场景。
- 复杂远程 URL 文档抓取。

## 24. 分析中阅读的关键文件

项目说明与设计：

- `README.md`
- `DEPLOYMENT.md`
- `docs/方案设计.md`
- `docs/agent_orchestrator_refactor_plan.md`
- `backend/app/orchestrator/README.md`

后端核心：

- `backend/app/main.py`
- `backend/app/config.py`
- `backend/app/database.py`
- `backend/app/models/task.py`
- `backend/app/api/v1/tasks.py`
- `backend/app/api/internal/tasks.py`
- `backend/app/agent/runner.py`
- `backend/app/agent/planner.py`
- `backend/app/agent/tools.py`
- `backend/app/agent/tool_client.py`
- `backend/app/agent/report_builder.py`
- `backend/app/services/pipeline_service.py`
- `backend/app/orchestrator/api.py`
- `backend/app/orchestrator/graph.py`

外部服务：

- `external/cdm-app/main.py`
- `external/cdm-app/tasks.py`
- `external/cdm-app/extractor.py`
- `external/cdm-app/ext_llm.py`
- `external/cdm-app/mineru.py`
- `external/cdm-app/validator.py`
- `external/collision_agent_with_physics.py`
- `external/config_loader.py`

前端：

- `frontend/src/App.tsx`
- `frontend/src/router/index.tsx`
- `frontend/src/pages/Chat.tsx`
- `frontend/src/pages/TaskMonitor.tsx`
- `frontend/src/pages/TaskResult.tsx`
- `frontend/src/api/request.ts`
- `frontend/src/api/task.ts`
- `frontend/src/store/useTaskStore.ts`
- `frontend/src/components/ChatResultCard.tsx`
- `frontend/src/components/RiskGauge.tsx`
- `frontend/src/components/ActionCard.tsx`
- `frontend/src/components/MarkdownReport.tsx`
- `frontend/vite.config.ts`

测试与脚本：

- `backend/tests/`
- `scripts/start-dev.ps1`
- `测试样例及测试结果/`

## 25. 最终评价

该项目已经从“固定流程 pipeline”演进为“模型规划 + 后端工具调度 + 审计轨迹 + 实时前端”的 Agent 应用雏形。最有价值的部分是围绕空间碰撞预警业务建立了统一数据模型、规则处置、SGP4 物理校验和可视化报告，而不是只做通用聊天或文件上传。

短期内，最应修的是契约一致性和真实输入闭环：URL、reference_frame、response schema、legacy 模式说明。中期应补齐持久化、迁移、E2E 和安全边界。完成这些后，项目会从强 demo 形态更接近可长期维护的业务系统。
