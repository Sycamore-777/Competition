# Agent Orchestrator 改造技术方案

## 1. 背景与目标

当前系统已经具备任务创建、状态查询、固定 pipeline 执行、internal mock API、LangGraph MVP 编排和 SSE 推送能力。但现有执行链本质上仍是固定流程：

```text
document_parsing -> field_extraction -> action_advisory -> result_generation
```

比赛要求强调“模型自主规划并拆解任务”。因此本次改造目标不是推翻现有模块，而是在现有文档解析、字段抽取、处置建议、报告生成能力之上，引入一个主 Agent：

```text
任务上下文 -> LLM 规划 -> Tool 调用 -> 结果观察 -> 人工复核分支或最终报告
```

本方案固定以下口径：

- 主 Agent 注册 5 个业务 tool。
- 后端自建 9 个内部 API，支撑状态、计划、tool 调用轨迹、中间产物和最终结果持久化。
- 协作方只需要提供能力 API；主 Agent 不直接暴露系统状态写入接口。
- 保留人工复核分支，不再设计多智能体复核 tool。

## 2. 总体架构

```mermaid
flowchart TD
    A["前端/评测方"] --> B["外部 API: /api/v1/tasks"]
    B --> C["任务记录 Task"]
    C --> D["Agent Orchestrator"]
    D --> E["LLM Planner/Judge"]
    D --> F["Tool Registry"]
    F --> G["parse_document"]
    F --> H["extract_event_fields"]
    F --> I["recommend_action"]
    F --> J["generate_report"]
    F --> K["get_task_context"]
    G --> L["协作方文档解析 API"]
    H --> M["协作方字段抽取 API"]
    I --> N["协作方处置建议 API"]
    J --> O["本地报告组装服务"]
    D --> P["内部任务运行 API"]
    P --> Q["plan/tool_calls/artifacts/result"]
    D --> R["SSE: /orchestrator/tasks/{task_id}/stream"]
    R --> A
```

分层说明：

| 层级 | 职责 | 是否给 LLM 直接调用 |
|---|---|---|
| 外部 API 层 | 创建任务、查询状态、获取结果、人工复核提交 | 否 |
| Agent 编排层 | 调 LLM、生成计划、调工具、判断是否复核、完成任务 | 否，由代码驱动 |
| Tool 层 | 封装 5 个业务能力，供主 Agent 选择调用 | 是 |
| 协作方能力层 | 文档解析、字段抽取、处置建议 | 间接调用 |
| 本地报告层 | 复用现有结果页数据结构，生成结构化结果和 Markdown 简报 | 间接调用 |
| 内部状态层 | 保存计划、步骤、tool 调用、中间产物、失败、复核、最终结果 | 否 |

## 3. 主 Agent 的 5 个 Tool

### 3.1 Tool 清单

| Tool 名称 | 背后来源 | 用途 |
|---|---|---|
| `get_task_context` | 我们自己后端 | 获取任务类型、输入文件、URL、策略配置、历史状态 |
| `parse_document` | 协作方或本地 MinerU | 解析 PDF/Word/HTML/JSON，生成统一文档中间表示 |
| `extract_event_fields` | 协作方 | 抽取碰撞预警关键字段和证据位置 |
| `recommend_action` | 协作方 | 综合风险评估、规则校验、策略匹配，直接生成处置建议 |
| `generate_report` | 我们自己后端 | 复用现有结果页数据结构，组装结构化结果，并额外生成 Markdown 简报 |

不再单独注册以下 tool：

| 不注册项 | 原因 |
|---|---|
| `align_event_data` | 当前阶段不需要单独对齐工具，标准化可放入字段抽取或处置建议 API 内部 |
| `analyze_risk` | 与 `recommend_action` 合并，主 Agent 只需要拿最终处置建议 |
| `run_multi_agent_eval` | 复核采用人工复核分支，不设计模型复核 tool |
| `mark_manual_review` | 属于后端状态控制，不作为业务 tool 暴露给 LLM |

### 3.2 Tool 输入输出草案

#### get_task_context

输入：

```json
{
  "task_id": "string"
}
```

输出：

```json
{
  "task_id": "string",
  "task_type": "collision_analysis",
  "input_files": [
    {
      "original_name": "warning.pdf",
      "stored_path": "/data/raw/{task_id}/warning.pdf",
      "file_type": ".pdf",
      "size": 123456
    }
  ],
  "input_url": null,
  "strategy_config": {
    "auto_retry": true,
    "max_retries": 3,
    "timeout": 600,
    "precision": "standard"
  },
  "current_status": "pending"
}
```

#### parse_document

输入：

```json
{
  "task_id": "string",
  "files": [
    {
      "path": "/data/raw/{task_id}/warning.pdf",
      "type": ".pdf"
    }
  ],
  "options": {
    "keep_layout": true,
    "extract_tables": true,
    "extract_images": false
  }
}
```

输出：

```json
{
  "doc_id": "doc_xxx",
  "pages": 12,
  "parsed_document_ref": "doc_xxx",
  "summary": {
    "text_blocks": 128,
    "tables": 4
  },
  "warnings": []
}
```

