import { useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FieldTable } from "@/components/FieldTable";
import { ActionCard } from "@/components/ActionCard";
import { EvidencePanel } from "@/components/EvidencePanel";
import { MarkdownReport } from "@/components/MarkdownReport";
import { useTaskStore } from "@/store/useTaskStore";
import { STATUS_CONFIG, TASK_TYPE_OPTIONS, RECOMMENDATION_CONFIG } from "@/constants";
import type { MissingInfoWarning } from "@/types/task";
import { ArrowLeft, Download, Clock, ShieldAlert, FileText, Activity, Target, AlertTriangle } from "lucide-react";
import { toast } from "sonner";

const prettyJson = (value: unknown) => JSON.stringify(value ?? {}, null, 2);
const compactJson = (value: unknown, max = 140) => {
  const text = JSON.stringify(value ?? {});
  return text.length > max ? `${text.slice(0, max)}...` : text;
};

export function TaskResult() {
  const { taskId } = useParams<{ taskId: string }>();
  const navigate = useNavigate();
  const currentTask = useTaskStore((s) => s.currentTask);
  const taskResult = useTaskStore((s) => s.taskResult);
  const agentState = useTaskStore((s) => s.agentState);
  const fetchTaskStatus = useTaskStore((s) => s.fetchTaskStatus);
  const fetchTaskResult = useTaskStore((s) => s.fetchTaskResult);
  const fetchAgentState = useTaskStore((s) => s.fetchAgentState);

  useEffect(() => {
    if (taskId) {
      fetchTaskStatus(taskId);
      fetchTaskResult(taskId);
      fetchAgentState(taskId).catch(() => undefined);
    }
  }, [taskId, fetchTaskStatus, fetchTaskResult, fetchAgentState]);

  if (!currentTask || !taskResult) {
    return (
      <div className="max-w-4xl mx-auto text-center py-20 text-muted-foreground">
        <div className="relative inline-flex">
          <ShieldAlert className="relative h-12 w-12 mx-auto mb-4 text-primary/70" />
        </div>
        <p className="font-mono">加载中或结果不可用</p>
        <Button variant="outline" className="mt-4 border border-border" onClick={() => navigate(-1)}>
          返回
        </Button>
      </div>
    );
  }

  const statusConfig = STATUS_CONFIG[currentTask.status];
  const typeLabel =
    TASK_TYPE_OPTIONS.find((o) => o.value === currentTask.task_type)?.label ??
    currentTask.task_type;

  const recConfig =
    RECOMMENDATION_CONFIG[taskResult.action_recommendation.recommendation_type] ??
    RECOMMENDATION_CONFIG.manual_review;

  const fallbackDuration = Math.max(
    0,
    Math.round(
      (new Date(currentTask.updated_at).getTime() - new Date(currentTask.created_at).getTime()) /
        1000,
    ),
  );
  const totalDuration =
    Number(taskResult.summary.total_time_seconds) > 0
      ? Number(taskResult.summary.total_time_seconds)
      : fallbackDuration;
  const handleDownloadJSON = () => {
    const blob = new Blob([JSON.stringify(taskResult, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `report-${taskId}.json`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("JSON 报告已下载");
  };

  const handleDownloadMarkdown = () => {
    const markdown = taskResult.report_markdown;
    if (!markdown) {
      toast.error("暂无可下载的分析简报");
      return;
    }
    const blob = new Blob([markdown], {
      type: "text/markdown;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `brief-${taskId}.md`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("分析简报已下载");
  };

  const handleDownloadRunLog = () => {
    if (!agentState) {
      toast.error("暂无运行日志");
      return;
    }
    const blob = new Blob([JSON.stringify(agentState, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `run-log-${taskId}.json`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("运行日志已下载");
  };

  const stepEntries = agentState ? Object.entries(agentState.steps) : [];
  const planningUsage = agentState?.steps?.planning?.metadata?.llm_usage as
    | Record<string, unknown>
    | undefined;
  const toolTokenLogs = (agentState?.tool_calls ?? []).flatMap((call) => {
    const logs = call.output_summary.token_usage;
    return Array.isArray(logs)
      ? logs.map((log) => ({ call, log: log as Record<string, unknown> }))
      : [];
  });

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      <div className="panel crosshair-corners p-5">
      <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="icon" className="border border-border" onClick={() => navigate(-1)}>
            <ArrowLeft className="h-5 w-5" />
          </Button>
          <div>
            <h1 className="display text-2xl font-medium leading-none">分析结果</h1>
            <p className="mono-label mt-2">
              TASK · {taskId?.slice(0, 8)}… · BRIEF / EVIDENCE / LOG
            </p>
          </div>
        </div>
        <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={handleDownloadMarkdown}>
          <FileText className="mr-2 h-4 w-4" />
          下载简报
        </Button>
        <Button onClick={handleDownloadJSON}>
          <Download className="h-4 w-4 mr-2" />
          下载 JSON
        </Button>
        </div>
      </div>
      </div>

      {/* Summary card — 仪器读数网格 */}
      <Card className="panel">
        <CardContent className="p-0">
          <div className="grid divide-y divide-border md:grid-cols-4 md:divide-x md:divide-y-0">
            <div className="p-4">
              <p className="mono-label">任务类型</p>
              <p className="mt-2 font-mono text-sm font-semibold text-primary">{typeLabel}</p>
            </div>
            <div className="p-4">
              <p className="mono-label">总耗时</p>
              <div className="mt-2 flex items-center gap-1.5">
                <Clock className="h-4 w-4 text-muted-foreground" />
                <p className="font-mono text-sm font-semibold">{totalDuration}s</p>
              </div>
            </div>
            <div className="p-4">
              <p className="mono-label">状态</p>
              <div className="mt-2 flex items-center gap-2">
                <span className={`led ${statusConfig?.color ?? "text-muted-foreground"}`} />
                <span className={`font-mono text-sm font-semibold ${statusConfig?.color ?? ""}`}>
                  {statusConfig?.label ?? currentTask.status}
                </span>
              </div>
            </div>
            <div className="p-4">
              <p className="mono-label">核心结论</p>
              <div className="mt-2 flex items-center gap-2">
                <span className={`led ${recConfig.color}`} />
                <span className={`font-mono text-sm font-semibold ${recConfig.color}`}>
                  {recConfig.label}
                </span>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Missing info warning banner (替代人工复核, 友好提示用户补充) */}
      {taskResult.summary.missing_info?.warnings &&
        taskResult.summary.missing_info.warnings.length > 0 && (
        <Card className="border-l-2 border-l-primary border-border bg-primary/5">
          <CardContent className="p-4">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
              <div className="flex-1 space-y-1.5 text-sm">
                <p className="font-semibold text-primary">部分信息需要您补充</p>
                {taskResult.summary.missing_info.warnings.map((w: MissingInfoWarning, i: number) => (
                  <div key={i} className="text-foreground/90">
                    {w.type === "missing_fields" && w.fields && w.fields.length > 0 && (
                      <p className="font-mono text-[13px]">缺失字段：{w.fields.join("、")}</p>
                    )}
                    {w.type === "low_confidence" && w.reason && <p className="font-mono text-[13px]">{w.reason}</p>}
                    {w.hint && <p className="mono-label opacity-90">提示：{w.hint}</p>}
                  </div>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {/* Detail tabs */}
      <Tabs defaultValue="brief">
        <TabsList className="w-full justify-start border border-border bg-card p-1">
          <TabsTrigger value="brief">分析简报</TabsTrigger>
          <TabsTrigger value="fields">关键信息</TabsTrigger>
          <TabsTrigger value="action">处置建议</TabsTrigger>
          <TabsTrigger value="evidence">证据映射</TabsTrigger>
          <TabsTrigger value="logs">运行日志</TabsTrigger>
        </TabsList>

        <TabsContent value="brief" className="mt-4">
          <Card className="panel">
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="display flex items-center gap-2 text-lg">
                  <FileText className="h-4 w-4 text-primary" />
                  分析简报
                </CardTitle>
                <Button variant="outline" size="sm" onClick={handleDownloadMarkdown}>
                  <Download className="mr-2 h-4 w-4" />
                  下载简报
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              <MarkdownReport markdown={taskResult.report_markdown} />
              {taskResult.agent_trace_summary && (
                <div className="mt-4 border border-border bg-muted/40 p-3">
                  <p className="mono-label">plan · {taskResult.agent_trace_summary.plan_id ?? "-"} · tool calls · {taskResult.agent_trace_summary.tool_call_count ?? 0}</p>
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="fields" className="mt-4">
          <Card className="panel">
            <CardHeader>
              <CardTitle className="display flex items-center gap-2 text-lg">
                <Target className="h-4 w-4 text-primary" />
                结构化关键信息
              </CardTitle>
            </CardHeader>
            <CardContent>
              <FieldTable fields={taskResult.extracted_fields} />
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="action" className="mt-4">
          <ActionCard recommendation={taskResult.action_recommendation} />
        </TabsContent>

        <TabsContent value="evidence" className="mt-4">
          <Card className="panel">
            <CardHeader>
              <CardTitle className="display flex items-center gap-2 text-lg">
                <Activity className="h-4 w-4 text-primary" />
                证据来源映射
              </CardTitle>
            </CardHeader>
            <CardContent>
              <EvidencePanel evidenceMap={taskResult.evidence_map} />
            </CardContent>
          </Card>
        </TabsContent>

        <TabsContent value="logs" className="mt-4">
          <Card className="panel">
            <CardHeader>
              <div className="flex items-center justify-between">
                <CardTitle className="display text-lg">运行日志</CardTitle>
                <Button variant="outline" size="sm" onClick={handleDownloadRunLog}>
                  <Download className="mr-2 h-4 w-4" />
                  下载日志
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-6">
              {!agentState ? (
                <p className="text-sm text-muted-foreground">暂无运行日志</p>
              ) : (
                <>
                  <div className="grid gap-px border border-border bg-border md:grid-cols-4">
                    <div className="bg-card p-3">
                      <p className="mono-label">Plan ID</p>
                      <p className="mt-1 break-all font-mono text-xs text-primary">
                        {agentState.plan?.plan_id ?? "-"}
                      </p>
                    </div>
                    <div className="bg-card p-3">
                      <p className="mono-label">模型</p>
                      <p className="mt-1 font-mono text-xs">{agentState.plan?.model ?? "-"}</p>
                    </div>
                    <div className="bg-card p-3">
                      <p className="mono-label">工具调用</p>
                      <p className="mt-1 font-mono text-sm font-semibold">{agentState.tool_calls.length}</p>
                    </div>
                    <div className="bg-card p-3">
                      <p className="mono-label">产物</p>
                      <p className="mt-1 font-mono text-sm font-semibold">{agentState.artifacts.length}</p>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="text-sm font-medium">步骤耗时</p>
                    <div className="rounded-md border overflow-hidden">
                      <table className="w-full text-xs">
                        <thead className="bg-muted/50">
                          <tr>
                            <th className="p-2 text-left font-medium">步骤</th>
                            <th className="p-2 text-left font-medium">状态</th>
                            <th className="p-2 text-left font-medium">耗时</th>
                            <th className="p-2 text-left font-medium">开始</th>
                            <th className="p-2 text-left font-medium">结束</th>
                            <th className="p-2 text-left font-medium">详情</th>
                          </tr>
                        </thead>
                        <tbody>
                          {stepEntries.map(([name, step]) => (
                            <tr key={name} className="border-t align-top">
                              <td className="p-2 font-mono">{name}</td>
                              <td className="p-2">
                                <Badge variant="outline">{step.status}</Badge>
                              </td>
                              <td className="p-2">{step.duration ?? "-"}s</td>
                              <td className="p-2 font-mono">{step.started_at?.slice(11, 19) ?? "-"}</td>
                              <td className="p-2 font-mono">{step.finished_at?.slice(11, 19) ?? "-"}</td>
                              <td className="p-2">
                                {step.metadata ? (
                                  <details>
                                    <summary className="cursor-pointer text-primary">查看元数据</summary>
                                    <pre className="mt-2 max-h-64 max-w-full overflow-auto whitespace-pre rounded bg-muted p-3 font-mono text-[11px] leading-5">
                                      {prettyJson(step.metadata)}
                                    </pre>
                                  </details>
                                ) : (
                                  "-"
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="text-sm font-medium">精确 Token Usage</p>
                    <div className="rounded-md border overflow-hidden">
                      <table className="w-full text-xs">
                        <thead className="bg-muted/50">
                          <tr>
                            <th className="p-2 text-left font-medium">来源</th>
                            <th className="p-2 text-left font-medium">模型</th>
                            <th className="p-2 text-left font-medium">输入 tokens</th>
                            <th className="p-2 text-left font-medium">输出 tokens</th>
                            <th className="p-2 text-left font-medium">总 tokens</th>
                            <th className="p-2 text-left font-medium">耗时</th>
                          </tr>
                        </thead>
                        <tbody>
                          {planningUsage && (
                            <tr className="border-t">
                              <td className="p-2">main-agent.planner</td>
                              <td className="p-2">
                                {String(agentState.steps.planning.metadata?.llm_model ?? agentState.plan?.model ?? "-")}
                              </td>
                              <td className="p-2">{String(planningUsage.prompt_tokens ?? "-")}</td>
                              <td className="p-2">{String(planningUsage.completion_tokens ?? "-")}</td>
                              <td className="p-2">{String(planningUsage.total_tokens ?? "-")}</td>
                              <td className="p-2">{agentState.steps.planning.duration ?? "-"}s</td>
                            </tr>
                          )}
                          {toolTokenLogs.map(({ call, log }, index) => (
                            <tr key={`${call.tool_call_id}-${index}`} className="border-t">
                              <td className="p-2">{String(log.source ?? call.tool_name)}</td>
                              <td className="p-2">{String(log.model ?? "-")}</td>
                              <td className="p-2">{String(log.prompt_tokens ?? "-")}</td>
                              <td className="p-2">{String(log.completion_tokens ?? "-")}</td>
                              <td className="p-2">{String(log.total_tokens ?? "-")}</td>
                              <td className="p-2">{String(log.duration ?? call.duration ?? "-")}s</td>
                            </tr>
                          ))}
                          {!planningUsage && toolTokenLogs.length === 0 && (
                            <tr className="border-t">
                              <td className="p-3 text-muted-foreground" colSpan={6}>
                                未记录到 LLM token usage。非 LLM 工具不会产生 token。
                              </td>
                            </tr>
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="mono-label">工具调用明细</p>
                    <div className="space-y-3">
                      {agentState.tool_calls.map((call) => (
                        <div key={call.tool_call_id} className="border border-border bg-card p-3">
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            <Badge variant="outline" className="font-mono text-primary">
                              {call.tool_name}
                            </Badge>
                            <span className="text-muted-foreground">步骤:</span>
                            <span className="font-mono">{call.step_name}</span>
                            <span className="text-muted-foreground">状态:</span>
                            <span className="font-mono">{call.status}</span>
                            <span className="text-muted-foreground">耗时:</span>
                            <span className="font-mono">{call.duration ?? "-"}s</span>
                            <span className="ml-auto break-all font-mono text-muted-foreground/70">
                              {call.tool_call_id}
                            </span>
                          </div>
                          <div className="mt-3 grid gap-px border border-border bg-border text-xs md:grid-cols-2">
                            <div className="bg-muted/60 p-2">
                              <p className="mono-label mb-1">输入摘要</p>
                              <p className="break-words font-mono text-muted-foreground">
                                {compactJson(call.input_summary)}
                              </p>
                            </div>
                            <div className="bg-muted/60 p-2">
                              <p className="mono-label mb-1">输出摘要</p>
                              <p className="break-words font-mono text-muted-foreground">
                                {compactJson(call.output_summary)}
                              </p>
                            </div>
                          </div>
                          <details className="mt-3 text-xs">
                            <summary className="mono-label cursor-pointer text-primary hover:opacity-80">查看完整输入 / 输出 JSON</summary>
                            <div className="mt-2 grid gap-px border border-border bg-border md:grid-cols-2">
                              <pre className="max-h-72 max-w-full overflow-auto whitespace-pre bg-muted/60 p-3 font-mono text-[11px] leading-5">
                                {prettyJson(call.input_summary)}
                              </pre>
                              <pre className="max-h-72 max-w-full overflow-auto whitespace-pre bg-muted/60 p-3 font-mono text-[11px] leading-5">
                                {prettyJson(call.output_summary)}
                              </pre>
                            </div>
                          </details>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-2">
                    <p className="mono-label">产物与复核</p>
                    <pre className="max-h-96 overflow-auto border border-border bg-muted/60 p-3 text-xs leading-6">
                      {JSON.stringify(
                        {
                          artifacts: agentState.artifacts,
                          manual_review: agentState.manual_review,
                          errors: agentState.errors,
                        },
                        null,
                        2,
                      )}
                    </pre>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
