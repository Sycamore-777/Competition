import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { StepTimeline } from "@/components/StepTimeline";
import { useTaskStore } from "@/store/useTaskStore";
import {
  POLLING_INTERVAL,
  POLLING_TIMEOUT,
  STATUS_CONFIG,
  STEP_LABELS,
  TASK_TYPE_OPTIONS,
} from "@/constants";
import type { StepName, StepStatusInfo, TaskDetail } from "@/types/task";
import {
  FileText,
  RefreshCw,
  RotateCcw,
  Eye,
  Search,
  ArrowRight,
} from "lucide-react";
import { toast } from "sonner";

const asRecord = (value: unknown): Record<string, unknown> =>
  value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};

const splitErrorField = (field: unknown) =>
  String(field ?? "")
    .split("/")
    .map((item) => item.trim())
    .filter(Boolean);

export function TaskMonitor() {
  const { taskId: urlTaskId } = useParams<{ taskId: string }>();
  const navigate = useNavigate();
  const currentTask = useTaskStore((s) => s.currentTask);
  const fetchTaskStatus = useTaskStore((s) => s.fetchTaskStatus);
  const retryTask = useTaskStore((s) => s.retryTask);
  const loadHistory = useTaskStore((s) => s.loadHistory);
  const taskHistory = useTaskStore((s) => s.taskHistory);
  const agentState = useTaskStore((s) => s.agentState);
  const fetchAgentState = useTaskStore((s) => s.fetchAgentState);
  const approveManualReview = useTaskStore((s) => s.approveManualReview);

  const [searchId, setSearchId] = useState("");
  const [activeTaskId, setActiveTaskId] = useState(urlTaskId ?? "");
  const [loading, setLoading] = useState(false);
  const [approving, setApproving] = useState(false);
  const [now, setNow] = useState(Date.now());
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startTimeRef = useRef<number>(0);

  const isTerminal = (status: string) =>
    status === "completed" || status === "failed" || status === "manual_review";

  const startPolling = useCallback(
    (tid: string) => {
      if (intervalRef.current) clearInterval(intervalRef.current);
      startTimeRef.current = Date.now();

      const poll = async () => {
        try {
          await fetchTaskStatus(tid);
          await fetchAgentState(tid).catch(() => undefined);
        } catch {
          // ignore polling errors
        }
      };

      poll();
      intervalRef.current = setInterval(() => {
        const elapsed = Date.now() - startTimeRef.current;
        if (elapsed >= POLLING_TIMEOUT) {
          if (intervalRef.current) clearInterval(intervalRef.current);
          toast.info("任务执行时间较长，请稍后刷新查看");
          return;
        }
        poll();
      }, POLLING_INTERVAL);
    },
    [fetchTaskStatus, fetchAgentState],
  );

  // Auto-poll when taskId changes
  useEffect(() => {
    if (activeTaskId) {
      setLoading(true);
      fetchTaskStatus(activeTaskId).finally(() => setLoading(false));
      fetchAgentState(activeTaskId).catch(() => undefined);
      startPolling(activeTaskId);
    }
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [activeTaskId, fetchTaskStatus, fetchAgentState, startPolling]);

  // Stop polling on terminal state
  useEffect(() => {
    if (currentTask && isTerminal(currentTask.status)) {
      if (intervalRef.current) clearInterval(intervalRef.current);
    }
  }, [currentTask]);

  // Load history on mount
  useEffect(() => {
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    if (urlTaskId || activeTaskId || taskHistory.length === 0) return;
    const latestTaskId = taskHistory[0].task_id;
    setActiveTaskId(latestTaskId);
  }, [activeTaskId, taskHistory, urlTaskId]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  const handleSearch = () => {
    if (searchId.trim()) {
      setActiveTaskId(searchId.trim());
      navigate(`/monitor/${searchId.trim()}`);
    }
  };

  const handleRetry = async () => {
    const taskId = activeTaskId || task?.task_id;
    if (!taskId) return;
    try {
      await retryTask(taskId);
      toast.success("任务已重新提交");
      startPolling(taskId);
    } catch {
      toast.error("重试失败");
    }
  };

  const handleManualRefresh = async () => {
    const taskId = refreshTaskId;
    if (!taskId) {
      toast.info("暂无可刷新的任务");
      return;
    }
    setLoading(true);
    try {
      await Promise.all([
        fetchTaskStatus(taskId),
        fetchAgentState(taskId).catch(() => undefined),
        loadHistory().catch(() => undefined),
      ]);
      if (!activeTaskId) setActiveTaskId(taskId);
      toast.success("状态已刷新");
    } catch {
      toast.error("刷新失败");
    } finally {
      setLoading(false);
    }
  };

  const handleApproveManualReview = async () => {
    const taskId = refreshTaskId;
    if (!taskId) return;
    setApproving(true);
    try {
      await approveManualReview(taskId);
      await loadHistory().catch(() => undefined);
      toast.success("复核已确认，报告已生成");
      navigate(`/result/${taskId}`);
    } catch {
      toast.error("报告生成失败");
    } finally {
      setApproving(false);
    }
  };

  const task = currentTask as TaskDetail | null;
  const statusConfig = task ? STATUS_CONFIG[task.status] : null;

  const typeLabel =
    TASK_TYPE_OPTIONS.find((o) => o.value === task?.task_type)?.label ?? task?.task_type ?? "";

  const stepStatuses = {
    ...(task?.step_statuses ?? {}),
    ...((agentState?.steps ?? {}) as Partial<Record<StepName, StepStatusInfo>>),
  } as Record<StepName, StepStatusInfo>;

  const runningStep = Object.entries(stepStatuses).find(
    ([, info]) => info?.status === "running",
  ) as [StepName, StepStatusInfo] | undefined;
  const runningSeconds =
    runningStep?.[1].started_at
      ? Math.max(0, Math.floor((now - new Date(runningStep[1].started_at).getTime()) / 1000))
      : null;
  const artifactByType = Object.fromEntries(
    (agentState?.artifacts ?? []).map((artifact) => [artifact.artifact_type, artifact]),
  );
  const reviewDetail = agentState?.manual_review?.detail ?? {};
  const cdmValidation = asRecord(reviewDetail.cdm_validation);
  const cdmClean = asRecord(
    reviewDetail.cdm_clean ?? artifactByType.parsed_document?.summary?.cdm_clean,
  );
  const cdmFields = Object.entries(cdmClean);
  const validationErrors = (
    Array.isArray(reviewDetail.validation_errors)
      ? reviewDetail.validation_errors
      : Array.isArray(cdmValidation.error_list)
        ? cdmValidation.error_list
        : Array.isArray(artifactByType.action_recommendation?.summary?.validation_errors)
          ? artifactByType.action_recommendation.summary.validation_errors
          : []
  ) as Array<Record<string, unknown>>;
  const reviewFocus = (
    Array.isArray(reviewDetail.review_focus) ? reviewDetail.review_focus : []
  ) as string[];
  const invalidCdmFields = new Set(validationErrors.flatMap((error) => splitErrorField(error.field)));
  const refreshTaskId = activeTaskId || task?.task_id || taskHistory[0]?.task_id || "";

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">状态监控</h1>
        <p className="text-muted-foreground mt-1">实时跟踪任务执行进度</p>
      </div>

      {/* Search bar */}
      {!urlTaskId && (
        <Card>
          <CardContent className="pt-6">
            <div className="flex gap-3">
              <Input
                placeholder="输入任务 ID 查询状态"
                value={searchId}
                onChange={(e) => setSearchId(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSearch()}
              />
              <Button onClick={handleSearch}>
                <Search className="h-4 w-4 mr-2" />
                查询
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Task overview */}
      {task && (
        <Card>
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="text-base">任务概览</CardTitle>
              <div className="flex gap-2">
                <Button variant="outline" size="sm" onClick={handleManualRefresh}>
                  <RefreshCw className={`h-4 w-4 mr-1 ${loading ? "animate-spin" : ""}`} />
                  刷新
                </Button>
                {task.status === "failed" && (
                  <Button variant="outline" size="sm" onClick={handleRetry}>
                    <RotateCcw className="h-4 w-4 mr-1" />
                    重试
                  </Button>
                )}
                {task.status === "completed" && (
                  <Button size="sm" onClick={() => navigate(`/result/${task.task_id}`)}>
                    <Eye className="h-4 w-4 mr-1" />
                    查看结果
                  </Button>
                )}
              </div>
            </div>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <div>
                <p className="text-xs text-muted-foreground">任务 ID</p>
                <p className="text-sm font-mono mt-1">{task.task_id}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">任务类型</p>
                <p className="text-sm mt-1">{typeLabel}</p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">提交时间</p>
                <p className="text-sm mt-1">
                  {new Date(task.created_at).toLocaleString("zh-CN")}
                </p>
              </div>
              <div>
                <p className="text-xs text-muted-foreground">当前状态</p>
                <Badge
                  className={`mt-1 ${statusConfig?.bgColor} ${statusConfig?.color} border-0`}
                >
                  {statusConfig?.label ?? task.status}
                </Badge>
              </div>
              {runningStep && (
                <div>
                  <p className="text-xs text-muted-foreground">正在执行</p>
                  <p className="text-sm mt-1">
                    {STEP_LABELS[runningStep[0]]}
                    {runningSeconds != null ? `，已用 ${runningSeconds}s` : ""}
                  </p>
                </div>
              )}
            </div>

            <Separator className="my-4" />

            {loading && !task.step_statuses ? (
              <div className="space-y-3">
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-3/4" />
                <Skeleton className="h-8 w-1/2" />
              </div>
            ) : (
              <StepTimeline stepStatuses={stepStatuses} />
            )}
          </CardContent>
        </Card>
      )}

      {agentState && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Agent 规划与工具调用</CardTitle>
          </CardHeader>
          <CardContent className="space-y-5">
            {agentState.plan ? (
              <div className="space-y-3">
                <div>
                  <p className="text-xs text-muted-foreground">计划目标</p>
                  <p className="text-sm mt-1">{agentState.plan.goal}</p>
                </div>
                <div className="space-y-2">
                  {agentState.plan.steps.map((step, index) => (
                    <div
                      key={`${step.step_name}-${step.tool}`}
                      className="flex items-start gap-3 rounded-md border p-3"
                    >
                      <Badge variant="outline">{index + 1}</Badge>
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <p className="text-sm font-medium">{step.step_name}</p>
                          <Badge className="border-0 bg-primary/10 text-primary">
                            {step.tool}
                          </Badge>
                        </div>
                        <p className="text-xs text-muted-foreground mt-1">
                          {step.description}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">尚未生成 Agent 计划</p>
            )}

            <Separator />

            <div className="space-y-2">
              <p className="text-xs text-muted-foreground">Tool 调用轨迹</p>
              {agentState.tool_calls.length > 0 ? (
                <div className="rounded-md border overflow-hidden">
                  <table className="w-full text-sm">
                    <thead className="bg-muted/50">
                      <tr>
                        <th className="text-left p-2 font-medium">工具</th>
                        <th className="text-left p-2 font-medium">步骤</th>
                        <th className="text-left p-2 font-medium">状态</th>
                        <th className="text-left p-2 font-medium">耗时</th>
                      </tr>
                    </thead>
                    <tbody>
                      {agentState.tool_calls.map((call) => (
                        <tr key={call.tool_call_id} className="border-t">
                          <td className="p-2 font-mono text-xs">{call.tool_name}</td>
                          <td className="p-2">{call.step_name}</td>
                          <td className="p-2">
                            <Badge variant="outline">{call.status}</Badge>
                          </td>
                          <td className="p-2 text-muted-foreground">
                            {call.duration ?? "-"}s
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="text-sm text-muted-foreground">暂无工具调用记录</p>
              )}
            </div>

            {agentState.manual_review && (
              <div className="space-y-4 rounded-md border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950">
                <div>
                  <p className="font-medium">已进入人工复核</p>
                  <p className="mt-1">{agentState.manual_review.reason}</p>
                </div>

                <div className="grid gap-3 md:grid-cols-3">
                  <div className="rounded-md bg-white/70 p-3">
                    <p className="text-xs text-muted-foreground">文档解析</p>
                    <p className="mt-1">
                      {String(artifactByType.parsed_document?.summary?.source ?? "未知来源")}
                      {" · "}
                      {String(artifactByType.parsed_document?.summary?.parse_status ?? "未知状态")}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      字段数 {String(artifactByType.parsed_document?.summary?.field_count ?? "-")}
                    </p>
                  </div>
                  <div className="rounded-md bg-white/70 p-3">
                    <p className="text-xs text-muted-foreground">字段抽取</p>
                    <p className="mt-1">
                      {String(artifactByType.extracted_fields?.summary?.field_count ?? "-")} 个字段
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      置信度 {String(artifactByType.extracted_fields?.summary?.overall_confidence ?? "-")}
                    </p>
                  </div>
                  <div className="rounded-md bg-white/70 p-3">
                    <p className="text-xs text-muted-foreground">处置建议</p>
                    <p className="mt-1">
                      {String(
                        reviewDetail.recommendation_type ??
                          artifactByType.action_recommendation?.summary?.recommendation_type ??
                          "-",
                      )}
                    </p>
                    <p className="mt-1 text-xs text-muted-foreground">
                      置信度{" "}
                      {String(
                        reviewDetail.confidence ??
                          artifactByType.action_recommendation?.summary?.confidence ??
                          "-",
                      )}
                    </p>
                  </div>
                </div>

                <div>
                  <p className="font-medium">建议复核项</p>
                  {validationErrors.length > 0 ? (
                    <div className="mt-2 rounded-md border bg-white/80">
                      <table className="w-full text-xs">
                        <thead>
                          <tr className="border-b text-muted-foreground">
                            <th className="p-2 text-left font-medium">字段</th>
                            <th className="p-2 text-left font-medium">错误码</th>
                            <th className="p-2 text-left font-medium">说明</th>
                          </tr>
                        </thead>
                        <tbody>
                          {validationErrors.map((error, index) => (
                            <tr key={index} className="border-b last:border-0">
                              <td className="p-2 font-mono">{String(error.field ?? "-")}</td>
                              <td className="p-2">{String(error.error_code ?? "-")}</td>
                              <td className="p-2">{String(error.msg ?? "校验未通过")}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : reviewFocus.length > 0 ? (
                    <ul className="mt-2 list-disc space-y-1 pl-5 text-xs">
                      {reviewFocus.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="mt-2 text-xs text-muted-foreground">
                      请核对字段抽取结果、CDM 合法性校验和处置建议是否可采纳。
                    </p>
                  )}
                </div>

                {cdmFields.length > 0 && (
                  <div>
                    <p className="font-medium">原始 CDM 字段</p>
                    <div className="mt-2 max-h-72 overflow-auto rounded-md border bg-white/80">
                      <table className="w-full text-xs">
                        <thead className="sticky top-0 bg-white">
                          <tr className="border-b text-muted-foreground">
                            <th className="w-52 p-2 text-left font-medium">字段</th>
                            <th className="p-2 text-left font-medium">值</th>
                          </tr>
                        </thead>
                        <tbody>
                          {cdmFields.map(([key, value]) => (
                            <tr
                              key={key}
                              className={`border-b last:border-0 ${
                                invalidCdmFields.has(key) ? "bg-amber-100" : ""
                              }`}
                            >
                              <td className="p-2 font-mono text-[11px]">
                                {key}
                                {invalidCdmFields.has(key) && (
                                  <Badge variant="outline" className="ml-2 bg-white text-[10px]">
                                    待核查
                                  </Badge>
                                )}
                              </td>
                              <td className="p-2 font-mono text-[11px]">
                                {typeof value === "object"
                                  ? JSON.stringify(value)
                                  : String(value)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                <p className="text-xs text-muted-foreground">
                  复核时优先看：CDM 字段格式/取值是否正确，抽取字段是否来自原文，处置建议是否与风险阈值和物理插件结果一致。
                </p>

                <div className="flex justify-end">
                  <Button onClick={handleApproveManualReview} disabled={approving}>
                    <FileText className="mr-2 h-4 w-4" />
                    {approving ? "正在生成报告..." : "确认复核并生成报告"}
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* History table */}
      {taskHistory.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">历史任务</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="rounded-lg border overflow-hidden">
              <table className="w-full text-sm">
                <thead className="bg-muted/50">
                  <tr>
                    <th className="text-left p-3 font-medium">任务 ID</th>
                    <th className="text-left p-3 font-medium">类型</th>
                    <th className="text-left p-3 font-medium">状态</th>
                    <th className="text-left p-3 font-medium">时间</th>
                    <th className="p-3"></th>
                  </tr>
                </thead>
                <tbody>
                  {taskHistory.map((t) => {
                    const sc = STATUS_CONFIG[t.status];
                    return (
                      <tr
                        key={t.task_id}
                        className="border-t hover:bg-accent/50 cursor-pointer transition-colors"
                        onClick={() => {
                          setActiveTaskId(t.task_id);
                          navigate(`/monitor/${t.task_id}`);
                        }}
                      >
                        <td className="p-3 font-mono text-xs">{t.task_id.slice(0, 8)}...</td>
                        <td className="p-3">
                          {TASK_TYPE_OPTIONS.find((o) => o.value === t.task_type)?.label ??
                            t.task_type}
                        </td>
                        <td className="p-3">
                          <Badge className={`${sc.bgColor} ${sc.color} border-0`}>
                            {sc.label}
                          </Badge>
                        </td>
                        <td className="p-3 text-muted-foreground">
                          {new Date(t.created_at).toLocaleString("zh-CN")}
                        </td>
                        <td className="p-3">
                          <ArrowRight className="h-4 w-4 text-muted-foreground" />
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