#### extract_event_fields

输入：

```json
{
  "task_id": "string",
  "doc_id": "doc_xxx",
  "target_fields": [
    "primary_object",
    "secondary_object",
    "tca",
    "miss_distance",
    "collision_probability",
    "reference_frame",
    "covariance"
  ]
}
```

输出：

```json
{
  "fields": [
    {
      "name": "collision_probability",
      "value": 0.00012,
      "unit": "",
      "confidence": 0.91,
      "evidence": {
        "page": 3,
        "paragraph": 8,
        "text": "碰撞概率为 1.2e-4"
      }
    }
  ],
  "missing_fields": [],
  "overall_confidence": 0.87
}
```

#### recommend_action

输入：

```json
{
  "task_id": "string",
  "fields": [],
  "strategy_config": {
    "precision": "standard"
  },
  "task_constraints": {}
}
```

输出：

```json
{
  "recommendation_type": "avoidance_maneuver",
  "confidence": 0.82,
  "reasoning_summary": "碰撞概率超过阈值，且满足处置窗口要求",
  "matched_rules": [
    {
      "rule_id": "RISK-PROB-001",
      "rule_name": "碰撞概率阈值",
      "condition": "collision_probability >= 1e-4",
      "actual": "1.2e-4"
    }
  ],
  "manual_review_required": false,
  "manual_review_reason": null
}
```

#### generate_report

输入：

```json
{
  "task_id": "string",
  "extracted_fields": [],
  "action_recommendation": {},
  "evidence_map": [],
  "agent_trace": {
    "plan_id": "plan_xxx",
    "tool_call_ids": ["call_1", "call_2"]
  }
}
```

输出：

```json
{
  "report_path": "/data/report/{task_id}.json",
  "report_markdown": "## 空间碰撞预警处置分析简报\n\n...",
  "summary": {
    "result": "建议执行规避机动",
    "confidence": 0.82
  },
  "structured_result": {}
}
```

### 3.3 本地报告生成设计

`generate_report` 保留为主 Agent 的第 5 个 tool，但背后由我们自己实现，不再要求协作方提供 `POST /report/generate`。

第一阶段目标：

- 保留现有结果页结构化展示能力：抽取字段、处置建议、证据映射。
- 保留现有 `GET /api/v1/tasks/{task_id}/result` 返回结构。
- 在结果数据里新增 `report_markdown`，前端结果页增加一个“分析简报” tab，用 Markdown 渲染。
- 可继续落盘 JSON 报告到 `data/report/{task_id}.json`，用于下载和评测。

推荐 `TaskResult` 扩展：

```json
{
  "task_id": "string",
  "extracted_fields": [],
  "action_recommendation": {},
  "evidence_map": [],
  "report_path": "/data/report/{task_id}.json",
  "report_markdown": "## 空间碰撞预警处置分析简报\n\n...",
  "summary": {
    "title": "空间碰撞预警处置分析简报",
    "event_id": "EVT-xxx",
    "conclusion": "建议执行规避机动",
    "confidence": 0.82,
    "total_time_seconds": 8.5,
    "generated_at": "2026-05-19T21:00:00+08:00"
  },
  "agent_trace_summary": {
    "plan_id": "plan_xxx",
    "tool_call_count": 4,
    "manual_review": false
  }
}
```

Markdown 简报建议包含：

```markdown
## 空间碰撞预警处置分析简报

### 一、事件概览

### 二、关键字段

### 三、风险与处置建议

### 四、证据映射

### 五、Agent 执行摘要
```

前端改造：

| 文件 | 改造 |
|---|---|
| `frontend/src/types/task.ts` | `TaskResult` 增加 `report_markdown?: string` 和 `agent_trace_summary?` |
| `frontend/src/pages/TaskResult.tsx` | 在现有 tabs 中新增 `分析简报`，用 Markdown 组件渲染 |
| `frontend/package.json` | 如需 Markdown 渲染，增加 `react-markdown`；也可先用受控的简易 Markdown 渲染器 |

后端改造：

| 文件 | 改造 |
|---|---|
| `backend/app/agent/tools.py` | `generate_report` 调本地报告组装函数，不再调协作方 API |
| `backend/app/pipeline/result_generator.py` | 可抽出公共报告组装函数供 legacy pipeline 和 agent 共用 |
| `backend/app/schemas/task.py` | `TaskResultResponse` 增加 `report_markdown`、`agent_trace_summary` 可选字段 |
| `backend/app/api/v1/tasks.py` | `get_task_result` 返回新增字段 |

## 4. 协作方 API 对齐

协作方只需要提供业务能力 API。我们后端用 tool adapter 包装这些 API，主 Agent 不直接感知 HTTP 路径。

