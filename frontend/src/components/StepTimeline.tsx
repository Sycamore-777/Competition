import { Check, Circle, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";
import type { StepName, StepStatusInfo } from "@/types/task";
import { STEP_LABELS, STEP_ORDER } from "@/constants";

interface StepTimelineProps {
  stepStatuses: Partial<Record<StepName, StepStatusInfo>>;
}

const statusIcon = (status: string) => {
  switch (status) {
    case "completed":
      return <Check className="h-3.5 w-3.5 text-accent" />;
    case "running":
      return <Loader2 className="h-3.5 w-3.5 text-primary animate-spin" />;
    case "failed":
      return <X className="h-3.5 w-3.5 text-destructive" />;
    default:
      return <Circle className="h-3.5 w-3.5 text-muted-foreground/40" />;
  }
};

const statusColor = (status: string) => {
  switch (status) {
    case "completed":
      return "border-accent/60 bg-accent/10 text-accent";
    case "running":
      return "border-primary/60 bg-primary/10 text-primary";
    case "failed":
      return "border-destructive/60 bg-destructive/10 text-destructive";
    default:
      return "border-border bg-muted/40 text-muted-foreground";
  }
};

export function StepTimeline({ stepStatuses }: StepTimelineProps) {
  const [now, setNow] = useState(Date.now());

  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  return (
    <div className="space-y-0">
      {STEP_ORDER.map((step, idx) => {
        const info = stepStatuses[step] ?? { status: "wait" };
        const isLast = idx === STEP_ORDER.length - 1;
        const runningSeconds =
          info.status === "running" && info.started_at
            ? Math.max(0, Math.floor((now - new Date(info.started_at).getTime()) / 1000))
            : null;
        return (
          <div key={step} className="flex gap-4">
            <div className="flex flex-col items-center">
              <div
                className={`flex h-8 w-8 items-center justify-center border ${statusColor(info.status)}`}
              >
                {statusIcon(info.status)}
              </div>
              {!isLast && (
                <div
                  className={`w-px flex-1 min-h-8 border-l border-dashed ${
                    info.status === "completed" ? "border-accent/40" : "border-border"
                  }`}
                />
              )}
            </div>
            <div className="pb-6 pt-1">
              <p className="font-mono text-sm font-medium">
                {STEP_LABELS[step]}
                {info.duration != null && (
                  <span className="ml-2 font-mono text-xs text-muted-foreground">
                    ({info.duration}s)
                  </span>
                )}
              </p>
              {info.error && (
                <p className="mt-1 text-xs text-destructive">{info.error}</p>
              )}
              {info.status === "running" && (
                <p className="mt-1 text-xs text-primary">
                  正在执行{runningSeconds != null ? `，已用 ${runningSeconds}s` : "..."}
                </p>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
