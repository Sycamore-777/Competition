import { useMemo, useState } from "react";
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { ChevronDown, ChevronRight, FileText } from "lucide-react";
import type { EvidenceItem } from "@/types/task";
import { Button } from "@/components/ui/button";

interface EvidencePanelProps {
  evidenceMap: EvidenceItem[];
}

const getEvidenceKey = (item: EvidenceItem, idx: number) =>
  `${item.field}-${idx}`;

function formatConfidence(value: number | null | undefined) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return null;
  }
  return `${(value * 100).toFixed(0)}%`;
}

export function EvidencePanel({ evidenceMap }: EvidencePanelProps) {
  const [openAll, setOpenAll] = useState(false);
  const [openFields, setOpenFields] = useState<Record<string, boolean>>({});

  const allFieldsOpen = useMemo(
    () =>
      evidenceMap.length > 0 &&
      evidenceMap.every((item, idx) => openFields[getEvidenceKey(item, idx)]),
    [evidenceMap, openFields],
  );

  if (!evidenceMap.length) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        暂无证据映射数据
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            const nextOpen = !allFieldsOpen;
            setOpenAll(nextOpen);
            setOpenFields(
              evidenceMap.reduce<Record<string, boolean>>((acc, item, idx) => {
                acc[getEvidenceKey(item, idx)] = nextOpen;
                return acc;
              }, {}),
            );
          }}
        >
          {allFieldsOpen ? "全部收起" : "全部展开"}
        </Button>
      </div>
      <div className="space-y-2">
        {evidenceMap.map((item, idx) => {
          const itemKey = getEvidenceKey(item, idx);
          const itemOpen = openFields[itemKey] ?? openAll;

          return (
            <Collapsible
              key={itemKey}
              open={itemOpen}
              onOpenChange={(nextOpen) => {
                setOpenFields((current) => ({
                  ...current,
                  [itemKey]: nextOpen,
                }));
              }}
            >
              <CollapsibleTrigger className="flex w-full items-center gap-3 border border-border bg-card p-3 text-left hover:bg-secondary/40 transition-colors">
                <span className="shrink-0 text-muted-foreground">
                  {itemOpen ? (
                    <ChevronDown className="h-4 w-4" />
                  ) : (
                    <ChevronRight className="h-4 w-4" />
                  )}
                </span>
                <span className="font-mono text-sm font-medium">{item.field}</span>
                {formatConfidence(item.confidence) && (
                  <span className="hidden border border-border px-2 py-0.5 font-mono text-[11px] text-primary sm:inline">
                    置信度 {formatConfidence(item.confidence)}
                  </span>
                )}
                <span className="ml-auto hidden font-mono text-xs text-muted-foreground sm:inline">
                  {item.source}
                </span>
              </CollapsibleTrigger>
              <CollapsibleContent>
                <div className="ml-9 mt-2 space-y-2 border border-border bg-muted/40 p-3 text-sm text-muted-foreground">
                  <div className="flex items-center gap-2">
                  <FileText className="h-4 w-4 shrink-0 text-primary" />
                  <span className="font-mono text-xs">
                    来源: {item.source}，第 {item.page} 页
                    {item.paragraph > 0 ? `，第 ${item.paragraph} 段` : "，结构化抽取结果"}
                  </span>
                  </div>
                  {item.text && (
                    <p className="break-words border border-border bg-background px-3 py-2 font-mono text-xs text-foreground">
                      {item.text}
                    </p>
                  )}
                </div>
              </CollapsibleContent>
            </Collapsible>
          );
        })}
      </div>
    </div>
  );
}
