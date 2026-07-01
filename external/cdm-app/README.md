# CDM 空间交会预警 PDF 解析系统

基于 MinerU + LLM 的航天领域空间交会预警（Conjunction Data Message）PDF 解析系统，提供 3 个 HTTP API 接口实现完整的 CDM 数据处理流程。

## 架构概览

```
POST /api/v1/cdm/upload   ──→  异步触发 MinerU 解析 PDF
        │
        ▼
  tasks.py.process_task()
        │
   ┌────┴────┐
   │ mineru.py│  MinerU PDF 解析引擎（magic-pdf CLI）
   │          │  └─ YOLO 布局检测 + PP-OCRv3/v5 识别
   │          │  └─ PyMuPDF fallback
   └────┬────┘
        │ raw text
   ┌────┴─────┐
   │ ext_llm.py│  优先 LLM 抽取（DeepSeek 等 OpenAI 兼容 API）
   │           │  失败 → extractor.py 正则引擎兜底
   └────┬─────┘
        │ cdm_clean JSON
        ▼
GET /api/v1/cdm/query       ──→  返回 cdm_clean
POST /api/v1/cdm/validate   ──→  校验 CDM 数据合法性
```

## 文件说明

| 文件 | 作用 |
|------|------|
| `main.py` | FastAPI 主入口，3 个业务接口 + 健康检查 + debug |
| `mineru.py` | PDF 解析核心，MinerU API/CLI/PyMuPDF 三级 fallback |
| `tasks.py` | 异步任务管理器，TaskRecord 生命周期 |
| `ext_llm.py` | LLM 抽取引擎，OpenAI 兼容 API 调用 |
| `extractor.py` | CDM 字段抽取（LLM 优先 + 正则兜底） |
| `validator.py` | CDM 数据合法性校验（3001/3002/3003 错误码） |
| `config.json` | LLM 模型配置 |
| `magic-pdf.json` | MinerU 配置文件（布局模型选择等） |
| `models/` | MinerU/OCR 模型目录 |

## 环境要求

### 操作系统
- Linux（推荐 Ubuntu 20.04+ / Debian 11+）
- root 权限（安装系统依赖时需要）

### 系统依赖

```bash
apt-get update
apt-get install -y libgl1-mesa-glx libglib2.0-0 libsm6 libxext6 libxrender1
```

### Python 环境

- Python 3.10 ~ 3.12
- 推荐使用 conda 创建独立环境

```bash
conda create -n py310 python=3.10 -y
conda activate py310
```

### Python 依赖

```bash
pip install --upgrade pip

# Web 框架
pip install fastapi uvicorn python-multipart

# PDF 解析
pip install "magic-pdf[full]"

# OCR 后端（可选，MinerU 1.3.x 使用 paddleocr_torch）
pip install paddleocr-torch

# PDF 读取 fallback
pip install PyMuPDF

# LLM API 调用（可选，仅在使用大模型抽取时需要）
pip install openai
```

### 模型文件下载

MinerU 需要两类模型：

#### 1. 基础模型（PDF-Extract-Kit-1.0）

```bash
HF_ENDPOINT=https://hf-mirror.com python3 -c "
from huggingface_hub import snapshot_download

snapshot_download(
    'opendatalab/PDF-Extract-Kit-1.0',
    allow_patterns=[
        'models/Layout/YOLO/*',
        'models/MFD/YOLO/*',
        'models/MFR/unimernet_hf_small_2503/*',
        'models/OCR/paddleocr_torch/*',
    ],
    local_dir='/root/cdm-app/models',
    local_dir_use_symlinks=False,
)
print('done')
"
```

#### 2. YOLO 布局模型（doclayout_yolo，如果上面未包含）

```bash
mkdir -p /root/cdm-app/models/Layout/YOLO

HF_ENDPOINT=https://hf-mirror.com python3 -c "
from huggingface_hub import hf_hub_download
hf_hub_download(
    repo_id='juliozhao/DocLayout-YOLO-DocStructBench-imgsz1280-2501',
    filename='doclayout_yolo_docstructbench_imgsz1280_2501.pt',
    local_dir='/root/cdm-app/models/Layout/YOLO',
)
print('done')
"
```

#### 3. 确认模型目录结构

```
models/
├── Layout/YOLO/
│   └── doclayout_yolo_docstructbench_imgsz1280_2501.pt
├── MFD/YOLO/
├── MFR/unimernet_hf_small_2503/
└── OCR/paddleocr_torch/
    ├── ch_PP-OCRv5_det_infer.pth
    └── ch_PP-OCRv4_rec_server_doc_infer.pth
```

