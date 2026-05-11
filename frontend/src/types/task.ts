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
  | "document_parsing"
  | "field_extraction"
  | "action_advisory"
  | "result_generation";

export type StepStatus = "wait" | "running" | "completed" | "failed";

export interface StepStatusInfo {
  status: StepStatus;
  started_at: string | null;
  finished_at: string | null;
  duration: number | null;
  error: string | null;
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
}

export interface EvidenceItem {
  field: string;
  source: string;
  page: number;
  paragraph: number;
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
  };
}

export interface APIResponse<T> {
  code: number;
  message: string;
  data: T;
}
