import { useEffect, useRef, useState } from "react";
import { taskApi } from "@/api/task";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
} from "@/components/ui/select";
import { useTaskStore } from "@/store/useTaskStore";
import { TASK_TYPE_OPTIONS } from "@/constants";
import { cn } from "@/lib/utils";
import { Activity, Bot, ExternalLink, FileText, Paperclip, Radar, Send, X } from "lucide-react";
import { toast } from "sonner";
import { ChatResultCard } from "@/components/ChatResultCard";
import type { TaskResult } from "@/types/task";

const STEP_LABEL: Record<string, string> = {
  context_loading: "上下文加载",
  planning: "任务规划",
  document_parsing: "文档解析",
  field_extraction: "字段抽取",
  action_advisory: "处置建议",
  report_generation: "报告生成",
  result_generation: "结果生成",
  manual_review: "人工复核",
  finalization: "结果回写",
};

const STEP_ORDER = [
  "planning",
  "context_loading",
  "document_parsing",
  "field_extraction",
  "action_advisory",
  "report_generation",
  "result_generation",
  "manual_review",
  "finalization",
];

type MsgStatus = "streaming" | "done" | "error";
const DEFAULT_TASK_TYPE = "collision_analysis";

// 将后端 tool_call_completed 事件中的 output_summary 转为人类可读文本, 直观呈现大模型分析过程
function _formatToolSummary(toolName: string, s: Record<string, unknown> | undefined): string {
  if (!s) return "";
  const num = (v: unknown, digits = 2): string => {
    const n = typeof v === "number" ? v : Number(v);
    return Number.isFinite(n) ? n.toFixed(digits) : "—";
  };
  switch (toolName) {
    case "get_task_context":
      return `任务类型 ${s.task_type ?? "—"}，输入文件 ${s.file_count ?? 0} 个`;
    case "parse_document":
      return `解析文档 ${s.doc_id ?? "—"}（${s.pages ?? 0} 页），CDM 字段已清洗`;
    case "extract_event_fields": {
      const miss = Array.isArray(s.missing_fields) ? (s.missing_fields as string[]).length : 0;
      return `抽取 ${s.field_count ?? 0} 个事件字段，置信度 ${num(s.overall_confidence, 2)}${miss ? `，缺失 ${miss} 项` : ""}`;
    }
    case "recommend_action": {
      const conf = num(s.confidence, 2);
      const type = s.recommendation_type ?? "—";
      const valid = s.validation_valid;
      const errCnt = typeof s.validation_error_count === "number" ? s.validation_error_count : 0;
      const validText = valid === true ? "校验通过" : valid === false ? `校验发现 ${errCnt} 项差异` : "";
      const plugin = s.plugin_status === "completed" ? "，多智能体已协同分析" : "";
      return `建议：${type}（置信度 ${conf}）${validText ? `，${validText}` : ""}${plugin}`;
    }
    case "generate_report":
      return "风险报告已生成";
    default:
      return "";
  }
}

interface ChatMsg {
  id: string;
  role: "user" | "assistant";
  text?: string;
  lines: string[];
  status?: MsgStatus;
  taskId?: string;
  taskReady?: boolean;  // true when DB task.status === "completed"
  result?: TaskResult;  // done 事件返回的完整报告, 对话内嵌展示
}