| 名称 | 路径 & 方式 | 用途 |
|---|---|---|
| 文档解析 | `POST /parser/parse` | 提交原始文件或文件地址，生成文档中间表示，返回 `doc_id` 或解析结果 |
| 获取解析结果 | `GET /parser/{doc_id}` | 根据 `doc_id` 获取完整解析产物，包括文本、页码、段落、表格、版面信息 |
| 字段抽取 | `POST /extractor/event` | 从解析产物中抽取碰撞预警关键字段，如目标编号、TCA、最小距离、碰撞概率等 |
| 处置建议 | `POST /validator/action` | 基于抽取字段、任务约束和策略配置，完成风险判断、规则校验、策略匹配，并输出处置建议 |

报告生成由我们自己实现，因此不需要协作方提供 `POST /report/generate`。如果后续协作方提供更强的报告渲染服务，可以作为可选增强，不进入第一阶段关键路径。

统一输入 envelope：

```json
{
  "task_id": "string",
  "log_id": "string",
  "input": {}
}
```

字段说明：

| 字段 | 说明 |
|---|---|
| `task_id` | 单次任务唯一标识 ID |
| `log_id` | 本次接口调用日志 ID，用于串联调用日志和排障 |
| `input` | 接口实际参数，JSON map |

统一输出 envelope：

```json
{
  "code": 200,
  "message": "success",
  "data": {},
  "retryable": false
}
```

字段说明：

| 字段 | 说明 |
|---|---|
| `code` | HTTP 响应码或业务响应码，成功为 `200` |
| `message` | 响应消息；错误时放错误摘要或错误日志信息 |
| `data` | 接口实际响应，JSON map |
| `retryable` | 接口调用失败时是否可以重试 |

需要与协作方明确：

| 对齐项 | 说明 |
|---|---|
| 鉴权 | API Key、Bearer Token、内网白名单或无鉴权 |
| 文件传递方式 | 本地路径、HTTP URL、对象存储 key、multipart 上传 |
| 同步/异步 | 解析类接口可能较慢，需要确认是否直接返回结果 |
| 超时 | 文档解析建议独立长超时，其他接口可短超时 |
| 错误码 | 参数错误、文件不可读、解析失败、模型失败、业务缺字段 |
| 幂等 | 同一 `task_id` 重试是否覆盖旧结果 |
| Schema | 提供 OpenAPI 或 JSON Schema，便于自动校验 |

## 5. 我们自己的 9 个内部 API

这 9 个 API 用来支撑主 Agent 运行。它们不是业务 tool，不建议暴露给 LLM 直接调用。

| 名称 | 路径 & 方式 | 用途 |
|---|---|---|
| 获取任务上下文 | `GET /internal/tasks/{task_id}/context` | 给 `get_task_context` tool 使用，读取任务类型、文件路径、输入 URL、策略配置、历史状态 |
| 保存 Agent 执行计划 | `POST /internal/tasks/{task_id}/plan` | 保存 LLM 生成的任务拆解计划，便于展示模型自主规划 |
| 更新步骤状态 | `POST /internal/tasks/{task_id}/steps/{step_name}` | 编排层回写步骤状态，如 `running / completed / failed / skipped` |
| 记录 Tool 调用 | `POST /internal/tasks/{task_id}/tool-calls` | 记录每次 tool 调用的名称、入参摘要、出参摘要、耗时、是否成功 |
| 标记人工复核 | `POST /internal/tasks/{task_id}/manual-review` | 字段缺失、置信度不足、规则冲突时，把任务置为 `manual_review` |
| 保存中间结果 | `POST /internal/tasks/{task_id}/artifacts` | 保存解析结果、抽取字段、处置建议、报告草稿等中间产物引用 |
| 完成任务并回写结果 | `POST /internal/tasks/{task_id}/finalize` | 将最终结构化结果、报告路径、摘要写入 `Task.result`，任务置为 `completed` |
| 标记任务失败 | `POST /internal/tasks/{task_id}/fail` | 不可恢复异常时写入错误信息，任务置为 `failed` |
| 获取 Agent 状态快照 | `GET /internal/tasks/{task_id}/agent-state` | 查看 plan、tool 调用轨迹、中间结果、错误记录，便于调试和演示 |

### 5.1 保存 Agent 执行计划

`POST /internal/tasks/{task_id}/plan`

请求：

```json
{
  "plan_id": "plan_xxx",
  "model": "string",
  "goal": "完成碰撞预警文档解析并生成处置建议",
  "steps": [
    {
      "step_name": "document_parsing",
      "tool": "parse_document",
      "description": "解析输入文档"
    }
  ],
  "raw_plan": {},
  "created_at": "2026-05-19T21:00:00+08:00"
}
```

响应：

```json
{
  "code": 200,
  "message": "success",
  "data": {
    "plan_id": "plan_xxx"
  }
}
```

注意：只保存 plan 和摘要，不保存完整模型思维链。

### 5.2 更新步骤状态

`POST /internal/tasks/{task_id}/steps/{step_name}`

请求：

```json
{
  "status": "running",
  "started_at": "2026-05-19T21:00:00+08:00",
  "finished_at": null,
  "duration": null,
  "error": null,
  "metadata": {
    "tool": "parse_document"
  }
}
```

允许的 `step_name` 建议：