## 配置文件说明

### magic-pdf.json（MinerU 配置）

已在项目根目录提供，关键配置：

```json
{
    "models-dir": "/root/cdm-app/models",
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

### config.json（LLM 配置）

```json
{
    "llm": {
        "model": "deepseek-v4-flash",
        "api_key": "",
        "base_url": "https://api.deepseek.com/v1",
        "temperature": 0.0,
        "max_tokens": 1024
    }
}
```

| 字段 | 说明 |
|------|------|
| `model` | 模型名，可以是任意 OpenAI 兼容模型 |
| `api_key` | API Key，默认建议留空，通过环境变量统一传入 |
| `base_url` | API 端点地址 |
| `temperature` | 采样温度，0.0 = 确定性输出 |
| `max_tokens` | 最大输出 token 数 |

> **不需要 LLM 也能正常工作**：不填 `api_key` 时自动回退到正则引擎。
>
> **统一大模型配置**：默认复用 `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL`。CDM 服务只在需要单独模型或端点时使用 `CDM_LLM_MODEL`、`CDM_LLM_BASE_URL` 覆盖，API Key 仍统一使用 `OPENAI_API_KEY`。

## 启动服务

```bash
cd /root/cdm-app

# 确保 magic-pdf.json 在运行目录或用户目录
export MAGIC_PDF_CONFIG_PATH=/root/magic-pdf.json

python main.py
```

服务默认监听 `0.0.0.0:8000`。

## API 接口说明

### 接口 1：上传 PDF

```
POST /api/v1/cdm/upload
Content-Type: multipart/form-data
```

| 参数 | 类型 | 说明 |
|------|------|------|
| `file` | File | PDF 文件，最大 10MB |

**成功响应** (200)：

```json
{
    "code": 0,
    "msg": "success",
    "data": {
        "task_id": "TASK-20260522-001",
        "file_name": "123.pdf",
        "upload_time": "2026-05-22T08:30:00Z",
        "parse_status": "pending"
    }
}
```

**错误码**：

| code | 说明 |
|------|------|
| 1001 | 文件格式错误（非 PDF） |
| 1002 | 文件过大（超过 10MB） |

---

### 接口 2：查询解析结果

```
GET /api/v1/cdm/query?task_id=TASK-20260522-001
```

**进行中** (200)：

```json
{
    "code": 2002,
    "msg": "PDF is still being parsed",
    "data": {
        "task_id": "TASK-20260522-001",
        "parse_status": "pending"
    }
}
```

**解析成功** (200)：

```json
{
    "code": 0,
    "msg": "success",
    "data": {
        "task_id": "TASK-20260522-001",
        "parse_status": "completed",
        "cdm_clean": {
            "message_id": "CDM-20260422-001",
            "conjunction_id": "CONJ-20260422-001",
            "primary_object_name": "FENGYUN-1C-DEB",
            "secondary_object_name": "TEST-SAT-A",
            "primary_norad_id": "30671",
            "secondary_norad_id": "43210",
            "tca_utc": "2026-04-23T11:45:00Z",
            "miss_distance_m": 842.5,
            "relative_speed_mps": 14321.9,
            "collision_probability": 0.00018,
            "reference_frame": "RIN",
            "covariance_present": true
        }
    }
}
```

**解析失败** (500)：

```json
{
    "code": 2003,
    "msg": "MinerU parse failed: ...",
    "data": {
        "task_id": "TASK-20260522-001",
        "parse_status": "failed"
    }
}
```

**错误码**：

| code | 说明 |
|------|------|
| 2001 | task_id 不存在 |
| 2002 | PDF 仍在解析中 |
| 2003 | 解析失败 |

---

### 接口 3：校验 CDM 数据

```
POST /api/v1/cdm/validate
Content-Type: application/json
```

**请求体**：将接口 2 返回的整个 `data` 对象（含 `cdm_clean` 和 `task_id`）作为 body。

**校验通过** (200)：

```json
{
    "code": 0,
    "msg": "校验通过",
    "data": {
        "valid": true,
        "error_list": []
    }
}
```

**校验失败** (422)：

```json
{
    "code": 3001,
    "msg": "校验失败，共 2 个错误",
    "data": {
        "valid": false,
        "error_list": [
            {
                "error_code": 3001,
                "field": "primary_object_name",
                "msg": "Field 'primary_object_name' is missing or empty"
            },
            {
                "error_code": 3002,
                "field": "tca_utc",
                "msg": "Invalid ISO8601 format '2026/04/23 11:45:00'"
            }
        ]
    }
}
```

**错误码**：

| code | 说明 |
|------|------|
| 3001 | 字段缺失或为空 |
| 3002 | 字段格式不符合规范 |
| 3003 | 字段值超出合理范围 |

---

### 辅助接口

**健康检查**：

```
GET /health
```

**调试文本**（查看 MinerU 提取的原始文本）：

```
GET /api/v1/cdm/debug_text?task_id=TASK-20260522-001
```

## 测试示例

### cURL

```bash
# 上传 PDF
curl -X POST http://localhost:8000/api/v1/cdm/upload \
  -F "file=@/path/to/123.pdf"

