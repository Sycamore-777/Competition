export type TaskType =
  | "document_parse"
  | "collision_analysis"
  | "action_advisory"
  | "comprehensive";

export type TaskStatus =
  | "pending"
  | "running"
  | "completed"
  | "failed"
  | "manual_review";

export type StepName =
  | "context_loading"
  | "planning"
  | "document_parsing"
  | "field_extraction"
  | "action_advisory"
  | "report_generation"
  | "result_generation"
  | "manual_review"
  | "finalization";

export type StepStatus = "wait" | "running" | "completed" | "failed";

export interface StepStatusInfo {
  status: StepStatus;
  started_at?: string | null;
  finished_at?: string | null;
  duration?: number | null;
  error?: string | null;
  metadata?: Record<string, unknown>;
}

export interface FileInfo {
  original_name: string;
  stored_path: string;
  file_type: string;
  size: number;
}

export interface StrategyConfig {
  auto_retry: boolean;
  max_retries: number;
  timeout: number;
  precision: "standard" | "high";
}

export interface TaskSummary {
  task_id: string;
  task_type: TaskType;
  status: TaskStatus;
  current_step: StepName | null;
  created_at: string;
  updated_at: string;
}

export interface TaskCreateResponse {
  task_id: string;
  status: TaskStatus;
  created_at: string;
}

export interface TaskRetryResponse {
  task_id: string;
  status: TaskStatus;
  retry_count: number;
  message: string;
}

export interface TaskDetail extends TaskSummary {
  step_statuses: Record<StepName, StepStatusInfo>;
  input_files: FileInfo[];
  input_url: string | null;
  strategy_config: StrategyConfig | null;
  retry_count: number;
  error_message: string | null;
}

export interface ExtractedField {
  name: string;
  value: string | number;
  unit: string;
}

export interface MatchedRule {
  rule_id: string;
  rule_name: string;
  condition: string;
  threshold: string;
  actual: string;
}

export interface MultiAgentEval {
  risk_assessment: {
    score: number;
    level: string;
    detail: string;
  };
  constraint_check: {
    pass: boolean;
    violations: string[];
    fuel_remaining: string;
    maneuver_capability: string;
  };
  strategy_match: {
    strategy: string;
    priority: string;
    estimated_dv: string;
  };
  consensus: {
    agreement: number;
    dissenting_agents: number;
    final_decision: string;
  };
}

export interface ActionRecommendation {
  recommendation_type: string;
  confidence: number;
  reasoning: string;
  matched_rules: MatchedRule[];
  multi_agent_eval: MultiAgentEval | null;
  skill_pack?: Record<string, unknown> | null;
  skill_profile?: Record<string, unknown> | null;
  validation_harness?: Record<string, unknown> | null;
  mineru_quality?: Record<string, unknown> | null;
  plugin_status?: string | null;
  plugin_status_label?: string | null;
  plugin_error?: string | null;
  plugin_analysis_report?: string | null;
  plugin_physics_check?: Record<string, unknown> | null;
  plugin_final_suggestion?: string | null;
  plugin_commander_summary?: string | null;
  plugin_llm_usage?: Array<Record<string, unknown>> | null;
  plugin_llm_error?: string | null;
  manual_review_required?: boolean;
  manual_review_reason?: string | null;
}

export interface EvidenceItem {
  field: string;
  source: string;
  page: number;
  paragraph: number;
  text?: string | null;
  confidence?: number | null;
}

export interface MissingInfoWarning {
  type: "missing_fields" | "low_confidence";
  fields?: string[];
  reason?: string;
  confidence?: number;
  hint?: string;
}

export interface TaskResult {
  task_id: string;
  extracted_fields: ExtractedField[];
  action_recommendation: ActionRecommendation;
  evidence_map: EvidenceItem[];
  report_path: string | null;
  summary: {
    title: string;
    event_id: string;
    conclusion: string;
    confidence: number;
    total_time_seconds: number;
    generated_at: string;
    missing_info?: {
      warnings: MissingInfoWarning[];
    } | null;
    has_missing?: boolean;
  };
  report_markdown: string | null;
  agent_trace_summary: {
    plan_id?: string;
    tool_call_count?: number;
    manual_review?: boolean;
  } | null;
}

export interface AgentPlanStep {
  step_name: string;
  tool: string;
  description: string;
  required: boolean;
}

export interface AgentToolCall {
  tool_call_id: string;
  plan_id: string;
  tool_name: string;
  step_name: string;
  input_summary: Record<string, unknown>;
  output_summary: Record<string, unknown>;
  status: "running" | "completed" | "failed";
  duration: number | null;
  error: string | null;
}

export interface AgentState {
  task_id: string;
  status: TaskStatus;
  plan: {
    plan_id: string;
    model: string;
    goal: string;
    steps: AgentPlanStep[];
  } | null;
  steps: Record<string, StepStatusInfo>;
  tool_calls: AgentToolCall[];
  artifacts: Array<{
    artifact_id: string;
    artifact_type: string;
    name: string;
    ref: string | null;
    storage_path: string | null;
    summary: Record<string, unknown>;
  }>;
  errors: string[];
  manual_review: {
    reason: string;
    detail: Record<string, unknown>;
    status: string;
  } | null;
}

export interface APIResponse<T> {
  code: number;
  message: string;
  data: T;
}
