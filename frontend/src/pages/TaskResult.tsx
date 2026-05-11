import { useEffect } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { FieldTable } from "@/components/FieldTable";
import { ActionCard } from "@/components/ActionCard";
import { EvidencePanel } from "@/components/EvidencePanel";
import { useTaskStore } from "@/store/useTaskStore";
import { STATUS_CONFIG, TASK_TYPE_OPTIONS, RECOMMENDATION_CONFIG } from "@/constants";
import { ArrowLeft, Download, Clock, ShieldAlert } from "lucide-react";
import { toast } from "sonner";

export function TaskResult() {
  const { taskId } = useParams<{ taskId: string }>();
  const navigate = useNavigate();
  const currentTask = useTaskStore((s) => s.currentTask);
  const taskResult = useTaskStore((s) => s.taskResult);
  const fetchTaskStatus = useTaskStore((s) => s.fetchTaskStatus);
  const fetchTaskResult = useTaskStore((s) => s.fetchTaskResult);

  useEffect(() => {
    if (taskId) {
      fetchTaskStatus(taskId);
      fetchTaskResult(taskId);
    }
  }, [taskId, fetchTaskStatus, fetchTaskResult]);

  if (!currentTask || !taskResult) {
    return (
      <div className="max-w-4xl mx-auto text-center py-20 text-muted-foreground">
        <ShieldAlert className="h-12 w-12 mx-auto mb-4" />
        <p>加载中或结果不可用</p>
        <Button variant="outline" className="mt-4" onClick={() => navigate(-1)}>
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

  const totalDuration = taskResult.summary.total_time_seconds;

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

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <Button variant="ghost" size="icon" onClick={() => navigate(-1)}>
            <ArrowLeft className="h-5 w-5" />
          </Button>
          <div>
            <h1 className="text-2xl font-bold tracking-tight">分析结果</h1>
            <p className="text-muted-foreground text-sm mt-0.5">
              任务 {taskId?.slice(0, 8)}... 的详细分析报告
            </p>
          </div>
        </div>
        <Button onClick={handleDownloadJSON}>
          <Download className="h-4 w-4 mr-2" />
          下载 JSON
        </Button>
      </div>

      {/* Summary card */}
      <Card>
        <CardContent className="pt-6">
          <div className="grid grid-cols-2 gap-6 md:grid-cols-4">
            <div>
              <p className="text-xs text-muted-foreground">任务类型</p>
              <p className="text-sm font-medium mt-1">{typeLabel}</p>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">总耗时</p>
              <div className="flex items-center gap-1 mt-1">
                <Clock className="h-4 w-4 text-muted-foreground" />
                <p className="text-sm font-medium">{totalDuration}s</p>
              </div>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">状态</p>
              <Badge
                className={`mt-1 ${statusConfig?.bgColor} ${statusConfig?.color} border-0`}
              >
                {statusConfig?.label ?? currentTask.status}
              </Badge>
            </div>
            <div>
              <p className="text-xs text-muted-foreground">核心结论</p>
              <Badge
                className={`mt-1 ${recConfig.bgColor} ${recConfig.color} border-0`}
              >
                {recConfig.label}
              </Badge>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Detail tabs */}
      <Tabs defaultValue="fields">
        <TabsList className="w-full justify-start">
          <TabsTrigger value="fields">抽取字段</TabsTrigger>
          <TabsTrigger value="action">处置建议</TabsTrigger>
          <TabsTrigger value="evidence">证据映射</TabsTrigger>
        </TabsList>

        <TabsContent value="fields" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">结构化字段</CardTitle>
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
          <Card>
            <CardHeader>
              <CardTitle className="text-base">证据来源映射</CardTitle>
            </CardHeader>
            <CardContent>
              <EvidencePanel evidenceMap={taskResult.evidence_map} />
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>
    </div>
  );
}
