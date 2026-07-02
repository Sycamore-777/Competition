# 空间碰撞预警处置智能体前端

React + TypeScript + Vite 实现的业务运行台，面向任务提交、执行监控、结果复核和对话式追问。

## 页面入口

- `/submit`：提交 PDF、文本、URL 与策略参数。PDF 任务会优先进入 MinerU/cdm-app 链路；文本输入不会展示 MinerU 解析等级。
- `/monitor/:taskId?`：查看任务队列、步骤状态、工具调用和执行日志。
- `/result/:taskId`：查看风险结论、字段证据、规则命中、Harness 校验和 Markdown 简报。
- `/chat`：以对话方式提交任务，并在消息流中嵌入结果卡片。

## 本地运行

```powershell
npm install
npm run dev
```

默认访问 `http://localhost:5173`。后端 API 通过 Vite 代理转发到主后端。

## 质量检查

```powershell
npm run lint
npm run build
```

当前 UI 重点是“运控运行台”而不是营销页：减少重复解释，突出输入状态、执行链路、风险结论、证据和可复测信息。