| step_name | 说明 |
|---|---|
| `planning` | LLM 生成计划 |
| `document_parsing` | 文档解析 |
| `field_extraction` | 字段抽取 |
| `action_advisory` | 处置建议 |
| `report_generation` | 报告生成 |
| `manual_review` | 人工复核 |
| `finalization` | 结果回写 |

### 5.3 记录 Tool 调用

`POST /internal/tasks/{task_id}/tool-calls`

请求：

```json
{
  "tool_call_id": "call_xxx",
  "plan_id": "plan_xxx",
  "tool_name": "extract_event_fields",
  "step_name": "field_extraction",
  "input_summary": {
    "doc_id": "doc_xxx"
  },
  "output_summary": {
    "field_count": 12,
    "missing_fields": [],
    "overall_confidence": 0.87
  },
  "status": "completed",
  "duration": 1.24,
  "error": null
}
```

记录原则：

- 入参和出参只保存摘要，避免把大文档全文塞进数据库。
- 大对象通过 `artifacts` 存引用。
- 错误也要记录，便于展示重试和失败原因。

### 5.4 标记人工复核

`POST /internal/tasks/{task_id}/manual-review`

请求：

```json
{
  "reason": "字段抽取置信度不足",
  "detail": {
    "missing_fields": ["collision_probability"],
    "overall_confidence": 0.52
  },
  "suggested_action": "请人工确认碰撞概率和最近距离字段"
}
```

触发条件建议：

| 条件 | 动作 |
|---|---|
| 缺失关键字段 | 进入人工复核 |
| 字段抽取整体置信度低于阈值 | 进入人工复核 |
| `recommend_action.manual_review_required = true` | 进入人工复核 |
| tool 连续重试失败 | 进入失败或人工复核，按错误类型决定 |

### 5.5 保存中间结果

`POST /internal/tasks/{task_id}/artifacts`

请求：

```json
{
  "artifact_type": "parsed_document",
  "name": "MinerU parsed document",
  "ref": "doc_xxx",
  "storage_path": "/data/parsed/{task_id}/doc.json",
  "summary": {
    "pages": 12,
    "tables": 4
  }
}
```

建议的 `artifact_type`：

| artifact_type | 说明 |
|---|---|
| `raw_input` | 原始输入 |
| `parsed_document` | 文档解析产物 |
| `extracted_fields` | 字段抽取结果 |
| `action_recommendation` | 处置建议 |
| `report` | 最终报告 |
| `agent_trace` | Agent 运行轨迹摘要 |

### 5.6 完成任务并回写结果

`POST /internal/tasks/{task_id}/finalize`

请求：

```json
{
  "result": {
    "extracted_fields": [],
    "action_recommendation": {},
    "evidence_map": [],
    "report_path": "/data/report/{task_id}.json",
    "summary": {}
  },
  "agent_trace_summary": {
    "plan_id": "plan_xxx",
    "tool_call_count": 4,
    "manual_review": false
  }
}
```

动作：

- `Task.status = completed`
- `Task.current_step = null`
- `Task.result = result`
- `step_statuses.finalization = completed`

### 5.7 获取 Agent 状态快照

`GET /internal/tasks/{task_id}/agent-state`

响应：

```json
{
  "task_id": "string",
  "status": "running",
  "plan": {},
  "steps": {},
  "tool_calls": [],
  "artifacts": [],
  "errors": [],
  "manual_review": null,
  "checkpoint": {}
}
```

用途：

- 前端调试页。
- 比赛展示 Agent 规划过程。
- 后端排查任务执行异常。

## 6. 外部 API 与 Orchestrator API

外部 API 继续保留现有接口：

| 名称 | 路径 & 方式 | 用途 |
|---|---|---|
| 创建任务 | `POST /api/v1/tasks` | 上传文件、URL、任务类型、策略配置，返回 `task_id` |
| 查询任务列表 | `GET /api/v1/tasks` | 查询历史任务 |
| 查询任务状态 | `GET /api/v1/tasks/{task_id}` | 查询当前状态、当前步骤、错误、人工复核状态 |
| 获取任务结果 | `GET /api/v1/tasks/{task_id}/result` | 获取结构化结果、处置建议、证据映射、报告路径 |
| 重试任务 | `POST /api/v1/tasks/{task_id}/retry` | 失败或人工复核后重新执行 |

Orchestrator API 建议保留：

| 名称 | 路径 & 方式 | 用途 |
|---|---|---|
| 启动 Agent 编排 | `POST /orchestrator/tasks/{task_id}/run` | 显式启动主 Agent 执行 |
| 订阅执行进度 | `GET /orchestrator/tasks/{task_id}/stream` | SSE 推送规划、步骤、tool 调用、人工复核、完成、失败事件 |
| 查询编排状态 | `GET /orchestrator/tasks/{task_id}/state` | 查看 LangGraph checkpoint 或 Agent state |

建议将 `POST /api/v1/tasks` 的执行方式从直接 `BackgroundTasks.add_task(run_pipeline, task.id)` 切到 Agent runner。开发阶段可以通过配置开关兼容旧 pipeline：

