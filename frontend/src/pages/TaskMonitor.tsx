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
import { STATUS_CONFIG, TASK_TYPE_OPTIONS, POLLING_INTERVAL, POLLING_TIMEOUT } from "@/constants";
import type { TaskDetail } from "@/types/task";
import {
  RefreshCw,
  RotateCcw,
  Eye,
  Search,
  Clock,
  ArrowRight,
} from "lucide-react";
import { toast } from "sonner";

export function TaskMonitor() {
  const { taskId: urlTaskId } = useParams<{ taskId: string }>();
  const navigate = useNavigate();
  const currentTask = useTaskStore((s) => s.currentTask);
  const fetchTaskStatus = useTaskStore((s) => s.fetchTaskStatus);
  const retryTask = useTaskStore((s) => s.retryTask);
  const loadHistory = useTaskStore((s) => s.loadHistory);
  const taskHistory = useTaskStore((s) => s.taskHistory);

  const [searchId, setSearchId] = useState("");
  const [activeTaskId, setActiveTaskId] = useState(urlTaskId ?? "");
  const [loading, setLoading] = useState(false);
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
    [fetchTaskStatus],
  );

  // Auto-poll when taskId changes
  useEffect(() => {
    if (activeTaskId) {
      setLoading(true);
      fetchTaskStatus(activeTaskId).finally(() => setLoading(false));
      startPolling(activeTaskId);
    }
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [activeTaskId, fetchTaskStatus, startPolling]);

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

  const handleSearch = () => {
    if (searchId.trim()) {
      setActiveTaskId(searchId.trim());
      navigate(`/monitor/${searchId.trim()}`);
    }
  };

  const handleRetry = async () => {
    if (!activeTaskId) return;
    try {
      await retryTask(activeTaskId);
      toast.success("任务已重新提交");
      startPolling(activeTaskId);
    } catch {
      toast.error("重试失败");
    }
  };

  const handleManualRefresh = async () => {
    if (!activeTaskId) return;
    setLoading(true);
    try {
      await fetchTaskStatus(activeTaskId);
    } finally {
      setLoading(false);
    }
  };

  const task = currentTask as TaskDetail | null;
  const statusConfig = task ? STATUS_CONFIG[task.status] : null;

  const typeLabel =
    TASK_TYPE_OPTIONS.find((o) => o.value === task?.task_type)?.label ?? task?.task_type ?? "";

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
            </div>

            <Separator className="my-4" />

            {loading && !task.step_statuses ? (
              <div className="space-y-3">
                <Skeleton className="h-8 w-full" />
                <Skeleton className="h-8 w-3/4" />
                <Skeleton className="h-8 w-1/2" />
              </div>
            ) : (
              <StepTimeline stepStatuses={task.step_statuses} />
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
