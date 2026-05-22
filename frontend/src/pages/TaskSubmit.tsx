import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { Separator } from "@/components/ui/separator";
import { FileUploader } from "@/components/FileUploader";
import { useTaskStore } from "@/store/useTaskStore";
import { TASK_TYPE_OPTIONS } from "@/constants";
import { toast } from "sonner";
import { ChevronDown, Loader2, Send, RotateCcw, Settings2 } from "lucide-react";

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

  const canSubmit = taskType && (inputMode === "file" ? files.length > 0 : url.trim());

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
    setFiles([]);
    setUrl("");
    setAutoRetry(true);
    setMaxRetries(3);
    setTimeout_(600);
    setPrecision("standard");
    setSubmitHint("");
  };

  return (
    <div className="max-w-2xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">任务提交</h1>
        <p className="text-muted-foreground mt-1">
          提交碰撞预警文档分析任务，系统将自动完成解析、抽取与处置建议
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">基本配置</CardTitle>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="space-y-2">
            <Label>任务类型 *</Label>
            <Select value={taskType} onValueChange={(value) => setTaskType(value ?? "")}>
              <SelectTrigger>
                <SelectValue placeholder="请选择任务类型">
                  {(value) =>
                    TASK_TYPE_OPTIONS.find((opt) => opt.value === value)?.label ?? "请选择任务类型"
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

          <Separator />

          <div className="space-y-3">
            <Label>输入方式</Label>
            <div className="flex gap-3">
              <Button
                variant={inputMode === "file" ? "default" : "outline"}
                size="sm"
                onClick={() => setInputMode("file")}
              >
                文件上传
              </Button>
              <Button
                variant={inputMode === "url" ? "default" : "outline"}
                size="sm"
                onClick={() => setInputMode("url")}
              >
                URL 输入
              </Button>
            </div>

            {inputMode === "file" ? (
              <FileUploader files={files} onChange={setFiles} />
            ) : (
              <div className="space-y-2">
                <Input
                  placeholder="输入文档 URL 地址"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                />
                <p className="text-xs text-muted-foreground">
                  支持 PDF / Word / HTML / JSON 文档的远程链接
                </p>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      <Collapsible open={strategyOpen} onOpenChange={setStrategyOpen}>
        <Card>
          <CollapsibleTrigger className="w-full">
            <CardHeader className="cursor-pointer hover:bg-accent/50 transition-colors rounded-t-lg">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-2">
                  <Settings2 className="h-4 w-4" />
                  <CardTitle className="text-base">策略参数配置</CardTitle>
                </div>
                <ChevronDown
                  className={`h-4 w-4 transition-transform ${strategyOpen ? "rotate-180" : ""}`}
                />
              </div>
            </CardHeader>
          </CollapsibleTrigger>
          <CollapsibleContent>
            <CardContent className="space-y-4 pt-0">
              <div className="flex items-center justify-between">
                <Label>自动重试</Label>
                <button
                  type="button"
                  role="switch"
                  aria-checked={autoRetry}
                  onClick={() => setAutoRetry(!autoRetry)}
                  className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors ${
                    autoRetry ? "bg-primary" : "bg-gray-200"
                  }`}
                >
                  <span
                    className={`pointer-events-none block h-5 w-5 rounded-full bg-white shadow-lg ring-0 transition-transform ${
                      autoRetry ? "translate-x-5" : "translate-x-0"
                    }`}
                  />
                </button>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-2">
                  <Label>重试次数上限</Label>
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
                  <Label>超时时间 (秒)</Label>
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
                <div className="flex gap-3">
                  <Button
                    variant={precision === "standard" ? "default" : "outline"}
                    size="sm"
                    onClick={() => setPrecision("standard")}
                  >
                    标准
                  </Button>
                  <Button
                    variant={precision === "high" ? "default" : "outline"}
                    size="sm"
                    onClick={() => setPrecision("high")}
                  >
                    高精度
                  </Button>
                </div>
              </div>
            </CardContent>
          </CollapsibleContent>
        </Card>
      </Collapsible>

      <div className="flex gap-3 justify-end">
        <Button variant="outline" onClick={handleReset}>
          <RotateCcw className="h-4 w-4 mr-2" />
          重置
        </Button>
        <Button onClick={handleSubmit} disabled={!canSubmit || submitting}>
          <Send className="h-4 w-4 mr-2" />
          {submitting ? "提交中..." : "提交任务"}
        </Button>
      </div>
      {submitting && (
        <div className="flex items-center justify-end gap-2 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin text-primary" />
          {submitHint || "正在提交任务..."}
        </div>
      )}
    </div>
  );
}
