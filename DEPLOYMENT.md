# 部署说明

本文档说明当前项目的本机部署方式，包括依赖安装、模型下载、环境变量配置和启动命令。

当前系统由 4 个后端服务和 1 个前端组成：

| 服务 | 端口 | 作用 |
|------|------|------|
| 主后端 | `8000` | 任务创建、状态查询、结果查询、内部工具接口 |
| Agent 编排服务 | `8001` | 主 Agent 规划、步骤状态推送、运行日志 |
| CDM 解析服务 | `8002` | PDF 上传、CDM 字段抽取、CDM 校验 |
| 处置建议插件 | `8003` | 碰撞处置建议生成 |
| 前端 | `5173` | Web 页面 |

## 1. 环境要求

- Python `3.11+`
- Node.js `18+`
- pnpm 或 npm
- Git
- 可访问大模型 API
- 可访问 Hugging Face 下载 CDM/MinerU 模型

CDM 解析服务依赖 MinerU/PDF 解析能力，模型目录约 `2GB+`，首次部署需要预留下载时间和磁盘空间。

## 2. 安装后端依赖

在项目根目录执行：

```bash
cd backend
python -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -r requirements.txt
```

安装 CDM 服务依赖。为了本地部署简单，可以先复用 `backend/.venv`：

```bash
cd ../external/cdm-app
../../backend/.venv/bin/pip install -r requirements.txt
```

如果要启用完整 MinerU 解析能力，建议额外安装：

```bash
../../backend/.venv/bin/pip install "magic-pdf[full]" openai huggingface_hub
```

如果本机安装 `magic-pdf[full]` 比较慢，可以先只装 `PyMuPDF` 跑 fallback 文本解析，但图片型 PDF 和复杂版式效果会弱很多。

## 3. 安装前端依赖

在项目根目录执行：

```bash
cd frontend
pnpm install
```

如果不用 pnpm，也可以使用：

```bash
npm install
```

## 4. 下载 CDM/MinerU 模型

模型目录固定放在：

```text
external/cdm-app/models
```

在项目根目录执行：

```bash
backend/.venv/bin/python -c "
from huggingface_hub import snapshot_download

snapshot_download(
    'opendatalab/PDF-Extract-Kit-1.0',
    allow_patterns=[
        'models/Layout/YOLO/*',
        'models/MFD/YOLO/*',
        'models/MFR/unimernet_hf_small_2503/*',
        'models/OCR/paddleocr_torch/*',
    ],
    local_dir='external/cdm-app/models',
)
print('done')
"
```

如果下载后目录变成了 `external/cdm-app/models/models/...`，需要把里面的 `Layout`、`MFD`、`MFR`、`OCR` 挪到 `external/cdm-app/models/` 下，最终结构应类似：

```text
external/cdm-app/models/
├── Layout/YOLO/
├── MFD/YOLO/
├── MFR/unimernet_hf_small_2503/
└── OCR/paddleocr_torch/
```

如果直连 Hugging Face 慢，可以临时使用镜像：

```bash
HF_ENDPOINT=https://hf-mirror.com backend/.venv/bin/python -c "
from huggingface_hub import snapshot_download

snapshot_download(
    'opendatalab/PDF-Extract-Kit-1.0',
    allow_patterns=[
        'models/Layout/YOLO/*',
        'models/MFD/YOLO/*',
        'models/MFR/unimernet_hf_small_2503/*',
        'models/OCR/paddleocr_torch/*',
    ],
    local_dir='external/cdm-app/models',
)
print('done')
"
```

## 5. 配置 `magic-pdf.json`

`external/cdm-app/magic-pdf.json` 是本地配置文件，不提交到 Git。需要确保 `models-dir` 指向本机绝对路径。

示例：

```json
{
  "models-dir": "/ABSOLUTE/PATH/TO/minerU/external/cdm-app/models",
  "device-mode": "cpu",
  "layout-config": {
    "model": "doclayout_yolo"
  },
  "formula-config": {
    "enable": false
  },
  "table-config": {
    "enable": false
  }
}
```

macOS/Linux 可以用下面命令生成：

```bash
python - <<'PY'
import json
from pathlib import Path

root = Path.cwd()
config = {
    "models-dir": str((root / "external/cdm-app/models").resolve()),
    "device-mode": "cpu",
    "layout-config": {"model": "doclayout_yolo"},
    "formula-config": {"enable": False},
    "table-config": {"enable": False},
}
path = root / "external/cdm-app/magic-pdf.json"
path.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
print(path)
PY
```

## 6. 配置后端环境变量

复制环境变量模板：

