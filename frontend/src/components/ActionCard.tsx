import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import { Separator } from "@/components/ui/separator";
import type { ActionRecommendation } from "@/types/task";
import { RECOMMENDATION_CONFIG } from "@/constants";
import { AlertTriangle, CheckCircle2, FileSearch, ShieldCheck } from "lucide-react";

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

function formatPhysicsStatus(value: unknown) {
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
  const harness = asRecord(recommendation.validation_harness);
  const harnessSummary = asRecord(harness?.summary);
  const harnessRuns = asRecords(harness?.runs);
  const pipelineAttempts = asRecords(mineruQuality?.pipeline_attempts);

  return (
    <Card className="panel">
      <CardHeader>
        <div className="flex items-center justify-between">
          <CardTitle className="display text-lg">处置建议</CardTitle>
          <div className={`flex items-center gap-2 border px-2.5 py-1 ${config.bgColor}`}>
            <span className={`led ${config.color}`} />
            <span className={`font-mono text-xs font-semibold ${config.color}`}>
              {config.label}
            </span>
          </div>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        <div>
          <p className="mono-label mb-1">置信度</p>
          <div className="flex items-center gap-3">
            <Progress value={recommendation.confidence * 100} className="flex-1" />
            <span className="font-mono text-sm font-semibold w-12 text-right">
              {(recommendation.confidence * 100).toFixed(0)}%
            </span>
          </div>
        </div>

        <div>
          <p className="mono-label mb-1">建议理由</p>
          <p className="font-mono text-[13px] leading-6">{recommendation.reasoning}</p>
        </div>

        {mineruQuality && (
          <div className="border border-border bg-muted/40 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <FileSearch className="h-4 w-4 text-primary" />
              <span className="font-mono text-sm font-medium">MinerU 解析质量</span>
              <Badge variant="outline" className="font-mono">
                等级 {String(mineruQuality.quality_grade ?? "未知")}
              </Badge>
              <Badge variant="outline" className="font-mono">
                字段 {formatPercent(mineruQuality.field_coverage)}
              </Badge>
              <Badge variant="outline" className="font-mono">
                证据 {formatPercent(mineruQuality.evidence_coverage)}
              </Badge>
            </div>
            {Boolean(mineruQuality.recovery_summary) && (
              <p className="mt-2 font-mono text-xs leading-5 text-muted-foreground">
                {String(mineruQuality.recovery_summary)}
              </p>
            )}
            {pipelineAttempts.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {pipelineAttempts.map((attempt, index) => (
                  <Badge key={`${attempt.stage}-${index}`} variant="secondary" className="font-mono">
                    {String(attempt.stage)} · {String(attempt.status)}
                  </Badge>
                ))}
              </div>
            )}
          </div>
        )}

        {harnessRuns.length > 0 && (
          <div className="border border-border bg-muted/40 p-3">
            <div className="flex flex-wrap items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-accent" />
              <span className="font-mono text-sm font-medium">Validation Harness</span>
              <Badge variant="outline" className="font-mono">
                {String(harnessSummary?.overall_status ?? "unknown")}
              </Badge>
              <span className="mono-label">
                {String(harnessSummary?.executed_checks ?? "-")} / {String(harnessSummary?.total_checks ?? "-")} checks
              </span>
            </div>
            <div className="mt-3 grid gap-px border border-border bg-border md:grid-cols-2">
              {harnessRuns.map((run, index) => (
                <div key={`${run.check_id}-${index}`} className="bg-card p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-mono text-xs font-medium">{String(run.name ?? run.check_id)}</p>
                    <Badge variant="outline" className="font-mono">
                      {String(run.status ?? "unknown")}
                    </Badge>
                  </div>
                  {Boolean(run.message) && (
                    <p className="mt-1 font-mono text-[11px] leading-5 text-muted-foreground">
                      {String(run.message)}
                    </p>
                  )}
                </div>
              ))}
            </div>
          </div>
        )}

        {(recommendation.plugin_status || recommendation.plugin_analysis_report) && (
          <div className="border border-border bg-muted/40 p-3">
            <div className="flex items-center gap-2">
              {recommendation.plugin_status === "completed" || recommendation.plugin_analysis_report ? (
                <CheckCircle2 className="h-4 w-4 text-accent" />
              ) : (
                <AlertTriangle className="h-4 w-4 text-primary" />
              )}
              <span className="font-mono text-sm font-medium">物理校验插件</span>
              <Badge variant="outline" className="font-mono">
                {recommendation.plugin_status_label ??
                  (recommendation.plugin_analysis_report ? "已完成" : recommendation.plugin_status)}
              </Badge>
            </div>
            {recommendation.plugin_error && (
              <p className="mt-2 break-words font-mono text-xs leading-5 text-muted-foreground">
                {recommendation.plugin_error}
              </p>
            )}
            {physicsCheck && (
              <div className="mt-3 border border-border bg-background/70 p-3">
                <p className="mono-label text-foreground">物理一致性核查</p>
                <p className="mt-1 font-mono text-xs text-muted-foreground">
                  状态: {formatPhysicsStatus(physicsCheck.status)}
                </p>
                {physicsMessage && (
                  <p className="mt-1 font-mono text-xs text-muted-foreground">
                    {physicsMessage}
                  </p>
                )}
                {hasPhysicsDelta && (
                  <p className="mt-1 font-mono text-xs text-muted-foreground">
                    距离差: {formatPhysicsValue(physicsCheck.distance_delta_m)} m
                    {" · "}
                    TCA差异: {formatPhysicsValue(physicsCheck.tca_delta_seconds)} s
                  </p>
                )}
              </div>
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
