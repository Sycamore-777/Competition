import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import type { ActionRecommendation } from "@/types/task";
import { RECOMMENDATION_CONFIG } from "@/constants";
import { Activity, FileSearch, ShieldCheck, Workflow } from "lucide-react";

interface ActionCardProps {
  recommendation: ActionRecommendation;
}

function formatPhysicsValue(value: unknown, fallback = "未知") {
  if (value === null || value === undefined || value === "") {
    return fallback;
  }
  if (typeof value === "number") {
    return Number.isFinite(value) ? value.toLocaleString("zh-CN") : fallback;
  }
  return String(value);
}

function formatStatus(value: unknown) {
  const status = String(value ?? "");
  const labels: Record<string, string> = {
    skipped: "未执行 SGP4",
    consistent: "一致",
    conflict: "数据冲突",
    unavailable: "不可用",
    insufficient_data: "数据不足",
  };
  return labels[status] ?? formatPhysicsValue(value);
}

function formatPercent(value: unknown) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "未知";
  }
  return `${(value * 100).toFixed(0)}%`;
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null;
}

function asRecords(value: unknown): Array<Record<string, unknown>> {
  return Array.isArray(value)
    ? value.filter((item): item is Record<string, unknown> => !!asRecord(item))
    : [];
}

export function ActionCard({ recommendation }: ActionCardProps) {
  const config =
    RECOMMENDATION_CONFIG[recommendation.recommendation_type] ??
    RECOMMENDATION_CONFIG.manual_review;
  const physicsCheck = recommendation.plugin_physics_check;
  const physicsMessage = physicsCheck?.message
    ? String(physicsCheck.message)
    : null;
  const hasPhysicsDelta =
    (physicsCheck?.status === "consistent" || physicsCheck?.status === "conflict") &&
    (physicsCheck?.distance_delta_m !== undefined ||
      physicsCheck?.tca_delta_seconds !== undefined);
  const mineruQuality = asRecord(recommendation.mineru_quality);
  const skillPack = asRecord(recommendation.skill_pack);
  const harness = asRecord(recommendation.validation_harness);
  const harnessSummary = asRecord(harness?.summary);
  const harnessRuns = asRecords(harness?.runs);
  const pipelineAttempts = asRecords(mineruQuality?.pipeline_attempts);
  const sgp4Run = harnessRuns.find((run) => run.check_id === "sgp4_physics");
  const shouldShowValidation =
    skillPack || mineruQuality || harnessRuns.length > 0 || physicsCheck || recommendation.plugin_status;
  const sgp4Status = sgp4Run?.status ?? physicsCheck?.status ?? recommendation.plugin_status;
  const sgp4Message = sgp4Run?.message ?? physicsMessage ?? recommendation.plugin_error;

  return (
    <Card className="panel">
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="display text-lg">处置判读</CardTitle>
          <div className={`flex items-center gap-2 border px-2.5 py-1 ${config.bgColor}`}>
            <span className={`led ${config.color}`} />
            <span className={`font-mono text-xs font-semibold ${config.color}`}>
              {config.label}
            </span>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid gap-3 border border-border bg-muted/30 p-3 md:grid-cols-[160px_1fr]">
          <div>
            <p className="mono-label">判读置信度</p>
            <p className="mt-2 font-mono text-2xl font-semibold">
              {(recommendation.confidence * 100).toFixed(0)}%
            </p>
            <Progress value={recommendation.confidence * 100} className="mt-2" />
          </div>
          <div>
            <p className="mono-label mb-1">判断依据</p>
            <p className="font-mono text-[13px] leading-6">{recommendation.reasoning}</p>
          </div>
        </div>

        {shouldShowValidation && (
          <div>
            <div className="mb-2 flex items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-accent" />
              <p className="mono-label">校验与可信度</p>
            </div>
            <div className="grid gap-px border border-border bg-border md:grid-cols-4">
              {skillPack && (
                <div className="bg-card p-3">
                  <div className="flex items-center gap-2">
                    <Workflow className="h-4 w-4 text-accent" />
                    <p className="font-mono text-xs font-medium">Skill Pack</p>
                    <Badge variant="outline" className="ml-auto font-mono">
                      {String(skillPack.version ?? "v1")}
                    </Badge>
                  </div>
                  <p className="mt-2 font-mono text-[11px] text-muted-foreground">
                    {String(skillPack.pack_id ?? "collision-warning-cdm")}
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                    契约 {Array.isArray(skillPack.tool_contracts) ? skillPack.tool_contracts.length : 0} · 样例{" "}
                    {Array.isArray(skillPack.examples) ? skillPack.examples.length : 0}
                  </p>
                </div>
              )}

              {mineruQuality && (
                <div className="bg-card p-3">
                  <div className="flex items-center gap-2">
                    <FileSearch className="h-4 w-4 text-primary" />
                    <p className="font-mono text-xs font-medium">MinerU PDF</p>
                    <Badge variant="outline" className="ml-auto font-mono">
                      {String(mineruQuality.quality_grade ?? "未知")}
                    </Badge>
                  </div>
                  <p className="mt-2 font-mono text-[11px] text-muted-foreground">
                    字段 {formatPercent(mineruQuality.field_coverage)} · 证据 {formatPercent(mineruQuality.evidence_coverage)}
                  </p>
                  {Boolean(mineruQuality.recovery_summary) && (
                    <p className="mt-1 font-mono text-[11px] leading-5 text-muted-foreground">
                      {String(mineruQuality.recovery_summary)}
                    </p>
                  )}
                  {pipelineAttempts.length > 0 && (
                    <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                      {pipelineAttempts.map((attempt) => String(attempt.stage)).join(" > ")}
                    </p>
                  )}
                </div>
              )}

              {harnessRuns.length > 0 && (
                <div className="bg-card p-3">
                  <div className="flex items-center gap-2">
                    <Activity className="h-4 w-4 text-accent" />
                    <p className="font-mono text-xs font-medium">Harness</p>
                    <Badge variant="outline" className="ml-auto font-mono">
                      {String(harnessSummary?.overall_status ?? "unknown")}
                    </Badge>
                  </div>
                  <p className="mt-2 font-mono text-[11px] text-muted-foreground">
                    {String(harnessSummary?.executed_checks ?? "-")} / {String(harnessSummary?.total_checks ?? "-")} checks
                  </p>
                  <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                    {harnessRuns.map((run) => `${String(run.check_id)}:${String(run.status)}`).join(" · ")}
                  </p>
                </div>
              )}

              {(sgp4Status || sgp4Message) && (
                <div className="bg-card p-3">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="h-4 w-4 text-primary" />
                    <p className="font-mono text-xs font-medium">SGP4</p>
                    <Badge variant="outline" className="ml-auto font-mono">
                      {formatStatus(sgp4Status)}
                    </Badge>
                  </div>
                  {sgp4Message && (
                    <p className="mt-2 font-mono text-[11px] leading-5 text-muted-foreground">
                      {String(sgp4Message)}
                    </p>
                  )}
                  {hasPhysicsDelta && (
                    <p className="mt-1 font-mono text-[11px] text-muted-foreground">
                      距离差 {formatPhysicsValue(physicsCheck?.distance_delta_m)} m · TCA 差异 {formatPhysicsValue(physicsCheck?.tca_delta_seconds)} s
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>
        )}

        {(recommendation.plugin_error || recommendation.plugin_llm_error) && (
          <div className="border border-border bg-muted/40 p-3">
            <p className="mono-label mb-1">降级说明</p>
            {recommendation.plugin_error && (
              <p className="break-words font-mono text-xs leading-5 text-muted-foreground">
                {recommendation.plugin_error}
              </p>
            )}
            {recommendation.plugin_llm_error && (
              <p className="break-words font-mono text-xs leading-5 text-muted-foreground">
                {recommendation.plugin_llm_error}
              </p>
            )}
          </div>
        )}

        {recommendation.matched_rules.length > 0 && (
          <>
            <Separator />
            <div>
              <p className="mono-label mb-2">命中规则</p>
              <div className="space-y-2">
                {recommendation.matched_rules.map((rule) => (
                  <div
                    key={rule.rule_id}
                    className="flex items-center gap-3 border border-border bg-card p-3"
                  >
                    <Badge variant="outline" className="shrink-0 font-mono text-primary">
                      {rule.rule_id}
                    </Badge>
                    <div className="flex-1 min-w-0">
                      <p className="font-mono text-sm font-medium">{rule.rule_name}</p>
                      <p className="mt-1 font-mono text-xs text-muted-foreground">
                        条件: {rule.condition} | 阈值: {rule.threshold} | 实际:{" "}
                        {rule.actual}
                      </p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}

        {recommendation.multi_agent_eval && (
          <>
            <Separator />
            <div>
              <p className="mono-label mb-2">多智能体评估</p>
              <div className="grid grid-cols-2 gap-px border border-border bg-border">
                <div className="bg-card p-3">
                  <p className="mono-label">风险评估</p>
                  <p className="mt-1 font-mono text-sm font-medium">
                    等级: {recommendation.multi_agent_eval.risk_assessment.level} |{" "}
                    得分: {recommendation.multi_agent_eval.risk_assessment.score}
                  </p>
                </div>
                <div className="bg-card p-3">
                  <p className="mono-label">约束核查</p>
                  <p className="mt-1 font-mono text-sm font-medium">
                    {recommendation.multi_agent_eval.constraint_check.pass
                      ? "通过"
                      : "不通过"}{" "}
                    | 燃料: {recommendation.multi_agent_eval.constraint_check.fuel_remaining}
                  </p>
                </div>
                <div className="bg-card p-3">
                  <p className="mono-label">策略匹配</p>
                  <p className="mt-1 font-mono text-sm font-medium">
                    {recommendation.multi_agent_eval.strategy_match.strategy} |{" "}
                    优先级: {recommendation.multi_agent_eval.strategy_match.priority}
                  </p>
                </div>
                <div className="bg-card p-3">
                  <p className="mono-label">共识决策</p>
                  <p className="mt-1 font-mono text-sm font-medium">
                    一致性: {(recommendation.multi_agent_eval.consensus.agreement * 100).toFixed(0)}%
                  </p>
                </div>
              </div>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  );
}