export function Chat() {
  const submitTask = useTaskStore((s) => s.submitTask);

  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [taskType, setTaskType] = useState(DEFAULT_TASK_TYPE);
  const [file, setFile] = useState<File | null>(null);
  const [inputText, setInputText] = useState("");
  const [busy, setBusy] = useState(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  // cleanup on unmount
  useEffect(() => () => esRef.current?.close(), []);

  const finalize = (id: string, status: MsgStatus, taskId?: string) =>
    setMessages((prev) =>
      prev.map((m) => (m.id === id ? { ...m, status, taskId } : m)),
    );

  // poll until DB task is completed, then mark taskReady
  const waitForTaskReady = (msgId: string, taskId: string) => {
    const poll = async () => {
      try {
        const task = await taskApi.getStatus(taskId);
        if (task.status === "completed") {
          setMessages((prev) =>
            prev.map((m) => (m.id === msgId ? { ...m, taskReady: true } : m)),
          );
          return;
        }
        if (task.status === "failed") return;
      } catch { /* ignore */ }
      setTimeout(poll, 2000);
    };
    poll();
  };

  // auto-grow textarea
  const handleTextareaInput = () => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleSubmit = async () => {
    const hasText = inputText.trim().length > 0;
    const hasFile = !!file && !!taskType;
    if ((!hasText && !hasFile) || busy) return;
    if (!taskType || busy) return;

    const typeLabel =
      TASK_TYPE_OPTIONS.find((o) => o.value === taskType)?.label ?? taskType;
    const userMsgId = crypto.randomUUID();
    const aiMsgId = crypto.randomUUID();

    const userText = [
      inputText.trim() && inputText.trim(),
      file ? `${typeLabel} · 附件 ${file.name}` : typeLabel,
    ].filter(Boolean).join("\n");

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: "user", text: userText, lines: [] },
      { id: aiMsgId, role: "assistant", lines: [], status: "streaming" },
    ]);
    setInputText("");
    if (textareaRef.current) textareaRef.current.style.height = "auto";
    setBusy(true);

    let taskId: string;
    try {
      const formData = new FormData();
      formData.append("task_type", taskType);
      if (file) formData.append("files", file);
      if (inputText.trim()) formData.append("text_input", inputText.trim());
      formData.append(
        "strategy_config",
        JSON.stringify({ auto_retry: true, max_retries: 3, timeout: 600, precision: "standard" }),
      );
      taskId = await submitTask(formData);
    } catch {
      toast.error("提交失败，请重试");
      setMessages((prev) => prev.filter((m) => m.id !== userMsgId && m.id !== aiMsgId));
      setBusy(false);
      return;
    }

    const es = new EventSource(`/orchestrator/tasks/${taskId}/stream`);
    esRef.current = es;
    let finished = false;
    let activeStepTimer: ReturnType<typeof setInterval> | null = null;
    let statusPollTimer: ReturnType<typeof setInterval> | null = null;
    let activeStep: string | null = null;
    const introLines: string[] = ["主 Agent 已启动，正在分析任务上下文"];
    const stepLines = new Map<string, string>();
    const toolLines = new Map<string, string>();
    const tailLines: string[] = [];

    const syncProgressLines = () => {
      const orderedSteps = STEP_ORDER.flatMap((step) => {
        const lines = [];
        const stepLine = stepLines.get(step);
        if (stepLine) lines.push(stepLine);
        for (const [key, line] of toolLines.entries()) {
          if (key.startsWith(`${step}:`)) lines.push(line);
        }
        return lines;
      });
      setMessages((prev) =>
        prev.map((m) =>
          m.id === aiMsgId
            ? { ...m, lines: [...introLines, ...orderedSteps, ...tailLines] }
            : m,
        ),
      );
    };

    const startRunningStep = (step: string, tool?: string, startedAtRaw?: string | null) => {
      const toolText = tool ? ` · ${tool}` : "";
      const startedAt = startedAtRaw ? new Date(startedAtRaw).getTime() : Date.now();
      activeStep = step;
      if (activeStepTimer) clearInterval(activeStepTimer);
      const render = () => {
        const elapsed = Math.max(0, Math.floor((Date.now() - startedAt) / 1000));
        stepLines.set(step, `正在执行：${STEP_LABEL[step] ?? step}${toolText}（已用 ${elapsed}s）`);
        syncProgressLines();
      };
      render();
      activeStepTimer = setInterval(render, 1000);
    };

    const cleanup = (status: MsgStatus, tid?: string) => {
      if (finished) return;
      finished = true;
      if (activeStepTimer) clearInterval(activeStepTimer);
      if (statusPollTimer) clearInterval(statusPollTimer);
      activeStep = null;
      finalize(aiMsgId, status, tid);
      es.close();
      esRef.current = null;
      setBusy(false);
      if (status === "done") setFile(null);
    };

    es.addEventListener("pipeline_started", () => undefined);

    es.addEventListener("agent_started", () => {
      syncProgressLines();
    });

    es.addEventListener("plan_created", (e: MessageEvent) => {
      const { steps } = JSON.parse(e.data);
      introLines[1] = `模型已生成执行计划（${steps?.length ?? 0} 步）`;
      syncProgressLines();
    });

    es.addEventListener("step_started", (e: MessageEvent) => {
      const { step, tool, started_at } = JSON.parse(e.data);
      startRunningStep(step, tool, started_at);
    });

    es.addEventListener("step_completed", (e: MessageEvent) => {
      const { step, duration } = JSON.parse(e.data);
      if (activeStep === step && activeStepTimer) {
        clearInterval(activeStepTimer);
        activeStepTimer = null;
        activeStep = null;
      }
      const dur = duration != null ? `（${duration}s）` : "";
      stepLines.set(step, `${STEP_LABEL[step] ?? step}完成${dur}`);
      syncProgressLines();
    });

    es.addEventListener("tool_call_started", (e: MessageEvent) => {
      const { tool_name, step } = JSON.parse(e.data);
      if (!step) return;
      toolLines.set(`${step}:${tool_name}`, `Agent 正在调用工具：${tool_name}`);
      syncProgressLines();
    });

    es.addEventListener("tool_call_completed", (e: MessageEvent) => {
      const { tool_name, step, duration, output_summary } = JSON.parse(e.data);
      if (!step) return;
      const dur = duration != null ? `，耗时 ${duration}s` : "";
      // 提取工具输出摘要, 展示大模型分析过程
      const summary = _formatToolSummary(tool_name, output_summary);
      toolLines.set(`${step}:${tool_name}`, `工具调用完成：${tool_name}${dur}${summary ? ` → ${summary}` : ""}`);
      syncProgressLines();
    });

    es.addEventListener("manual_review_required", (e: MessageEvent) => {
      // 兼容旧事件: 后端已不再触发人工复核, 但保留监听以防回退
      const { reason } = JSON.parse(e.data);
      tailLines.push(`需要补充信息：${reason}`);
      syncProgressLines();
      cleanup("done", taskId);
      waitForTaskReady(aiMsgId, taskId);
    });

    es.addEventListener("done", (e: MessageEvent) => {
      const { total_elapsed, missing_info } = JSON.parse(e.data);
      tailLines.push(`\n任务完成，报告已生成，总耗时 ${total_elapsed}s`);
      // 信息缺失友好提示 (替代人工复核, 反馈给用户补充)
      if (missing_info?.warnings?.length) {
        tailLines.push("");
        for (const w of missing_info.warnings) {
          if (w.type === "missing_fields" && w.fields?.length) {
            tailLines.push(`部分字段未能识别：${w.fields.join("、")}`);
          } else if (w.type === "low_confidence") {
            tailLines.push(`处置建议置信度较低：${w.reason}`);
          }
          if (w.hint) tailLines.push(`提示：${w.hint}`);
        }
      }
      syncProgressLines();
      cleanup("done", taskId);
      // done 事件不含完整 TaskResult, 通过结果接口拉取后内嵌展示
      taskApi
        .getResult(taskId)
        .then((result) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === aiMsgId ? { ...m, result, taskReady: true } : m,
            ),
          );
        })
        .catch(() => waitForTaskReady(aiMsgId, taskId));
    });

    // server-sent event: error (MessageEvent) vs connection error (Event)
    es.addEventListener("error", (e: Event) => {
      if (finished) return;
      if ("data" in e) {
        // server sent an error event
        const { error } = JSON.parse((e as MessageEvent).data);
        tailLines.push(`处理失败：${error}`);
        syncProgressLines();
        cleanup("error");
      } else {
        // connection-level error
        tailLines.push("连接中断");
        syncProgressLines();
        cleanup("error");
      }
    });

    statusPollTimer = setInterval(async () => {
      if (finished) return;
      try {
        const task = await taskApi.getStatus(taskId);
        const currentStep = task.current_step;
        if (!currentStep) return;
        const info = task.step_statuses[currentStep];
        if (info?.status !== "running") return;
        if (activeStep === currentStep && activeStepTimer) return;
        startRunningStep(
          currentStep,
          typeof info.metadata?.tool === "string" ? info.metadata.tool : undefined,
          info.started_at,
        );
      } catch {
        // SSE remains the primary stream; status polling is only a display fallback.
      }
    }, 1500);
  };

  const canSend = !busy && (inputText.trim().length > 0 || (!!file && !!taskType));
  const selectedTaskTypeLabel =
    TASK_TYPE_OPTIONS.find((opt) => opt.value === taskType)?.label ?? "碰撞预警分析";

  return (
    <div className="flex flex-col gap-4" style={{ minHeight: "calc(100vh - 5.5rem)" }}>
      {/* Hero: 仪器面板, 抛弃 glass-morphism 与 blur 光晕 */}
      <section className="panel crosshair-corners relative overflow-hidden p-5">
        <div className="pointer-events-none absolute right-4 top-3 mono-label opacity-50">
          CH-01 · TX
        </div>
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="flex items-start gap-4">
            <span className="relative flex h-12 w-12 shrink-0 items-center justify-center border border-primary/40 bg-primary/5 text-primary">
              <Radar className="h-6 w-6" />
              <span className="absolute -right-px -top-px h-1.5 w-1.5 border-r border-t border-primary" />
              <span className="absolute -bottom-px -left-px h-1.5 w-1.5 border-b border-l border-primary" />
            </span>
            <div>
              <h1 className="display text-[26px] font-medium leading-none">空间碰撞预警处置</h1>
              <p className="mt-2 max-w-xl text-[13px] leading-5 text-muted-foreground">
                上传 CDM / PDF 或输入任务描述, 系统自动完成解析、抽取、风险判断与报告生成。
                信息缺失会提示您补充。
              </p>
            </div>
          </div>
          <div className="grid grid-cols-3 gap-px border border-border bg-border">
            <div className="bg-card px-3 py-2">
              <p className="mono-label">链路</p>
              <p className="mt-1 font-mono text-xs font-semibold text-primary">AGENT</p>
            </div>
            <div className="bg-card px-3 py-2">
              <p className="mono-label">模式</p>
              <p className="mt-1 font-mono text-xs font-semibold text-accent">SSE</p>
            </div>
            <div className="bg-card px-3 py-2">
              <p className="mono-label">输入</p>
              <p className="mt-1 font-mono text-xs font-semibold">{file ? "FILE+TXT" : "TXT"}</p>
            </div>
          </div>
        </div>
      </section>
      {/* message list — 实色凹陷面板 */}
      <div className="panel-recessed flex-1 overflow-y-auto p-4">
        {messages.length === 0 && (
          <div className="flex min-h-[380px] flex-col items-center justify-center gap-7 text-center">
            <div className="relative">
              <div className="relative flex h-16 w-16 items-center justify-center border border-primary/30 bg-primary/5 text-primary">
                <Bot className="h-8 w-8" />
                <span className="absolute -right-px -top-px h-2 w-2 border-r border-t border-primary/70" />
                <span className="absolute -bottom-px -left-px h-2 w-2 border-b border-l border-primary/70" />
              </div>
            </div>
            <div className="max-w-md">
              <p className="display text-xl font-medium">等待任务输入</p>
              <p className="mt-2 text-[13px] leading-6 text-muted-foreground">
                直接描述碰撞预警问题或上传预警文档, 系统会自动分析并给出处置建议, 若信息缺失会提示您补充。
              </p>
            </div>
            <div className="grid w-full max-w-2xl gap-px border border-border bg-border text-left sm:grid-cols-3">
              <div className="group bg-card p-4 transition-colors hover:bg-secondary/40">
                <FileText className="mb-2.5 h-5 w-5 text-primary" />
                <p className="font-mono text-sm font-semibold text-foreground">文档解析</p>
                <p className="mt-1 text-[11px] leading-4 text-muted-foreground">提取 CDM 关键字段与证据</p>
              </div>
              <div className="group bg-card p-4 transition-colors hover:bg-secondary/40">
                <Activity className="mb-2.5 h-5 w-5 text-accent" />
                <p className="font-mono text-sm font-semibold text-foreground">风险判断</p>
                <p className="mt-1 text-[11px] leading-4 text-muted-foreground">规则引擎与物理校验协同</p>
              </div>
              <div className="group bg-card p-4 transition-colors hover:bg-secondary/40">
                <Radar className="mb-2.5 h-5 w-5 text-chart-5" />
                <p className="font-mono text-sm font-semibold text-foreground">报告生成</p>
                <p className="mt-1 text-[11px] leading-4 text-muted-foreground">输出可追溯分析简报</p>
              </div>
            </div>
          </div>
        )}

        <div className="space-y-3">
        {messages.map((msg) =>
          msg.role === "user" ? (
            <div key={msg.id} className="flex justify-end">
              <div className="max-w-xl border border-primary/50 bg-primary px-4 py-2.5 text-[13px] leading-6 text-primary-foreground whitespace-pre-wrap">
                {msg.text}
              </div>
            </div>
          ) : (
            <div key={msg.id} className="flex justify-start">
              <div className="panel max-w-3xl px-4 py-3 text-[13px]">
                <p className="mono-label mb-2 opacity-60">AGENT · OUT</p>
                {msg.lines.length === 0 && msg.status === "streaming" ? (
                  <span className="inline-flex items-center gap-2 text-muted-foreground">
                    <span className="led animate-pulse text-primary" />
                    正在建立任务流
                  </span>
                ) : msg.lines.length === 1 && !msg.lines[0].startsWith("正在") ? (
                  <p className="whitespace-pre-wrap leading-relaxed">
                    {msg.lines[0]}
                    {msg.status === "streaming" && (
                      <span className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-primary align-middle" />
                    )}
                  </p>
                ) : (
                  <div className="space-y-1">
                    {msg.lines.map((line, i) => {
                      const trimmed = line.trimStart();
                      const isError = trimmed.startsWith("处理失败") || trimmed.startsWith("连接中断");
                      const isHint = trimmed.startsWith("部分字段未能识别") || trimmed.startsWith("处置建议置信度较低") || trimmed.startsWith("提示：");
                      const isHighlight = trimmed.startsWith("任务完成");
                      return (
                        <p
                          key={i}
                          className={cn(
                            isError && "text-destructive",
                            isHint && "border-l-2 border-primary/60 bg-primary/5 px-2.5 py-1 text-primary",
                            isHighlight && "pt-1 font-semibold text-primary",
                            !isError && !isHint && !isHighlight && line.startsWith("\n") && "pt-1 font-medium",
                          )}
                        >
                          {trimmed}
                        </p>
                      );
                    })}
                  </div>
                )}

                {msg.result && msg.taskId ? (
                  <ChatResultCard result={msg.result} taskId={msg.taskId} />
                ) : msg.status === "done" && msg.taskId && (
                  <div className="tick-divider mt-3 flex items-center gap-2 pt-3">
                    {msg.taskReady ? (
                      <>
                        <Button
                          size="sm"
                          onClick={() => window.open(`/result/${msg.taskId}`, "_blank")}
                        >
                          <ExternalLink className="mr-1.5 h-3.5 w-3.5" />
                          完整报告
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => window.open(`/monitor/${msg.taskId}`, "_blank")}
                        >
                          <Activity className="mr-1.5 h-3.5 w-3.5" />
                          运行日志
                        </Button>
                      </>
                    ) : (
                      <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                        <span className="led animate-pulse text-primary" />
                        结果写入中, 请稍候...
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
          ),
        )}
        </div>
        <div ref={bottomRef} />
      </div>

      {/* input bar — 仪器终端输入 */}
      <div className="panel p-3">
        {file && (
          <div className="mb-2 flex items-center gap-2">
            <Select
              value={taskType}
              onValueChange={(value) => setTaskType(value ?? DEFAULT_TASK_TYPE)}
              disabled={busy}
            >
              <SelectTrigger className="h-8 w-40 text-xs">
                <span className="truncate">{selectedTaskTypeLabel}</span>
              </SelectTrigger>
              <SelectContent>
                {TASK_TYPE_OPTIONS.map((opt) => (
                  <SelectItem key={opt.value} value={opt.value}>
                    {opt.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
            <span className="flex items-center gap-1.5 border border-primary/40 bg-primary/10 px-2.5 py-1 font-mono text-xs font-medium text-primary">
              <Paperclip className="h-3 w-3" />
              {file.name}
              <button
                className="ml-1 hover:text-destructive"
                onClick={() => { setFile(null); setTaskType(DEFAULT_TASK_TYPE); }}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          </div>
        )}

        <div className="panel-recessed flex items-end gap-2 px-3 py-2.5 transition-colors focus-within:border-primary/50">
          <span className="mb-0.5 shrink-0 select-none font-mono text-primary">›</span>
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            accept=".pdf,.docx,.html,.json,.txt,.md,.tle"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setTaskType((current) => current || DEFAULT_TASK_TYPE);
            }}
          />

          <textarea
            ref={textareaRef}
            rows={1}
            disabled={busy}
            placeholder="输入碰撞预警问题描述, 或上传文件进行文档分析…"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onInput={handleTextareaInput}
            onKeyDown={handleKeyDown}
            className="flex-1 resize-none bg-transparent font-mono text-[13px] leading-6 outline-none placeholder:text-muted-foreground/70 disabled:opacity-50"
            style={{ maxHeight: "160px" }}
          />

          <button
            type="button"
            disabled={busy}
            title="上传文件"
            onClick={() => fileInputRef.current?.click()}
            className="mb-0.5 shrink-0 text-muted-foreground transition-colors hover:text-primary disabled:opacity-40"
          >
            <Paperclip className="h-5 w-5" />
          </button>
          <Button
            size="icon"
            className="mb-0.5 h-8 w-8 shrink-0 border border-primary/50 bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-40"
            disabled={!canSend}
            onClick={handleSubmit}
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
        <p className="mono-label mt-2 text-center opacity-70">
          ENTER · SEND  /  SHIFT+ENTER · NEWLINE
        </p>
      </div>
    </div>
  );
}