# 查询结果（替换 TASK-xxx 为实际返回的 task_id）
curl "http://localhost:8000/api/v1/cdm/query?task_id=TASK-20260522-001"

# 校验数据（替换为查询接口返回的完整 data）
curl -X POST http://localhost:8000/api/v1/cdm/validate \
  -H "Content-Type: application/json" \
  -d '{"task_id":"TASK-20260522-001","parse_status":"completed","cdm_clean":{...}}'
```

### Python

```python
import requests
import time

# 上传
with open("123.pdf", "rb") as f:
    resp = requests.post("http://localhost:8000/api/v1/cdm/upload", files={"file": f})
    task_id = resp.json()["data"]["task_id"]

# 等待解析完成
for _ in range(20):
    time.sleep(2)
    resp = requests.get(f"http://localhost:8000/api/v1/cdm/query?task_id={task_id}")
    if resp.json()["code"] == 0:
        break

# 获取结果
data = resp.json()["data"]
print(data["cdm_clean"])
```

### Windows PowerShell

```powershell
# 上传
curl.exe -X POST http://YOUR_SERVER_IP:8000/api/v1/cdm/upload -F "file=@D:\desktop\123.pdf"

# 查询
curl.exe "http://YOUR_SERVER_IP:8000/api/v1/cdm/query?task_id=TASK-XXXXX"

# 校验
curl.exe -X POST http://YOUR_SERVER_IP:8000/api/v1/cdm/validate -H "Content-Type: application/json" -d "{\"task_id\":\"TASK-20260522-001\",\"parse_status\":\"completed\",\"cdm_clean\":{\"message_id\":\"CDM-20260422-001\",\"conjunction_id\":\"CONJ-20260422-001\",\"primary_object_name\":\"FENGYUN-1C-DEB\",\"secondary_object_name\":\"TEST-SAT-A\",\"primary_norad_id\":\"30671\",\"secondary_norad_id\":\"43210\",\"tca_utc\":\"2026-04-23T11:45:00Z\",\"miss_distance_m\":842.5,\"relative_speed_mps\":14321.9,\"collision_probability\":0.00018,\"reference_frame\":\"RIN\",\"covariance_present\":true}}"
```

## CDM 字段说明

| 字段 | 类型 | 格式 | 说明 |
|------|------|------|------|
| `message_id` | string | `CDM-YYYYMMDD-NNN` | CDM 消息编号 |
| `conjunction_id` | string | `CONJ-YYYYMMDD-NNN` | 交会事件编号 |
| `primary_object_name` | string | — | 主目标物体名称 |
| `secondary_object_name` | string | — | 副目标物体名称 |
| `primary_norad_id` | string | 5 位数字 | 主目标 NORAD 编号 |
| `secondary_norad_id` | string | 5 位数字 | 副目标 NORAD 编号 |
| `tca_utc` | string | `YYYY-MM-DDTHH:MM:SSZ` | 最近接近时刻（ISO 8601） |
| `miss_distance_m` | number | 浮点数 | 最近距离（米） |
| `relative_speed_mps` | number | 浮点数 | 相对速度（米/秒） |
| `collision_probability` | number | 浮点数 | 碰撞概率 |
| `reference_frame` | string | `RTN` / `RIN` / `RIC` | 参考坐标系 |
| `covariance_present` | boolean | — | 是否包含协方差信息 |

## Docker 部署

```dockerfile
FROM python:3.10-slim

RUN apt-get update && apt-get install -y \
    libgl1-mesa-glx libglib2.0-0 libsm6 libxext6 libxrender1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY models/ ./models/
COPY *.py *.json ./

ENV MAGIC_PDF_CONFIG_PATH=/root/magic-pdf.json

EXPOSE 8000
CMD ["python", "main.py"]
```

构建与运行：

```bash
docker build -t cdm-parser .
docker run -d -p 8000:8000 \
  --env-file ../../backend/.env \
  -v $(pwd)/magic-pdf.json:/root/magic-pdf.json \
  -v $(pwd)/models:/app/models \
  cdm-parser
```
