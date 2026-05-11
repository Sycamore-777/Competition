import { Check, Circle, Loader2, X } from "lucide-react";
import type { StepName, StepStatusInfo } from "@/types/task";
import { STEP_LABELS, STEP_ORDER } from "@/constants";

interface StepTimelineProps {
  stepStatuses: Partial<Record<StepName, StepStatusInfo>>;
}

const statusIcon = (status: string) => {
  switch (status) {
    case "completed":
      return <Check className="h-4 w-4 text-green-600" />;
    case "running":
      return <Loader2 className="h-4 w-4 text-blue-600 animate-spin" />;
    case "failed":
      return <X className="h-4 w-4 text-red-600" />;
    default:
      return <Circle className="h-4 w-4 text-gray-400" />;
  }
};

const statusColor = (status: string) => {
  switch (status) {
    case "completed":
      return "border-green-500 bg-green-50";
    case "running":
      return "border-blue-500 bg-blue-50";
    case "failed":
      return "border-red-500 bg-red-50";
    default:
      return "border-gray-300 bg-gray-50";
  }
};

export function StepTimeline({ stepStatuses }: StepTimelineProps) {
  return (
    <div className="space-y-0">
      {STEP_ORDER.map((step, idx) => {
        const info = stepStatuses[step] ?? { status: "wait" };
        const isLast = idx === STEP_ORDER.length - 1;
        return (
          <div key={step} className="flex gap-4">
            <div className="flex flex-col items-center">
              <div
                className={`flex h-9 w-9 items-center justify-center rounded-full border-2 ${statusColor(info.status)}`}
              >
                {statusIcon(info.status)}
              </div>
              {!isLast && (
                <div
                  className={`w-0.5 flex-1 min-h-8 ${
                    info.status === "completed" ? "bg-green-300" : "bg-gray-200"
                  }`}
                />
              )}
            </div>
            <div className="pb-6 pt-1">
              <p className="text-sm font-medium">
                {STEP_LABELS[step]}
                {info.duration != null && (
                  <span className="ml-2 text-xs text-muted-foreground">
                    ({info.duration}s)
                  </span>
                )}
              </p>
              {info.error && (
                <p className="mt-1 text-xs text-red-600">{info.error}</p>
              )}
              {info.status === "running" && (
                <p className="mt-1 text-xs text-blue-600">正在执行...</p>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
