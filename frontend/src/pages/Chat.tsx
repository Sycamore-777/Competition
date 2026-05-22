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
import { ExternalLink, Paperclip, Send, X } from "lucide-react";
import { toast } from "sonner";

const FAKE_REPLY = "收到您的问题，我正在分析中。目前文字对话功能正在接入，稍后即可为您提供完整的智能问答服务。如需分析碰撞预警文档，请点击附件按钮上传文件。";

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

interface ChatMsg {
  id: string;
  role: "user" | "assistant";
  text?: string;
  lines: string[];
  status?: MsgStatus;
  taskId?: string;
  taskReady?: boolean;  // true when DB task.status === "completed"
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

  // fake streaming: type out FAKE_REPLY character by character
  const streamFakeReply = (aiMsgId: string) => {
    let i = 0;
    const tick = () => {
      if (i >= FAKE_REPLY.length) {
        finalize(aiMsgId, "done");
        setBusy(false);
        return;
      }
      const chunk = FAKE_REPLY.slice(0, i + 1);
      setMessages((prev) =>
        prev.map((m) => (m.id === aiMsgId ? { ...m, lines: [chunk] } : m)),
      );
      i++;
      setTimeout(tick, 30);
    };
    setTimeout(tick, 400);
  };

  const handleSubmit = async () => {
    const hasText = inputText.trim().length > 0;
    const hasFile = !!file && !!taskType;
    if ((!hasText && !hasFile) || busy) return;

    // ── text-only: fake reply ──────────────────────────────────────────────
    if (hasText && !hasFile) {
      const userMsgId = crypto.randomUUID();
      const aiMsgId = crypto.randomUUID();
      setMessages((prev) => [
        ...prev,
        { id: userMsgId, role: "user", text: inputText.trim(), lines: [] },
        { id: aiMsgId, role: "assistant", lines: [], status: "streaming" },
      ]);
      setInputText("");
      if (textareaRef.current) textareaRef.current.style.height = "auto";
      setBusy(true);
      streamFakeReply(aiMsgId);
      return;
    }

    // ── file + task type: real SSE flow ───────────────────────────────────
    if (!taskType || !file || busy) return;

    const typeLabel =
      TASK_TYPE_OPTIONS.find((o) => o.value === taskType)?.label ?? taskType;
    const userMsgId = crypto.randomUUID();
    const aiMsgId = crypto.randomUUID();

    const userText = [
      inputText.trim() && inputText.trim(),
      `${typeLabel}  ·  📎 ${file.name}`,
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
      formData.append("files", file);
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
        stepLines.set(step, `⏳ 正在执行：${STEP_LABEL[step] ?? step}${toolText}（已用 ${elapsed}s）`);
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
      stepLines.set(step, `✅ ${STEP_LABEL[step] ?? step}完成${dur}`);
      syncProgressLines();
    });

    es.addEventListener("tool_call_started", (e: MessageEvent) => {
      const { tool_name, step } = JSON.parse(e.data);
      if (!step) return;
      toolLines.set(`${step}:${tool_name}`, `Agent 正在调用工具：${tool_name}`);
      syncProgressLines();
    });

    es.addEventListener("tool_call_completed", (e: MessageEvent) => {
      const { tool_name, step, duration } = JSON.parse(e.data);
      if (!step) return;
      const dur = duration != null ? `，耗时 ${duration}s` : "";
      toolLines.set(`${step}:${tool_name}`, `工具调用完成：${tool_name}${dur}`);
      syncProgressLines();
    });

    es.addEventListener("manual_review_required", (e: MessageEvent) => {
      const { reason } = JSON.parse(e.data);
      tailLines.push(`字段缺失或置信度不足，已进入人工复核：${reason}`);
      syncProgressLines();
      cleanup("done", taskId);
    });

    es.addEventListener("done", (e: MessageEvent) => {
      const { total_elapsed } = JSON.parse(e.data);
      tailLines.push(`\n任务完成，报告已生成，总耗时 ${total_elapsed}s`);
      syncProgressLines();
      cleanup("done", taskId);
      waitForTaskReady(aiMsgId, taskId);
    });