| 配置项 | 默认 | 说明 |
|---|---|---|
| `ORCHESTRATION_MODE` | `agent` | `legacy` 使用旧 pipeline，`agent` 使用主 Agent |
| `LLM_PROVIDER` | `doubao` | LLM 供应商，豆包通过 OpenAI SDK 兼容接口接入 |
| `LLM_BASE_URL` | `https://ark.cn-beijing.volces.com/api/v3` | 豆包/火山方舟 OpenAI 兼容接口地址 |
| `LLM_API_KEY_ENV` | `ARK_API_KEY` | 从该环境变量读取 API Key |
| `LLM_MODEL` | 待定 | 主 Agent 使用模型，例如火山方舟 endpoint id |
| `LLM_API_STYLE` | `responses` | 第一阶段使用 OpenAI SDK `client.responses.create()` |
| `COLLAB_API_BASE_URL` | `http://127.0.0.1:8000/internal` | 协作方或 mock API 地址 |

## 7. Agent 执行流程

### 7.0 LLM 接入方式

主 Agent 模型计划使用豆包/火山方舟。由于其示例兼容 OpenAI SDK，并使用 `client.responses.create()`，第一阶段后端按 Responses API 封装：

```python
from openai import OpenAI

client = OpenAI(
    base_url="https://ark.cn-beijing.volces.com/api/v3",
    api_key=os.getenv("ARK_API_KEY"),
)

response = client.responses.create(
    model=os.getenv("LLM_MODEL"),
    input=[
        {
            "role": "system",
            "content": [
                {
                    "type": "input_text",
                    "text": "你是碰撞预警文档解析与处置编排主 Agent。"
                }
            ],
        },
        {
            "role": "user",
            "content": [
                {
                    "type": "input_text",
                    "text": "请为指定任务生成结构化执行计划。"
                }
            ],
        },
    ],
)
```

第一阶段不依赖模型原生 function calling。推荐采用“JSON plan 模式”：

```text
LLM 生成结构化 plan
        ↓
后端校验 plan 中 tool 名称和步骤合法性
        ↓
AgentRunner 按 plan 调用 5 个 tool
        ↓
后端记录 tool_calls、artifacts、step_statuses
        ↓
必要时把工具结果摘要反馈给 LLM 做完成判断或报告摘要
```

这样做的好处：

- 不依赖豆包对 OpenAI Responses API tool calling 的完整兼容程度。
- 执行权掌握在后端，状态写入、重试和人工复核更可控。
- 前端仍可真实展示“模型生成计划，Agent 按计划调度工具”的过程。

后续如果验证豆包原生 tool calling 稳定，再升级为模型直接输出 tool call；但第一版不把它作为关键路径。

### 7.1 Happy Path

```mermaid
sequenceDiagram
    participant UI as 前端/评测方
    participant API as FastAPI
    participant ORC as Agent Orchestrator
    participant LLM as LLM
    participant TOOL as Tool Adapter
    participant COL as 协作方 API

    UI->>API: POST /api/v1/tasks
    API->>API: 保存文件与 Task
    API->>ORC: 启动任务
    ORC->>TOOL: get_task_context
    ORC->>LLM: 生成执行计划
    ORC->>API: 保存 plan
    ORC->>TOOL: parse_document
    TOOL->>COL: POST /parser/parse
    ORC->>API: 记录 tool_call + artifact
    ORC->>TOOL: extract_event_fields
    TOOL->>COL: POST /extractor/event
    ORC->>TOOL: recommend_action
    TOOL->>COL: POST /validator/action
    ORC->>TOOL: generate_report
    TOOL->>API: 本地组装结构化结果与 Markdown 简报
    ORC->>API: finalize
    UI->>API: GET /api/v1/tasks/{task_id}/result
```

### 7.2 人工复核分支

```text
extract_event_fields 缺失关键字段
或 overall_confidence < 阈值
或 recommend_action.manual_review_required = true
        ↓
POST /internal/tasks/{task_id}/manual-review
        ↓
Task.status = manual_review
        ↓
SSE 推送 manual_review_required
        ↓
前端展示人工复核入口
```

### 7.3 失败分支

```text
tool 调用失败
        ↓
按 strategy_config.max_retries 重试
        ↓
仍失败
        ↓
如果错误可人工修正：manual_review
否则：fail
```

## 8. SSE 事件设计

在现有 `pipeline_started / step_started / step_completed / done / error` 基础上，建议扩展为：

| event | data | 说明 |
|---|---|---|
| `agent_started` | `task_id, model` | Agent 开始运行 |
| `plan_created` | `plan_id, steps[]` | LLM 已生成计划 |
| `step_started` | `step, tool?` | 步骤开始 |
| `tool_call_started` | `tool_call_id, tool_name, step` | tool 调用开始 |
| `tool_call_completed` | `tool_call_id, tool_name, duration, output_summary` | tool 调用完成 |
| `tool_call_failed` | `tool_call_id, tool_name, error, retryable` | tool 调用失败 |
| `artifact_saved` | `artifact_type, ref, summary` | 保存中间产物 |
| `manual_review_required` | `reason, detail` | 进入人工复核 |
| `done` | `task_id, report_path, summary` | 任务完成 |
| `error` | `step?, error, type` | 任务失败 |

