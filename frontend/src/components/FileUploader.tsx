import { useCallback, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Upload, X, FileText } from "lucide-react";

const ACCEPTED_TYPES = [
  "application/pdf",
  "application/msword",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  "text/html",
  "application/json",
];

const ACCEPTED_EXTENSIONS = ".pdf,.doc,.docx,.html,.json";
const MAX_SIZE_MB = 50;

interface FileUploaderProps {
  files: File[];
  onChange: (files: File[]) => void;
  disabled?: boolean;
}

export function FileUploader({ files, onChange, disabled }: FileUploaderProps) {
  const [dragActive, setDragActive] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  const handleFiles = useCallback(
    (incoming: FileList | null) => {
      if (!incoming) return;
      const valid: File[] = [];
      for (const f of Array.from(incoming)) {
        const ext = f.name.split(".").pop()?.toLowerCase() ?? "";
        const extOk = [".pdf", ".doc", ".docx", ".html", ".json"].includes(`.${ext}`);
        const typeOk = ACCEPTED_TYPES.includes(f.type);
        const sizeOk = f.size <= MAX_SIZE_MB * 1024 * 1024;
        if ((extOk || typeOk) && sizeOk) {
          valid.push(f);
        }
      }
      onChange([...files, ...valid]);
    },
    [files, onChange],
  );

  const removeFile = (index: number) => {
    const next = [...files];
    next.splice(index, 1);
    onChange(next);
  };

  return (
    <div className="space-y-3">
      <div
        className={`flex min-h-[260px] flex-col items-center justify-center rounded-lg border border-dashed p-8 text-center transition-colors ${
          dragActive
            ? "border-primary bg-primary/10"
            : "border-border/80 bg-background/40 hover:border-primary/60"
        } ${disabled ? "opacity-50 cursor-not-allowed" : "cursor-pointer"}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          if (!disabled) handleFiles(e.dataTransfer.files);
        }}
        onClick={() => !disabled && inputRef.current?.click()}
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-md border border-border/70 bg-background/70">
          <Upload className="h-6 w-6 text-primary" />
        </div>
        <p className="mt-4 text-sm text-muted-foreground">
          拖拽文件到此处，或<span className="font-medium text-primary">点击上传</span>
        </p>
        <p className="mt-1 text-xs text-muted-foreground/70">
          支持 PDF / Word / HTML / JSON，单个文件不超过 {MAX_SIZE_MB}MB
        </p>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept={ACCEPTED_EXTENSIONS}
          className="hidden"
          onChange={(e) => {
            handleFiles(e.target.files);
            e.target.value = "";
          }}
          disabled={disabled}
        />
      </div>

      {files.length > 0 && (
        <div className="space-y-2">
          {files.map((file, idx) => (
            <div
              key={`${file.name}-${idx}`}
              className="flex items-center gap-3 rounded-md border border-border/70 bg-background/60 p-3"
            >
              <FileText className="h-5 w-5 text-muted-foreground shrink-0" />
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium truncate">{file.name}</p>
                <p className="text-xs text-muted-foreground">
                  {(file.size / 1024).toFixed(1)} KB
                </p>
              </div>
              <Button
                variant="outline"
                size="icon"
                className="h-8 w-8 shrink-0"
                onClick={(e) => {
                  e.stopPropagation();
                  removeFile(idx);
                }}
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
