import type { StepName, TaskStatus, TaskType } from "@/types/task";

export const STEP_LABELS: Record<StepName, string> = {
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

export const STEP_ORDER: StepName[] = [
  "context_loading",
  "planning",
  "document_parsing",
  "field_extraction",
  "action_advisory",
  "report_generation",
  "result_generation",
  "manual_review",
  "finalization",
];

export const TASK_TYPE_OPTIONS: { value: TaskType; label: string }[] = [
  { value: "document_parse", label: "文档解析" },
  { value: "collision_analysis", label: "碰撞预警分析" },
  { value: "action_advisory", label: "处置建议生成" },
  { value: "comprehensive", label: "综合分析" },
];

export const STATUS_CONFIG: Record<
  TaskStatus,
  { label: string; color: string; bgColor: string }
> = {
  pending: { label: "待执行", color: "text-chart-5", bgColor: "bg-chart-5/15" },
  running: { label: "执行中", color: "text-primary", bgColor: "bg-primary/15" },
  completed: { label: "已完成", color: "text-accent", bgColor: "bg-accent/15" },
  failed: { label: "失败", color: "text-destructive", bgColor: "bg-destructive/15" },
  manual_review: {
    label: "待补充",
    color: "text-primary",
    bgColor: "bg-primary/15",
  },
};

export const RECOMMENDATION_CONFIG: Record<
  string,
  { label: string; color: string; bgColor: string }
> = {
  continue_observe: { label: "继续观测", color: "text-chart-5", bgColor: "bg-chart-5/15" },
  orbit_maintain: { label: "轨道维持", color: "text-primary", bgColor: "bg-primary/15" },
  immediate_evade: { label: "立即规避", color: "text-destructive", bgColor: "bg-destructive/15" },
  manual_review: { label: "待补充", color: "text-primary", bgColor: "bg-primary/15" },
  data_conflict_review: { label: "数据冲突", color: "text-destructive", bgColor: "bg-destructive/15" },
  data_insufficient: { label: "数据不足", color: "text-muted-foreground", bgColor: "bg-muted" },
};

export const POLLING_INTERVAL = 3000;
export const POLLING_TIMEOUT = 600000;
export const COLLISION_PROB_THRESHOLD = 0.001;
