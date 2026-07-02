# Orchestrator MVP（LangGraph）

> 历史 MVP 说明。当前主路径默认使用 `backend/app/agent/runner.py` 的 `AgentRunner`，并已接入 Skill Pack、Validation Harness 和 Evaluation Harness；本目录保留为 legacy LangGraph 编排参考。

这是碰撞预警业务里任务编排层的最小可用实现。用 LangGraph 把原先 `app/services/pipeline_service.py:54-186` 里硬编码的 for 循环换成**有状态图**，节点通过 HTTP 调后端 internal mock API，未来替换成远端子 agent 时只改 URL 不改图结构。本轮还接入了 **SSE 流式输出**，用来替代前端的 3 秒轮询。

**MVP 阶段老 pipeline 与 orchestrator 并存**：`pipeline_service.run_pipeline` 不动，继续响应 `POST /api/v1/tasks`；orchestrator 跑在独立端口，用同一份 mock API 验证编排能力。

---

## 架构

```
┌───────────────────────────────────────────────────┐
│  :9000  app.main:app      老 FastAPI              │
│   ├── /api/v1/tasks        前端原有入口           │
│   └── /internal/*          解析/抽取/建议/报告    │  ←─┐
└───────────────────────────────────────────────────┘    │ httpx
                                                         │
┌───────────────────────────────────────────────────┐    │
│  :8001  app.orchestrator.api:app  编排器 SSE      │    │
│                                                   │    │
│   POST /orchestrator/tasks/{id}/run  [二期]       │    │
│   GET  /orchestrator/tasks/{id}/stream  SSE  ─────┼────┘
│   GET  /orchestrator/tasks/{id}/state  读检查点   │
│                                                   │
│   LangGraph:                                      │
│     START → parse → extract → advise → generate   │
│                                                   │
│   Checkpointer: AsyncSqliteSaver                  │
│     data/orchestrator_checkpoint.db               │
└───────────────────────────────────────────────────┘
```

---

## 文件结构

| 文件 | 职责 |
|---|---|
| `state.py` | `PipelineState` TypedDict；`durations` 用 dict-merge reducer，`errors` 用 list-concat reducer |
| `client.py` | `httpx.AsyncClient` 封装 + 异常类（`UpstreamTimeout/HTTPError/BusinessError`）+ `FAIL_ONCE` 注入钩子 |
| `nodes.py` | 4 个异步节点，每个读 state 指定 key → 调 internal API → 写回 state + 累计 duration |
| `graph.py` | `build_graph()` 构图、`with_retry()` 装饰器做指数退避、`compiled_graph()` 异步上下文管理器挂 checkpointer |
| `api.py` | FastAPI app + `/stream` SSE 端点 + `/state` 读检查点 |
| `run.py` | CLI：`python -m app.orchestrator.run --task-id <uuid>` |
| `__init__.py` | 导出 `build_graph / compiled_graph / thread_config / PipelineState` |

---

## 怎么跑

### 0. 装依赖（已追加到 backend/requirements.txt）

```bash
cd backend && source .venv/bin/activate
pip install -r requirements.txt
```

新增依赖：
- `langgraph>=0.2.70,<0.3`
- `langgraph-checkpoint-sqlite>=2.0.1,<3`
- `httpx>=0.27,<0.29`
- `aiosqlite>=0.20,<0.21`（**注意**：0.22 移除了 `Connection.is_alive()`，与 checkpointer 不兼容）
- `sse-starlette>=2.1,<3`

### 1. 终端 A：启 backend（提供 internal mock API）

```bash
cd backend
uvicorn app.main:app --reload --reload-dir app --port 9000
```

### 2. 终端 B：启 orchestrator

```bash
cd backend
uvicorn app.orchestrator.api:app --reload --reload-dir app/orchestrator --port 8001
```

### 3. 三种触发方式

**CLI（最快验证）：**
```bash
python -m app.orchestrator.run --task-id demo-001
```

**SSE 流（前端/curl 订阅）：**
```bash
curl -N http://127.0.0.1:8001/orchestrator/tasks/demo-001/stream
```

**读检查点快照：**
```bash
curl http://127.0.0.1:8001/orchestrator/tasks/demo-001/state | python -m json.tool
```

---

## SSE 事件契约

前端只需订阅 `GET /orchestrator/tasks/{task_id}/stream`，按 `event` 类型分发：

| event | data 字段 | 时机 |
|---|---|---|
| `pipeline_started` | `task_id, max_attempts, nodes[]` | 图启动瞬间发一次 |
| `step_started` | `step` | 每个节点开始执行 |
| `step_completed` | `step, duration, retried` | 节点完成（含重试 0 次的情况） |
| `done` | `task_id, total_elapsed, report, durations, error_count` | 全部节点完成 |
| `error` | `step?, error, type` | 节点重试用尽，图终止 |

自带 15s 心跳（SSE 注释行 `:ping`），浏览器 `EventSource` 自动处理。

---

## 配置项（环境变量）

| 变量 | 默认 | 说明 |
|---|---|---|
| `INTERNAL_API_BASE_URL` | `http://127.0.0.1:9000` | orchestrator 节点调哪个 backend |
| `INTERNAL_API_TIMEOUT` | `10`（秒） | 单次 HTTP 超时 |
| `FAIL_ONCE` | `false` | 开启后每个节点首次调用强制抛 500，用于人肉验证重试路径 |