前端状态页可以继续用 `GET /api/v1/tasks/{task_id}` 兜底轮询；聊天页或监控页优先消费 SSE。

### 8.1 前端展示口径

前端可以把执行过程展示成“Agent 正在进行工具调用”，但展示文案要与第一阶段实现保持一致：模型负责规划，后端运行时负责执行工具。

推荐文案：

| 场景 | 推荐展示 |
|---|---|
| Agent 启动 | `主 Agent 已启动，正在分析任务上下文` |
| 计划生成 | `模型已生成执行计划` |
| tool 开始 | `Agent 正在调用工具：parse_document` |
| tool 完成 | `工具调用完成：parse_document，解析 12 页，提取 4 个表格` |
| 结果观察 | `Agent 已观察工具结果，继续执行下一步` |
| 人工复核 | `字段缺失或置信度不足，已进入人工复核` |
| 完成 | `任务完成，报告已生成` |

推荐对外表述：

```text
主 Agent 由模型生成执行计划，后端运行时根据计划调度工具，并将工具结果反馈给模型进行后续判断。
```

避免在第一阶段使用以下表述：

```text
模型原生 function calling
模型直接调用后端 API
模型自行写入任务状态
```

除非后续确实接入并验证了豆包 Responses API 的原生 tool calling，否则不要把 UI 文案写成“模型直接调用工具”。更稳妥的产品表达是“模型规划调用工具”或“Agent 调度工具”。

## 9. 数据模型改造建议

当前 `tasks` 表包含 `step_statuses`、`result`、`error_message` 等字段，可以支撑基本状态。但为了保存 Agent 轨迹，建议新增独立表，避免把所有内容塞进 `Task.result`。

### 9.1 agent_plans

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | plan_id |
| `task_id` | string | 任务 ID |
| `model` | string | 使用模型 |
| `goal` | text | 任务目标 |
| `steps_json` | text/json | 计划步骤 |
| `raw_plan_json` | text/json | 原始计划结构，不保存完整思维链 |
| `created_at` | datetime | 创建时间 |

### 9.2 agent_tool_calls

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | tool_call_id |
| `task_id` | string | 任务 ID |
| `plan_id` | string | 计划 ID |
| `tool_name` | string | tool 名称 |
| `step_name` | string | 步骤名称 |
| `input_summary_json` | text/json | 输入摘要 |
| `output_summary_json` | text/json | 输出摘要 |
| `status` | string | running/completed/failed |
| `duration` | float | 耗时 |
| `error` | text | 错误信息 |
| `created_at` | datetime | 创建时间 |
| `finished_at` | datetime | 完成时间 |

### 9.3 task_artifacts

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | artifact ID |
| `task_id` | string | 任务 ID |
| `artifact_type` | string | parsed_document/extracted_fields/report 等 |
| `name` | string | 名称 |
| `ref` | string | 外部引用，如 doc_id |
| `storage_path` | string | 本地路径或对象存储 key |
| `summary_json` | text/json | 摘要 |
| `created_at` | datetime | 创建时间 |

### 9.4 manual_review_records

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | string | 记录 ID |
| `task_id` | string | 任务 ID |
| `reason` | text | 复核原因 |
| `detail_json` | text/json | 缺失字段、低置信度、冲突详情 |
| `status` | string | pending/resolved/rejected |
| `resolution_json` | text/json | 人工处理结果 |
| `created_at` | datetime | 创建时间 |
| `resolved_at` | datetime | 完成时间 |

MVP 可以先不建四张表，直接把 `plan/tool_calls/artifacts` 存 JSON 文件或 `Task.result` 的扩展字段；但建议尽早建表，后续展示和调试会轻很多。

## 10. 代码改造点

### 10.1 新增 Agent 包

建议新增：

```text
backend/app/agent/
├── __init__.py
├── runner.py          # 主 Agent 执行入口
├── planner.py         # LLM plan 生成与结构化解析
├── tools.py           # 5 个 tool 的注册与适配
├── tool_client.py     # 调协作方 API 的 httpx 封装，供解析/抽取/建议工具使用
├── report_builder.py  # 本地报告组装，输出结构化结果和 Markdown 简报
├── prompts.py         # system prompt 和规划 prompt
├── schemas.py         # Agent plan/tool/result Pydantic schema
└── policy.py          # 人工复核阈值、重试策略、步骤映射
```

### 10.2 新增内部任务 API

建议新增：

```text
backend/app/api/internal/tasks.py
```

包含 9 个内部 API：

```text
GET  /internal/tasks/{task_id}/context
POST /internal/tasks/{task_id}/plan
POST /internal/tasks/{task_id}/steps/{step_name}
POST /internal/tasks/{task_id}/tool-calls
POST /internal/tasks/{task_id}/manual-review
POST /internal/tasks/{task_id}/artifacts
POST /internal/tasks/{task_id}/finalize
POST /internal/tasks/{task_id}/fail
GET  /internal/tasks/{task_id}/agent-state
```