```bash
cp backend/.env.example backend/.env
```

编辑 `backend/.env`。推荐配置如下，真实 key 请填在本地 `.env`，不要提交到 Git：

```dotenv
PROJECT_NAME=Collision Warning Document Analysis Agent
API_KEY=dev-api-key
ORCHESTRATION_MODE=agent

# 主 Agent：豆包 / 火山方舟
LLM_PROVIDER=doubao
LLM_BASE_URL=https://ark.cn-beijing.volces.com/api/v3
LLM_API_KEY_ENV=ARK_API_KEY
LLM_MODEL=ep-xxxxxxxxxxxxxxxx
LLM_API_STYLE=chat_completions
LLM_REASONING_EFFORT=minimal
LLM_MAX_TOKENS=800
LLM_TIMEOUT_SECONDS=120
LLM_PLAN_REQUIRED=false
ARK_API_KEY=你的豆包或火山方舟 API Key

# 外部工具：硅基流动 OpenAI-compatible API
OPENAI_API_KEY=你的硅基流动 API Key
OPENAI_BASE_URL=https://api.siliconflow.cn/v1
OPENAI_MODEL=deepseek-ai/DeepSeek-V4-Flash

# 工具服务地址
CDM_APP_BASE_URL=http://127.0.0.1:8002
CDM_APP_TIMEOUT_SECONDS=300
CDM_APP_POLL_INTERVAL_SECONDS=1
CDM_APP_QUERY_TIMEOUT_SECONDS=120

DISPOSAL_PLUGIN_BASE_URL=http://127.0.0.1:8003
DISPOSAL_PLUGIN_TIMEOUT_SECONDS=300
```

说明：

- 主 Agent 使用 `LLM_*` 和 `ARK_API_KEY`。
- 处置建议插件读取 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL`。
- CDM 服务有自己的 `CDM_LLM_*` 环境变量，启动 CDM 服务时单独传入。

## 7. 启动服务

建议开 5 个终端，分别启动。

### 7.1 主后端 `8000`

```bash
cd backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app
```

健康检查：

```bash
curl http://127.0.0.1:8000/health
```

### 7.2 Agent 编排服务 `8001`

```bash
cd backend
INTERNAL_API_BASE_URL=http://127.0.0.1:8000 \
.venv/bin/uvicorn app.orchestrator.api:app --host 127.0.0.1 --port 8001 --reload --reload-dir app
```

健康检查：

```bash
curl http://127.0.0.1:8001/orchestrator/health
```

### 7.3 CDM 解析服务 `8002`

```bash
cd external/cdm-app
MAGIC_PDF_CONFIG_PATH="$(pwd)/magic-pdf.json" \
CDM_LLM_MODEL=deepseek-ai/DeepSeek-V4-Flash \
CDM_LLM_API_KEY=你的硅基流动 API Key \
CDM_LLM_BASE_URL=https://api.siliconflow.cn/v1 \
CDM_LLM_MAX_TOKENS=8192 \
../../backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8002 --reload
```

健康检查：

```bash
curl http://127.0.0.1:8002/health
```

### 7.4 处置建议插件 `8003`

```bash
cd external
OPENAI_API_KEY=你的硅基流动 API Key \
OPENAI_BASE_URL=https://api.siliconflow.cn/v1 \
OPENAI_MODEL=deepseek-ai/DeepSeek-V4-Flash \
../backend/.venv/bin/uvicorn collision_agent_with_physics:app --host 127.0.0.1 --port 8003
```

### 7.5 前端 `5173`

```bash
cd frontend
pnpm dev --host 127.0.0.1 --port 5173
```

访问：

```text
http://127.0.0.1:5173
```

前端开发服务已经代理：

- `/api` -> `http://localhost:8000`
- `/internal` -> `http://localhost:8000`
- `/orchestrator` -> `http://localhost:8001`

## 8. 一组完整启动命令

如果你想直接复制启动，可以按下面 5 条分别开终端执行。

终端 1：

```bash
cd /ABSOLUTE/PATH/TO/minerU/backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app
```

终端 2：

```bash
cd /ABSOLUTE/PATH/TO/minerU/backend
INTERNAL_API_BASE_URL=http://127.0.0.1:8000 \
.venv/bin/uvicorn app.orchestrator.api:app --host 127.0.0.1 --port 8001 --reload --reload-dir app
```

终端 3：