---

## 重试策略

- 节点级，指数退避：`initial=0.5s, backoff=2, max=8s`
- 最大尝试次数 = `Task.strategy_config.max_retries + 1`（构图时从 DB 一次性读入，无热更新）
- 只对 `Upstream*` 三类异常重试；`NodeFailed` 不重试，图直接终止
- 重试历史通过 `state.errors` 通道累积（每次失败追加一条 `{step, type, message, attempt}`）

---

## 为了 MVP 砍掉的东西（重要）

**这部分是和未来生产形态的 delta，后面补齐的顺序建议从上到下。**

1. **Internal API 当前无 request body**
   - 节点调用时我们仍传了 `{task_id, doc_id, fields, ...}` 的占位字典（见 `nodes.py` 里的 `json=` 参数），mock API 现在直接忽略
   - 等子 agent 团队把 request schema 定稿后，mock 和节点一起改到真正契约

2. **Orchestrator 不回写 `Task` 表**
   - 结果只进 `data/orchestrator_checkpoint.db` 的 LangGraph 检查点，不动 `Task.result / step_statuses / current_step`
   - 避免和老 `pipeline_service` 同时写 DB 造成脏状态
   - 二期接入生产时需要加一个"把 checkpoint 摘要同步回 Task 表"的 bridge

3. **ResultGenerator 节点不落盘**
   - 老 `ResultGeneratorStep` 会写 `data/report/{task_id}.json`（`app/pipeline/result_generator.py:33-36`）
   - MVP 节点只消费 `/internal/report/generate` 返回的 `report_path`，不自己写文件，避免双写
   - 落盘职责未来归远端 report agent 负责

4. **无条件边、无分支、无并行**
   - 纯线性 `START → parse → extract → advise → generate → END`
   - "高风险走人工复核"、"并行跑多类抽取"、"规则命中后跳过 LLM"等场景没做，图结构已支持，二期直接加 `add_conditional_edges` / fan-out

5. **SSE 断线重连不做状态回放**
   - 不解析 `Last-Event-ID`，重连会从头重新触发一次图执行（由于 `thread_id=task_id`，LangGraph 会从上次检查点恢复，**但客户端看到的事件是新一轮的**）
   - 完整的"断线续传已产生的事件"二期再做

6. **无 LLM 节点**
   - 4 个节点都是确定性 HTTP 调用
   - 未来要让"处置建议"节点接 LLM 只改 `advise_node`，图结构不用动

7. **不在 `app.main:app` 内合并路由**
   - orchestrator 跑独立端口，不改 `app/main.py`
   - 好处：和老 pipeline 零耦合、出问题独立回滚
   - 坏处：前端得知道两个 origin；生产合并时 `app.include_router(orchestrator_app.router, prefix="/orchestrator")` 一行搞定

8. **没写单元测试**
   - 靠 CLI + SSE 端到端冒烟验证
   - 二期补：节点级 mock httpx response 的单测 + 图级 happy path / retry / fail 三条 e2e

9. **checkpoint 无 TTL/清理机制**
   - 每次跑任务都写 6 条（START + 4 node + END）
   - 长期运行会涨，二期加定期清理或接 Postgres checkpointer

10. **并发保护弱**
    - 同一个 task_id 并发发起两次执行会触发 `database is locked`（已启 WAL 缓解，非根治）
    - 生产环境需要在 `/run` 入口加 task_id 级别的分布式锁

---

## 已经验证过的场景

| 场景 | 命令 | 预期 |
|---|---|---|
| 端到端 happy path | `python -m app.orchestrator.run --task-id demo-001` | 4 节点全 pass，output 含 `report.summary` |
| 重试路径 | `FAIL_ONCE=true python -m app.orchestrator.run --task-id demo-002` | 4 节点各失败 1 次 + retry 1 次后成功，`error_count=4` |
| SSE 事件序列 | `curl -N http://127.0.0.1:8001/orchestrator/tasks/demo-003/stream` | 按顺序收到 `pipeline_started → (step_started, step_completed) x4 → done` |
| 检查点持久化 | `sqlite3 data/orchestrator_checkpoint.db "SELECT thread_id, COUNT(*) FROM checkpoints GROUP BY thread_id;"` | 每个 task_id 6 条 |
| state 快照读取 | `curl http://127.0.0.1:8001/orchestrator/tasks/demo-001/state` | 返回完整 `parsed_document / extracted_fields / action_recommendation / report / durations` |

---

## 下一步建议

1. **契约对齐**：推动子 agent 团队走 MCP 或 OpenAPI 固化 request/response schema，删 `nodes.py` 里的 `# TODO` 占位字典
2. **回写 Task**：加 `checkpoint → Task` 桥，让现有前端 `GET /api/v1/tasks/{id}` 也能读到 orchestrator 结果
3. **首个条件分支**：根据 `action_recommendation.confidence < 0.7` 插入 `manual_review` 节点
4. **前端接入**：现有 `StatusMonitor` 页面把 `setInterval` 轮询换成 `EventSource`，事件直接 dispatch Zustand store