并在 `backend/app/main.py` 里 include router。

### 10.3 改造 Orchestrator

现状：

```text
build_graph():
  START -> document_parsing -> field_extraction -> action_advisory -> result_generation -> END
```

建议目标：

```text
START
  -> load_context
  -> create_plan
  -> execute_tools
  -> evaluate_completion
  -> manual_review 或 finalize
  -> END
```

可以分两步做：

| 阶段 | 做法 |
|---|---|
| 第一阶段 | 不大改 LangGraph，先在 `AgentRunner` 内部顺序执行 5 个 tool，但保存 LLM plan 和 tool_calls |
| 第二阶段 | 将 `create_plan / execute_tool / judge / finalize` 变成 LangGraph 节点，支持 replan 和 checkpoint |

第一阶段更适合快速落地比赛 demo。

### 10.4 改造任务创建入口

当前 `POST /api/v1/tasks` 创建任务后直接：

```python
background_tasks.add_task(run_pipeline, task.id)
```

目标：

```python
if settings.ORCHESTRATION_MODE == "agent":
    background_tasks.add_task(run_agent_task, task.id)
else:
    background_tasks.add_task(run_pipeline, task.id)
```

这样可以保留旧 pipeline 作为回滚路径。

### 10.5 改造前端状态展示

前端无需一次性大改。建议：

| 页面 | 改造 |
|---|---|
| `TaskMonitor` | 展示 plan、tool calls、manual_review 状态 |
| `Chat` | 已有 SSE，可扩展消费 `plan_created/tool_call_*` |
| `TaskResult` | 保留现有字段/建议/证据 tabs，新增 Markdown `分析简报` tab，并展示 `agent_trace_summary` |

## 11. LLM 规划策略

主 Agent 的规划不需要开放任意工具调用路径。建议用结构化输出，限制它只能从 5 个 tool 中选择。

第一阶段采用 Responses API 的文本/结构化输出能力，不使用原生 function calling。LLM 只负责生成 plan 和必要的结果观察摘要；真正的 tool 执行由 `AgentRunner` 在后端完成。

### 11.1 System Prompt 要点

应明确：

- 你是碰撞预警文档解析与处置编排主 Agent。
- 你只能调用注册工具，不允许伪造工具结果。
- 必须先获取任务上下文。
- 对文档任务通常需要解析、抽取、建议、报告。
- 如关键字段缺失、置信度不足或建议工具要求人工复核，必须进入人工复核，不得强行生成结论。
- 输出 plan 和 decision summary，不输出完整思维链。

### 11.2 计划结构

```json
{
  "goal": "完成碰撞预警文档解析并生成处置建议",
  "steps": [
    {
      "step_name": "document_parsing",
      "tool": "parse_document",
      "description": "解析输入文档",
      "required": true
    }
  ],
  "manual_review_policy": {
    "missing_key_fields": true,
    "min_field_confidence": 0.7,
    "min_action_confidence": 0.7
  }
}
```

### 11.3 可解释性记录

记录：

| 记录项 | 是否保存 |
|---|---|
| 结构化 plan | 保存 |
| tool 调用入参摘要 | 保存 |
| tool 调用出参摘要 | 保存 |
| 人工复核触发原因 | 保存 |
| 最终决策摘要 | 保存 |
| 完整 Chain of Thought | 不保存 |

## 12. 重试与人工复核策略

### 12.1 Tool 重试

| 错误类型 | 处理 |
|---|---|
| HTTP timeout | 可重试 |
| 5xx | 可重试 |
| 429 | 退避重试 |
| 4xx 参数错误 | 不重试，fail |
| 业务字段缺失 | 不一定 fail，进入人工复核 |
| 低置信度 | 进入人工复核 |

### 12.2 人工复核阈值

建议默认：

| 阈值 | 默认值 |
|---|---|
| 字段抽取整体置信度 | `< 0.7` 进入人工复核 |
| 处置建议置信度 | `< 0.7` 进入人工复核 |
| 缺失关键字段 | 进入人工复核 |
| 协作方返回 `manual_review_required=true` | 进入人工复核 |

关键字段建议：

```text
primary_object
secondary_object
tca
miss_distance
collision_probability
```

## 13. 分阶段实施计划

### P0: 文档与配置

产出：

- 本技术方案。
- `.env.example` 增加 Agent/LLM/协作方 API 配置项。
- 明确 5 个 tool 与 9 个内部 API 的 schema。
- 明确报告生成由我们自己实现，结果页保留并新增 Markdown 简报。

验收：

- 前后端和协作方都按同一接口表沟通。

### P1: 内部 API 与状态持久化

产出：

- `backend/app/api/internal/tasks.py`
- plan、tool_calls、artifacts、manual_review 的存储结构。
- `GET /internal/tasks/{task_id}/agent-state`

验收：

