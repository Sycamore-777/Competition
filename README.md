# 碰撞预警文档解析与处置编排智能体

空间碎片碰撞预警业务中的文档解析、任务编排、规则校验和结果追溯系统。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | React 18 + Vite + TypeScript + Tailwind CSS + shadcn/ui + Zustand |
| 后端 | Python 3.11+ + FastAPI + SQLAlchemy + loguru |
| 数据库 | SQLite（开发期默认）/ PostgreSQL（生产） |

## 环境要求

- Python 3.11+
- Node.js 18+
- npm 或 pnpm

## 环境配置

### 1. 后端

```bash
cd backend

# 创建虚拟环境（推荐）
python -m venv .venv
source .venv/bin/activate   # macOS/Linux
# .venv\Scripts\activate    # Windows

# 安装依赖
pip install -r requirements.txt

# 复制环境变量配置
cp .env.example .env
```

`.env` 文件说明：

| 变量 | 默认值 | 说明 |
|------|--------|------|
| `DATABASE_URL` | 自动计算 | SQLite 数据库路径，默认无需修改 |
| `API_KEY` | `dev-api-key` | API 鉴权密钥 |

### 2. 前端

```bash
cd frontend

# 安装依赖
npm install
```

如遇到 npm 缓存权限问题，可使用 pnpm：

```bash
npx pnpm install
```

## 启动方法

需要分别启动后端和前端两个服务。

### 启动后端

```bash
cd backend
uvicorn app.main:app --reload --reload-dir app --port 8000
```

启动后可访问：
- API 文档（Swagger）：http://localhost:8000/docs
- 健康检查：http://localhost:8000/health

### 启动前端

```bash
cd frontend
npm run dev
```

启动后访问：http://localhost:5173

> 前端开发服务器已配置代理，`/api` 请求自动转发到后端 `localhost:8000`。

> 如果虚拟环境创建在 `backend/.venv`，不要只使用 `--reload`，否则 uvicorn 可能会监听 `.venv/site-packages` 并因依赖文件变化反复重启。使用上面的 `--reload-dir app` 可将监听范围限制在后端应用代码目录。

## 使用流程

1. 打开 http://localhost:5173
2. **任务提交页**：选择任务类型，上传文件或输入 URL，配置策略参数，点击提交
3. **状态监控页**：自动跳转后实时显示执行进度（3 秒轮询），可查看步骤耗时和状态
4. **结果查看页**：任务完成后查看抽取字段、处置建议、证据映射，支持下载 JSON 报告

## 项目结构

```
collision-warning-agent/
├── backend/                    # FastAPI 后端
│   ├── app/
│   │   ├── main.py             # 应用入口
│   │   ├── config.py           # 配置管理
│   │   ├── database.py         # 数据库连接
│   │   ├── models/             # ORM 模型
│   │   ├── schemas/            # Pydantic 数据模型
│   │   ├── api/v1/             # 外部 API（创建/查询/结果/重试）
│   │   ├── api/internal/       # 内部 API（解析/抽取/校验/报告）
│   │   ├── services/           # 业务逻辑
│   │   ├── pipeline/           # 四步处理管线（mock）
│   │   └── utils/              # 工具函数 & mock 数据
│   ├── .env.example
│   └── requirements.txt
├── frontend/                   # React 前端
│   ├── src/
│   │   ├── pages/              # 三个核心页面
│   │   ├── components/         # 可复用组件
│   │   ├── store/              # Zustand 状态管理
│   │   ├── api/                # API 调用封装
│   │   ├── types/              # TypeScript 类型定义
│   │   └── constants/          # 常量配置
│   └── vite.config.ts
└── data/                       # 数据存储（自动创建）
    ├── collision_warning.db    # SQLite 数据库
    ├── raw/                    # 上传的原始文件
    ├── parsed/                 # 解析中间产物
    └── report/                 # 生成的报告
```

## API 接口

### 外部接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/tasks` | 创建任务（multipart/form-data） |
| GET | `/api/v1/tasks` | 任务列表 |
| GET | `/api/v1/tasks/{task_id}` | 查询任务状态 |
| GET | `/api/v1/tasks/{task_id}/result` | 获取任务结果 |
| POST | `/api/v1/tasks/{task_id}/retry` | 重试失败任务 |

### 处理管线步骤

| 步骤 | 说明 | Mock 耗时 |
|------|------|-----------|
| 文档解析 | 解析 PDF/Word/HTML/JSON | 2-3s |
| 字段抽取 | 抽取碰撞预警关键字段 | 1-2s |
| 处置建议 | 多智能体协同决策 | 2-3s |
| 结果生成 | 生成报告 & 证据映射 | ~1s |
