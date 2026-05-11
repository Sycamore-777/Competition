import { useState } from "react";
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

export function EvidencePanel({ evidenceMap }: EvidencePanelProps) {
  const [openAll, setOpenAll] = useState(false);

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
          onClick={() => setOpenAll(!openAll)}
        >
          {openAll ? "全部收起" : "全部展开"}
        </Button>
      </div>
      <div className="space-y-1">
        {evidenceMap.map((item, idx) => (
          <Collapsible key={`${item.field}-${idx}`} open={openAll}>
            <CollapsibleTrigger className="flex w-full items-center gap-2 rounded-lg border p-3 text-left hover:bg-accent transition-colors">
              <ChevronRight className="h-4 w-4 shrink-0 text-muted-foreground [[data-state=open]>&]:hidden" />
              <ChevronDown className="h-4 w-4 shrink-0 text-muted-foreground [[data-state=closed]>&]:hidden" />
              <span className="text-sm font-medium">{item.field}</span>
            </CollapsibleTrigger>
            <CollapsibleContent>
              <div className="ml-9 mt-1 flex items-center gap-2 text-sm text-muted-foreground">
                <FileText className="h-4 w-4 shrink-0" />
                <span>
                  来源: {item.source} | 第 {item.page} 页 | 第 {item.paragraph} 段
                </span>
              </div>
            </CollapsibleContent>
          </Collapsible>
        ))}
      </div>
    </div>
  );
}
