import type { TaskResult, ExtractedField } from "@/types/task";
import { RiskGauge } from "@/components/RiskGauge";
import { Button } from "@/components/ui/button";
import { RECOMMENDATION_CONFIG } from "@/constants";
import { ExternalLink, Activity, CheckCircle2, AlertTriangle } from "lucide-react";

interface ChatResultCardProps {
  result: TaskResult;
  taskId: string;
}

const fieldMap = (fields: ExtractedField[]) => {
  const m: Record<string, ExtractedField> = {};
  for (const f of fields) m[f.name] = f;
  return m;
};

const num = (f?: ExtractedField): number | null => {
  if (!f) return null;
  const v = typeof f.value === "number" ? f.value : parseFloat(String(f.value));
  return isNaN(v) ? null : v;
};

export function ChatResultCard({ result, taskId }: ChatResultCardProps) {
  const rec = result.action_recommendation;
  const recConfig =
    RECOMMENDATION_CONFIG[rec.recommendation_type] ?? RECOMMENDATION_CONFIG.manual_review;
  const fm = fieldMap(result.extracted_fields);

  const pc = num(fm["碰撞概率"] ?? fm["collision_probability"]);
  const miss = num(fm["最小距离"] ?? fm["miss_distance"]);
  const speed = num(fm["相对速度"] ?? fm["relative_speed"]);
  const tca = fm["最近接近时间"] ?? fm["tca"];
  const primary = fm["目标标识"] ?? fm["primary_object_name"];
  const secondary = fm["碰撞对象"] ?? fm["secondary_object_name"];

  const hasPhysics = rec.plugin_status === "completed";
  const physicsCheck = rec.plugin_physics_check as
    | { status?: string; distance_delta_m?: number | null; tca_delta_seconds?: number | null; message?: string }
    | null;

  const params = [
    { label: "最小距离", value: miss != null ? `${miss >= 1000 ? (miss / 1000).toFixed(2) + " km" : miss.toFixed(1) + " m"}` : "—" },
    { label: "相对速度", value: speed != null ? `${speed.toFixed(0)} m/s` : "—" },
    { label: "TCA", value: tca ? String(tca.value).replace("T", " ").replace("Z", "") : "—" },
    { label: "置信度", value: `${Math.round((rec.confidence ?? 0) * 100)}%` },
  ];

  return (
    <div className="mt-3 border border-border bg-muted/30 p-4">
      {/* 顶部: 仪表盘 + 核心结论 */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center">
        <div className="shrink-0" style={{ width: 180 }}>
          {pc != null ? (
            <RiskGauge probability={pc} label={recConfig.label} size={180} />
          ) : (
            <div className="flex h-[100px] items-center justify-center border border-border bg-card text-center">
              <span className="mono-label">Pc · 缺失</span>
            </div>
          )}
        </div>
        <div className="flex-1 space-y-2">
          <div className="flex items-center gap-2">
            <span className={`led ${recConfig.color}`} />
            <span className={`font-mono text-sm font-semibold ${recConfig.color}`}>
              {recConfig.label}
            </span>
            <span className="mono-label opacity-60">· 核心结论</span>
          </div>
          <p className="font-mono text-[13px] leading-6 text-foreground/90">
            {rec.reasoning}
          </p>
          {primary && secondary && (
            <p className="mono-label opacity-70">
              {String(primary.value)} × {String(secondary.value)}
            </p>
          )}
        </div>
      </div>

      {/* 关键参数网格 */}
      <div className="mt-4 grid gap-px border border-border bg-border sm:grid-cols-4">
        {params.map((p) => (
          <div key={p.label} className="bg-card px-3 py-2">
            <p className="mono-label">{p.label}</p>
            <p className="mt-1 font-mono text-xs font-semibold text-foreground">{p.value}</p>
          </div>
        ))}
      </div>

      {/* 物理校验状态 */}
      <div className="mt-3 flex items-center gap-3 border border-border bg-card px-3 py-2">
        {hasPhysics ? (
          <CheckCircle2 className="h-4 w-4 text-accent" />
        ) : (
          <AlertTriangle className="h-4 w-4 text-muted-foreground" />
        )}
        <span className="mono-label">SGP4 物理校验</span>
        <span className="font-mono text-xs">
          {hasPhysics ? "已执行" : rec.plugin_status === "skipped" ? "未执行" : "—"}
        </span>
        {physicsCheck?.distance_delta_m != null && hasPhysics && (
          <span className="font-mono text-xs text-muted-foreground">
            偏差 {Math.abs(physicsCheck.distance_delta_m).toFixed(0)} m
          </span>
        )}
      </div>

      {/* 命中规则 */}
      {rec.matched_rules.length > 0 && (
        <div className="mt-3 space-y-1.5">
          <p className="mono-label">命中规则</p>
          {rec.matched_rules.slice(0, 3).map((rule) => (
            <div key={rule.rule_id} className="flex items-center gap-2 border border-border bg-card px-3 py-1.5">
              <span className="font-mono text-xs text-primary">{rule.rule_id}</span>
              <span className="font-mono text-xs text-foreground/90">{rule.rule_name}</span>
              <span className="ml-auto font-mono text-xs text-muted-foreground">
                {rule.actual} / {rule.threshold}
              </span>
            </div>
          ))}
        </div>
      )}

      {/* 缺失信息提示 */}
      {result.summary.missing_info?.warnings && result.summary.missing_info.warnings.length > 0 && (
        <div className="mt-3 border-l-2 border-l-primary border-border bg-primary/5 px-3 py-2">
          {result.summary.missing_info.warnings.map((w, i) => (
            <p key={i} className="font-mono text-xs text-primary">
              {w.type === "missing_fields" && w.fields?.length ? `缺失: ${w.fields.join("、")}` : w.reason}
            </p>
          ))}
        </div>
      )}

      {/* 操作按钮 */}
      <div className="tick-divider mt-3 flex items-center gap-2 pt-3">
        <Button size="sm" onClick={() => window.open(`/result/${taskId}`, "_blank")}>
          <ExternalLink className="mr-1.5 h-3.5 w-3.5" />
          完整报告
        </Button>
        <Button size="sm" variant="outline" onClick={() => window.open(`/monitor/${taskId}`, "_blank")}>
          <Activity className="mr-1.5 h-3.5 w-3.5" />
          运行日志
        </Button>
        <span className="ml-auto mono-label opacity-60">
          {result.summary.total_time_seconds}s · {result.agent_trace_summary?.tool_call_count ?? 0} tools
        </span>
      </div>
    </div>
  );
}