```bash
cd /ABSOLUTE/PATH/TO/minerU/external/cdm-app
MAGIC_PDF_CONFIG_PATH="$(pwd)/magic-pdf.json" \
CDM_LLM_MODEL=deepseek-ai/DeepSeek-V4-Flash \
CDM_LLM_API_KEY=你的硅基流动 API Key \
CDM_LLM_BASE_URL=https://api.siliconflow.cn/v1 \
CDM_LLM_MAX_TOKENS=8192 \
../../backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8002 --reload
```

终端 4：

```bash
cd /ABSOLUTE/PATH/TO/minerU/external
OPENAI_API_KEY=你的硅基流动 API Key \
OPENAI_BASE_URL=https://api.siliconflow.cn/v1 \
OPENAI_MODEL=deepseek-ai/DeepSeek-V4-Flash \
../backend/.venv/bin/uvicorn collision_agent_with_physics:app --host 127.0.0.1 --port 8003
```

终端 5：

```bash
cd /ABSOLUTE/PATH/TO/minerU/frontend
pnpm dev --host 127.0.0.1 --port 5173
```

## 9. 端到端验证

1. 打开 `http://127.0.0.1:5173`
2. 进入任务提交页
3. 默认任务类型应为“碰撞预警分析”
4. 上传 CDM PDF
5. 状态页应能看到：
   - 主 Agent 启动
   - 任务规划
   - 文档解析
   - 字段抽取
   - 处置建议
   - 报告生成
   - 结果回写
6. 如果进入人工复核，状态监控页会展示 CDM 原始字段、校验错误和复核按钮
7. 复核通过后可生成报告
8. 结果页可查看“分析简报”和运行日志，并下载报告

## 10. 常见问题

### CDM 卡住或超时

优先看 CDM 服务日志。常见原因：

- `MAGIC_PDF_CONFIG_PATH` 没有指向正确的 `magic-pdf.json`
- `models-dir` 不是绝对路径
- 模型目录结构多了一层 `models/models`
- PDF 是扫描件，OCR 较慢
- `CDM_APP_TIMEOUT_SECONDS` 太短

可以先调大：

```dotenv
CDM_APP_TIMEOUT_SECONDS=300
CDM_APP_QUERY_TIMEOUT_SECONDS=180
```

### 处置建议超时

处置建议插件超时后，主 Agent 不会直接崩溃，会记录 `_plugin_status=timeout` 并尽量用兜底规则继续生成结果。可以调大：

```dotenv
DISPOSAL_PLUGIN_TIMEOUT_SECONDS=300
```

### 前端看不到实时状态

检查：

- `8001` 编排服务是否启动
- 前端 Vite proxy 是否正常
- 浏览器请求 `/orchestrator/tasks/{task_id}/stream` 是否能连上

### 模型下载失败

如果 `HF_ENDPOINT=https://hf-mirror.com` 报 metadata 或 HEAD 请求错误，可以直接走 Hugging Face，不设置 `HF_ENDPOINT`。

如果网络环境必须走代理，需要先确认终端中的代理可用。

### 端口被占用

macOS/Linux 可查看端口：

```bash
lsof -nP -iTCP:8000 -sTCP:LISTEN
lsof -nP -iTCP:8001 -sTCP:LISTEN
lsof -nP -iTCP:8002 -sTCP:LISTEN
lsof -nP -iTCP:8003 -sTCP:LISTEN
lsof -nP -iTCP:5173 -sTCP:LISTEN
```

结束指定进程：

```bash
kill <PID>
```

## 11. Docker 部署注意点

当前项目可以改成 Docker Compose 部署，建议拆成：

- `backend`
- `orchestrator`
- `cdm-app`
- `disposal-plugin`
- `frontend` 或 `nginx`

容器内服务地址不能再用 `127.0.0.1`，需要改成 Compose service name：

```dotenv
CDM_APP_BASE_URL=http://cdm-app:8002
DISPOSAL_PLUGIN_BASE_URL=http://disposal-plugin:8003
INTERNAL_API_BASE_URL=http://backend:8000
```

需要挂载的目录：

| 宿主机目录 | 容器用途 |
|------------|----------|
| `data/` | SQLite、上传文件、报告 |
| `external/cdm-app/models/` | CDM/MinerU 模型 |
| `external/cdm-app/uploads/` | CDM 上传文件 |
| `external/cdm-app/magic_pdf_output/` | MinerU 输出 |

生产部署建议：

- 不要把 API Key 写进镜像，用 `.env` 或 Docker secrets。
- 不要把 2GB+ 模型提交到 Git。
- 如果并发任务增加，SQLite 换 PostgreSQL。
- Nginx 反代需要调高超时，避免 CDM/处置建议长耗时请求被提前断开。
- 给处置建议插件补 `/health` 后再加 Compose healthcheck。
