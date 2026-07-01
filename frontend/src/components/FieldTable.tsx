import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ExtractedField } from "@/types/task";
import { COLLISION_PROB_THRESHOLD } from "@/constants";

interface FieldTableProps {
  fields: ExtractedField[];
}

export function FieldTable({ fields }: FieldTableProps) {
  if (!fields.length) {
    return (
      <div className="text-center py-8 text-muted-foreground">
        暂无抽取字段数据
      </div>
    );
  }

  return (
    <Table>
      <TableHeader>
        <TableRow className="border-border hover:bg-transparent">
          <TableHead className="mono-label w-[200px]">字段名称</TableHead>
          <TableHead className="mono-label">字段值</TableHead>
          <TableHead className="mono-label w-[100px]">单位</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {fields.map((field, idx) => {
          const isHighRisk =
            field.name === "碰撞概率" &&
            typeof field.value === "number" &&
            field.value >= COLLISION_PROB_THRESHOLD;
          return (
            <TableRow
              key={`${field.name}-${idx}`}
              className={`border-border ${isHighRisk ? "border-l-2 border-l-destructive bg-destructive/10" : ""}`}
            >
              <TableCell className="font-mono text-[13px] font-medium">{field.name}</TableCell>
              <TableCell className={`font-mono text-[13px] ${isHighRisk ? "text-destructive font-semibold" : ""}`}>
                {typeof field.value === "number" && field.value < 0.01
                  ? field.value.toExponential(2)
                  : String(field.value)}
              </TableCell>
              <TableCell className="font-mono text-[13px] text-muted-foreground">
                {field.unit || "—"}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
