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
    <div className="space-y-2">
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
      <div className="space-y-1">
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
              <CollapsibleTrigger className="flex w-full items-center gap-3 rounded-lg border p-3 text-left hover:bg-accent transition-colors">
                <span className="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-muted-foreground">
                  {itemOpen ? (
                    <ChevronDown className="h-4 w-4" />
                  ) : (
                    <ChevronRight className="h-4 w-4" />
                  )}
                </span>
                <span className="text-sm font-medium">{item.field}</span>
              </CollapsibleTrigger>
              <CollapsibleContent>
                <div className="ml-9 mt-1 flex items-center gap-2 text-sm text-muted-foreground">
                  <FileText className="h-4 w-4 shrink-0" />
                  <span>
                    来源: {item.source} | 第 {item.page} 页 | 第{" "}
                    {item.paragraph} 段
                  </span>
                </div>
              </CollapsibleContent>
            </Collapsible>
          );
        })}
      </div>
    </div>
  );
}