- 能通过 HTTP 写入 plan、tool call、artifact。
- `agent-state` 能返回完整轨迹。

### P2: Tool Adapter

产出：

- `backend/app/agent/tools.py`
- `backend/app/agent/tool_client.py`
- `backend/app/agent/report_builder.py`
- 解析、抽取、建议 3 个 tool 调用协作方或 mock API；`generate_report` 调本地报告组装函数。

验收：

- 不接 LLM 时，可以用固定 plan 调完 5 个 tool。
- tool call 记录完整。
- `GET /api/v1/tasks/{task_id}/result` 返回 `report_markdown`。

### P3: LLM Planner 接入

产出：

- `planner.py`
- `prompts.py`
- 结构化 plan 输出与校验。

验收：

- 主 Agent 能生成 plan。
- plan 被保存。
- plan 中 tool 名称被限制在白名单内。

### P4: Agent Runner 替换旧 pipeline

产出：

- `run_agent_task(task_id)`
- `POST /orchestrator/tasks/{task_id}/run`
- `GET /orchestrator/tasks/{task_id}/stream` 扩展 Agent 事件。
- `POST /api/v1/tasks` 可按配置启动 Agent runner。

验收：

- 创建任务后能走 Agent 流程。
- 前端能看到步骤状态。
- 结果能回写 `Task.result`。

### P5: 人工复核与前端展示

产出：

- 人工复核状态与接口。
- 前端展示人工复核原因、plan、tool calls。
- 结果页新增 `分析简报` tab，渲染 `report_markdown`。

验收：

- 缺字段或低置信度时任务进入 `manual_review`。
- 正常任务最终进入 `completed`。

## 14. 验收标准

### 功能验收

| 场景 | 预期 |
|---|---|
| 正常文档 | 生成 plan，调用解析、抽取、建议 3 个协作方 tool 和本地 `generate_report` tool，生成结构化结果与 Markdown 简报并完成任务 |
| 字段缺失 | 保存 plan 和已完成 tool calls，进入人工复核 |
| 处置建议低置信度 | 进入人工复核 |
| 协作方 API 临时失败 | 按策略重试，记录失败尝试 |
| 协作方 API 永久失败 | 任务 failed 或 manual_review |
| 查询 agent-state | 返回 plan、tool_calls、artifacts、errors |

### 展示验收

比赛展示时至少能展示：

- LLM 生成的结构化执行计划。
- 每个 tool 的调用记录。
- 每个步骤的耗时和状态。
- 最终处置建议。
- 人工复核触发条件。
- 报告和证据映射。

## 15. 当前仓库落点

现有代码与目标能力的对应关系：

| 现有文件/接口 | 当前职责 | 改造后角色 |
|---|---|---|
| `backend/app/services/pipeline_service.py` | 固定四步 pipeline | 保留为 legacy fallback |
| `backend/app/orchestrator/graph.py` | 固定 LangGraph 节点 | 后续改为 Agent 图或由 AgentRunner 替代 |
| `backend/app/orchestrator/nodes.py` | 调 internal mock API | 逻辑迁移到 `agent/tools.py` |
| `backend/app/orchestrator/api.py` | SSE 和 state | 增加 `/run`，扩展 Agent SSE |
| `backend/app/api/internal/parser.py` | mock 文档解析 | 作为 `parse_document` 后端 mock |
| `backend/app/api/internal/extractor.py` | mock 字段抽取 | 作为 `extract_event_fields` 后端 mock |
| `backend/app/api/internal/validator.py` | mock 处置建议 | 作为 `recommend_action` 后端 mock |
| `backend/app/api/internal/report.py` | mock 报告生成 | 可废弃，或迁移为本地 `report_builder` 的调试入口 |
| `backend/app/pipeline/result_generator.py` | legacy 报告落盘 | 抽出公共报告组装逻辑，供 legacy pipeline 和 Agent 共用 |
| `frontend/src/pages/Chat.tsx` | 已接 orchestrator SSE | 扩展事件类型 |
| `frontend/src/pages/TaskMonitor.tsx` | 轮询任务状态 | 增加 plan/tool_calls 展示 |
| `frontend/src/pages/TaskResult.tsx` | 现有结果页 | 保留字段/建议/证据展示，新增 Markdown 简报 tab |

## 16. 推荐落地顺序

建议优先按下面顺序改，降低风险：

1. 新增内部 API 和存储，不碰现有 pipeline。
2. 新增 tool adapter，用现有 mock API 跑通解析、抽取、建议 3 个 tool，并用本地 builder 跑通 `generate_report`。
3. 新增不接 LLM 的固定 plan AgentRunner，验证状态记录、SSE、finalize。
4. 接入豆包 Responses API 的 LLM planner，只让它产出结构化 plan。
5. 允许 Agent 根据 tool 结果触发人工复核。
6. 将 `POST /api/v1/tasks` 默认切到 agent 模式。
7. 前端补展示 plan、tool calls、manual review。

这样即使 LLM 接入晚，也能先证明工具层、状态层和执行链都可用。