    // server-sent event: error (MessageEvent) vs connection error (Event)
    es.addEventListener("error", (e: Event) => {
      if (finished) return;
      if ("data" in e) {
        // server sent an error event
        const { error } = JSON.parse((e as MessageEvent).data);
        tailLines.push(`❌ 处理失败：${error}`);
        syncProgressLines();
        cleanup("error");
      } else {
        // connection-level error
        tailLines.push("❌ 连接中断");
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
    <div className="flex flex-col" style={{ height: "calc(100vh - 5.5rem)" }}>
      {/* message list */}
      <div className="flex-1 overflow-y-auto space-y-4 py-4 pr-1">
        {messages.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center gap-2 text-muted-foreground">
            <p className="text-lg font-semibold">碰撞预警分析</p>
            <p className="text-sm">输入问题，或上传文档开始分析</p>
          </div>
        )}

        {messages.map((msg) =>
          msg.role === "user" ? (
            <div key={msg.id} className="flex justify-end">
              <div className="max-w-sm rounded-2xl rounded-tr-sm bg-primary px-4 py-2.5 text-sm text-primary-foreground whitespace-pre-wrap">
                {msg.text}
              </div>
            </div>
          ) : (
            <div key={msg.id} className="flex justify-start">
              <div className="max-w-lg rounded-2xl rounded-tl-sm bg-muted px-4 py-3 text-sm">
                {msg.lines.length === 0 && msg.status === "streaming" ? (
                  <span className="inline-block h-4 w-2 animate-pulse bg-foreground/40" />
                ) : msg.lines.length === 1 && !msg.lines[0].startsWith("正在") && !msg.lines[0].startsWith("⏳") && !msg.lines[0].startsWith("✅") ? (
                  // fake text reply — render as flowing text with cursor while streaming
                  <p className="whitespace-pre-wrap leading-relaxed">
                    {msg.lines[0]}
                    {msg.status === "streaming" && (
                      <span className="ml-0.5 inline-block h-4 w-0.5 animate-pulse bg-foreground/60 align-middle" />
                    )}
                  </p>
                ) : (
                  <div className="space-y-1">
                    {msg.lines.map((line, i) => (
                      <p
                        key={i}
                        className={cn(
                          line.startsWith("❌") && "text-destructive",
                          line.startsWith("\n") && "pt-1 font-medium",
                        )}
                      >
                        {line.trimStart()}
                      </p>
                    ))}
                  </div>
                )}

                {msg.status === "done" && msg.taskId && (
                  <div className="mt-3 flex items-center gap-2 border-t pt-3">
                    {msg.taskReady ? (
                      <>
                        <Button
                          size="sm"
                          onClick={() => window.open(`/result/${msg.taskId}`, "_blank")}
                        >
                          <ExternalLink className="mr-1.5 h-3.5 w-3.5" />
                          查看详细结果
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => window.open(`/monitor/${msg.taskId}`, "_blank")}
                        >
                          查看监控
                        </Button>
                      </>
                    ) : (
                      <span className="text-xs text-muted-foreground animate-pulse">
                        结果写入中，请稍候...
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
          ),
        )}
        <div ref={bottomRef} />
      </div>

      {/* input bar */}
      <div className="border-t pt-3">
        {/* file + task type pill — only shown when file is attached */}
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
            <span className="flex items-center gap-1 rounded-full border border-primary/40 bg-primary/5 px-2.5 py-1 text-xs text-primary">
              📎 {file.name}
              <button
                className="ml-1 rounded-full hover:text-destructive"
                onClick={() => { setFile(null); setTaskType(DEFAULT_TASK_TYPE); }}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          </div>
        )}

        {/* main input row */}
        <div className="flex items-end gap-2 rounded-xl border bg-background px-3 py-2 focus-within:ring-1 focus-within:ring-ring">
          <button
            type="button"
            disabled={busy}
            title="上传文件"
            onClick={() => fileInputRef.current?.click()}
            className="mb-0.5 shrink-0 text-muted-foreground transition-colors hover:text-foreground disabled:opacity-40"
          >
            <Paperclip className="h-5 w-5" />
          </button>
          <input
            ref={fileInputRef}
            type="file"
            className="hidden"
            accept=".pdf,.docx,.html,.json"
            onChange={(e) => {
              setFile(e.target.files?.[0] ?? null);
              setTaskType((current) => current || DEFAULT_TASK_TYPE);
            }}
          />

          <textarea
            ref={textareaRef}
            rows={1}
            disabled={busy}
            placeholder="输入问题，或上传文件进行文档分析…"
            value={inputText}
            onChange={(e) => setInputText(e.target.value)}
            onInput={handleTextareaInput}
            onKeyDown={handleKeyDown}
            className="flex-1 resize-none bg-transparent text-sm outline-none placeholder:text-muted-foreground disabled:opacity-50"
            style={{ maxHeight: "160px" }}
          />

          <Button
            size="icon"
            className="mb-0.5 h-8 w-8 shrink-0"
            disabled={!canSend}
            onClick={handleSubmit}
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
        <p className="mt-1.5 text-center text-xs text-muted-foreground">
          Enter 发送 · Shift+Enter 换行
        </p>
      </div>
    </div>
  );
}
