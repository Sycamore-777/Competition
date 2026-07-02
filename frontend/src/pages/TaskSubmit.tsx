import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { FileUploader } from "@/components/FileUploader";
import { useTaskStore } from "@/store/useTaskStore";
import { TASK_TYPE_OPTIONS } from "@/constants";
import { toast } from "sonner";
import {
  CheckCircle2,
  ChevronDown,
  CircleDashed,
  FileText,
  Gauge,
  Link2,
  Loader2,
  RotateCcw,
  Send,
  Settings2,
  ShieldCheck,
  UploadCloud,
} from "lucide-react";

export function TaskSubmit() {
  const navigate = useNavigate();
  const submitTask = useTaskStore((s) => s.submitTask);

  const [taskType, setTaskType] = useState<string>("");
  const [inputMode, setInputMode] = useState<"file" | "url">("file");
  const [files, setFiles] = useState<File[]>([]);
  const [url, setUrl] = useState("");
  const [strategyOpen, setStrategyOpen] = useState(false);
  const [autoRetry, setAutoRetry] = useState(true);
  const [maxRetries, setMaxRetries] = useState(3);
  const [timeout, setTimeout_] = useState(600);
  const [precision, setPrecision] = useState<"standard" | "high">("standard");
  const [submitting, setSubmitting] = useState(false);
  const [submitHint, setSubmitHint] = useState("");

  const selectedTaskLabel = useMemo(
    () => TASK_TYPE_OPTIONS.find((opt) => opt.value === taskType)?.label,
    [taskType],
  );
  const inputReady = inputMode === "file" ? files.length > 0 : Boolean(url.trim());
  const canSubmit = Boolean(taskType && inputReady);
  const sourceLabel = inputMode === "file" ? `${files.length || 0} 个文件` : url.trim() || "未填写";
  const readiness = [
    { label: "任务类型", value: selectedTaskLabel ?? "未选择", ok: Boolean(taskType) },
    { label: "输入源", value: inputMode === "file" ? "本地文件" : "远程链接", ok: inputReady },
    { label: "解析策略", value: precision === "high" ? "高精度" : "标准", ok: true },
    { label: "失败恢复", value: autoRetry ? `自动重试 ${maxRetries} 次` : "关闭", ok: true },
  ];

  const handleSubmit = async () => {
    if (!canSubmit) return;
    setSubmitting(true);
    setSubmitHint("正在上传文件并创建分析任务...");
    try {
      const formData = new FormData();
      formData.append("task_type", taskType);
      if (inputMode === "file") {
        files.forEach((f) => formData.append("files", f));
      } else {
        formData.append("url", url.trim());
      }
      formData.append(
        "strategy_config",
        JSON.stringify({ auto_retry: autoRetry, max_retries: maxRetries, timeout, precision }),
      );
      const taskId = await submitTask(formData);
      setSubmitHint("任务已创建，正在进入状态监控...");
      toast.success("任务已提交");
      navigate(`/monitor/${taskId}`);
    } catch {
      setSubmitHint("");
      toast.error("提交失败，请重试");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReset = () => {
    setTaskType("");
    setInputMode("file");
    setFiles([]);
    setUrl("");
    setAutoRetry(true);
    setMaxRetries(3);
    setTimeout_(600);
    setPrecision("standard");
    setSubmitHint("");
  };

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <section className="panel crosshair-corners overflow-hidden p-5">
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-start">
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="mono-label text-primary">MISSION INTAKE</span>
              <span className="status-dot bg-accent" />
              <span className="text-xs text-muted-foreground">MinerU 优先 / Harness 校验</span>
            </div>
            <div className="space-y-1">
              <h1 className="display text-3xl font-semibold text-foreground md:text-4xl">
                创建碰撞预警分析任务
              </h1>
              <p className="max-w-2xl text-sm leading-6 text-muted-foreground">
                提交 CDM PDF、文本或远程材料，系统会完成解析、字段补抽取、风险规则和可复测报告。
              </p>
            </div>
          </div>

          <div className="flex flex-wrap justify-start gap-2 lg:justify-end">
            <Button type="button" variant="outline" onClick={handleReset} disabled={submitting}>
              <RotateCcw className="h-4 w-4" />
              重置
            </Button>
            <Button type="button" onClick={handleSubmit} disabled={!canSubmit || submitting}>
              {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
              {submitting ? "提交中" : "提交任务"}
            </Button>
          </div>
        </div>

        {submitting && (
          <div className="mt-5 flex items-center gap-2 border-t border-border/60 pt-4 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-primary" />
            {submitHint || "正在提交任务..."}
          </div>
        )}
      </section>

      <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_360px]">
        <section className="panel p-5">
          <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
            <div>
              <span className="mono-label text-muted-foreground">INPUT</span>
              <h2 className="mt-2 text-lg font-semibold">任务材料</h2>
            </div>
            <div className="flex items-center gap-2 rounded-md border border-border/70 bg-background/50 px-3 py-2 text-xs text-muted-foreground">
              <ShieldCheck className="h-4 w-4 text-accent" />
              字段证据与原文溯源会随报告生成
            </div>
          </div>

          <div className="grid gap-5 xl:grid-cols-[260px_minmax(0,1fr)]">
            <div className="space-y-4">
              <div className="space-y-2">
                <Label>任务类型</Label>
                <Select value={taskType} onValueChange={(value) => setTaskType(value ?? "")}>
                  <SelectTrigger className="h-10 w-full">
                    <SelectValue placeholder="选择任务类型">
                      {(value) =>
                        TASK_TYPE_OPTIONS.find((opt) => opt.value === value)?.label ?? "选择任务类型"
                      }
                    </SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    {TASK_TYPE_OPTIONS.map((opt) => (
                      <SelectItem key={opt.value} value={opt.value}>
                        {opt.label}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <Label>输入源</Label>
                <div className="grid grid-cols-2 gap-2 rounded-lg border border-border/70 bg-background/50 p-1">
                  <button
                    type="button"
                    aria-pressed={inputMode === "file"}
                    onClick={() => setInputMode("file")}
                    className={`flex h-10 items-center justify-center gap-2 rounded-md text-sm transition-colors ${
                      inputMode === "file"
                        ? "bg-primary text-primary-foreground shadow-sm"
                        : "text-muted-foreground hover:bg-muted"
                    }`}
                  >
                    <UploadCloud className="h-4 w-4" />
                    文件
                  </button>
                  <button
                    type="button"
                    aria-pressed={inputMode === "url"}
                    onClick={() => setInputMode("url")}
                    className={`flex h-10 items-center justify-center gap-2 rounded-md text-sm transition-colors ${
                      inputMode === "url"
                        ? "bg-primary text-primary-foreground shadow-sm"
                        : "text-muted-foreground hover:bg-muted"
                    }`}
                  >
                    <Link2 className="h-4 w-4" />
                    URL
                  </button>
                </div>
              </div>

              <div className="rounded-md border border-border/70 bg-background/40 p-3">
                <div className="flex items-center gap-2 text-sm font-medium">
                  <FileText className="h-4 w-4 text-primary" />
                  当前输入
                </div>
                <p className="mt-1 truncate text-xs text-muted-foreground" title={sourceLabel}>
                  {sourceLabel}
                </p>
              </div>
            </div>

            <div className="min-w-0">
              {inputMode === "file" ? (
                <FileUploader files={files} onChange={setFiles} />
              ) : (
                <div className="space-y-3 rounded-lg border border-border/70 bg-background/40 p-4">
                  <div className="space-y-2">
                    <Label>文档 URL</Label>
                    <Input
                      className="h-10"
                      placeholder="https://example.com/cdm-warning.pdf"
                      value={url}
                      onChange={(e) => setUrl(e.target.value)}
                    />
                  </div>
                  <p className="text-xs leading-5 text-muted-foreground">
                    支持 PDF / Word / HTML / JSON 文档链接，远程材料同样进入字段抽取和 Harness 校验。
                  </p>
                </div>
              )}
            </div>
          </div>
        </section>

        <aside className="space-y-5">
          <section className="panel p-4">
            <div className="mb-4 flex items-center justify-between">
              <div>
                <span className="mono-label text-muted-foreground">READINESS</span>
                <h2 className="mt-1 text-base font-semibold">提交就绪</h2>
              </div>
              <Gauge className="h-5 w-5 text-primary" />
            </div>
            <div className="space-y-3">
              {readiness.map((item) => (
                <div key={item.label} className="flex items-start gap-3">
                  {item.ok ? (
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
                  ) : (
                    <CircleDashed className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
                  )}
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-3 text-sm">
                      <span className="text-muted-foreground">{item.label}</span>
                      <span className="truncate text-right font-medium" title={item.value}>
                        {item.value}
                      </span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </section>

          <Collapsible open={strategyOpen} onOpenChange={setStrategyOpen}>
            <section className="panel overflow-hidden">
              <CollapsibleTrigger className="flex w-full items-center justify-between p-4 text-left transition-colors hover:bg-muted/40">
                <div className="flex items-center gap-2">
                  <Settings2 className="h-4 w-4 text-primary" />
                  <div>
                    <span className="mono-label text-muted-foreground">POLICY</span>
                    <h2 className="mt-1 text-base font-semibold">策略参数</h2>
                  </div>
                </div>
                <ChevronDown
                  className={`h-4 w-4 text-muted-foreground transition-transform ${
                    strategyOpen ? "rotate-180" : ""
                  }`}
                />
              </CollapsibleTrigger>
              <CollapsibleContent>
                <div className="space-y-4 border-t border-border/70 p-4">
                  <div className="flex items-center justify-between gap-4">
                    <div>
                      <Label>自动重试</Label>
                      <p className="mt-1 text-xs text-muted-foreground">外部解析或工具调用失败时恢复。</p>
                    </div>
                    <button
                      type="button"
                      role="switch"
                      aria-checked={autoRetry}
                      onClick={() => setAutoRetry(!autoRetry)}
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border border-border transition-colors ${
                        autoRetry ? "bg-primary" : "bg-muted"
                      }`}
                    >
                      <span
                        className={`pointer-events-none block h-5 w-5 rounded-full bg-background shadow transition-transform ${
                          autoRetry ? "translate-x-5" : "translate-x-0"
                        }`}
                      />
                    </button>
                  </div>

                  <div className="grid grid-cols-2 gap-3">
                    <div className="space-y-2">
                      <Label>重试上限</Label>
                      <Input
                        type="number"
                        min={1}
                        max={10}
                        value={maxRetries}
                        onChange={(e) => setMaxRetries(Number(e.target.value))}
                        disabled={!autoRetry}
                      />
                    </div>
                    <div className="space-y-2">
                      <Label>超时秒数</Label>
                      <Input
                        type="number"
                        min={60}
                        value={timeout}
                        onChange={(e) => setTimeout_(Number(e.target.value))}
                      />
                    </div>
                  </div>

                  <div className="space-y-2">
                    <Label>解析精度</Label>
                    <div className="grid grid-cols-2 gap-2">
                      <Button
                        type="button"
                        variant={precision === "standard" ? "default" : "outline"}
                        size="sm"
                        onClick={() => setPrecision("standard")}
                      >
                        标准
                      </Button>
                      <Button
                        type="button"
                        variant={precision === "high" ? "default" : "outline"}
                        size="sm"
                        onClick={() => setPrecision("high")}
                      >
                        高精度
                      </Button>
                    </div>
                  </div>
                </div>
              </CollapsibleContent>
            </section>
          </Collapsible>
        </aside>
      </div>
    </div>
  );
}
