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
  pending: { label: "待执行", color: "text-blue-700", bgColor: "bg-blue-100" },
  running: { label: "执行中", color: "text-orange-700", bgColor: "bg-orange-100" },
  completed: { label: "已完成", color: "text-green-700", bgColor: "bg-green-100" },
  failed: { label: "失败", color: "text-red-700", bgColor: "bg-red-100" },
  manual_review: {
    label: "人工复核",
    color: "text-purple-700",
    bgColor: "bg-purple-100",
  },
};

export const RECOMMENDATION_CONFIG: Record<
  string,
  { label: string; color: string; bgColor: string }
> = {
  continue_observe: { label: "继续观测", color: "text-blue-700", bgColor: "bg-blue-100" },
  orbit_maintain: { label: "轨道维持", color: "text-yellow-700", bgColor: "bg-yellow-100" },
  immediate_evade: { label: "立即规避", color: "text-red-700", bgColor: "bg-red-100" },
  manual_review: { label: "人工复核", color: "text-orange-700", bgColor: "bg-orange-100" },
};

export const POLLING_INTERVAL = 3000;
export const POLLING_TIMEOUT = 600000;
export const COLLISION_PROB_THRESHOLD = 0.001;
