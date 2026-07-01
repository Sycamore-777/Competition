interface MarkdownReportProps {
  markdown: string | null;
}

type MarkdownBlock =
  | { type: "heading"; level: 2 | 3; text: string }
  | { type: "list"; items: string[] }
  | { type: "code"; text: string }
  | { type: "paragraph"; text: string };

const parseMarkdown = (markdown: string): MarkdownBlock[] => {
  const blocks: MarkdownBlock[] = [];
  const lines = markdown.split("\n");
  let listItems: string[] = [];
  let codeLines: string[] = [];
  let inCode = false;

  const flushList = () => {
    if (listItems.length > 0) {
      blocks.push({ type: "list", items: listItems });
      listItems = [];
    }
  };

  for (const line of lines) {
    if (line.startsWith("```")) {
      if (inCode) {
        blocks.push({ type: "code", text: codeLines.join("\n") });
        codeLines = [];
        inCode = false;
      } else {
        flushList();
        inCode = true;
      }
      continue;
    }

    if (inCode) {
      codeLines.push(line);
      continue;
    }

    const trimmed = line.trim();
    if (!trimmed) {
      flushList();
      continue;
    }
    if (trimmed.startsWith("## ")) {
      flushList();
      blocks.push({ type: "heading", level: 2, text: trimmed.replace(/^##\s+/, "") });
      continue;
    }
    if (trimmed.startsWith("### ")) {
      flushList();
      blocks.push({ type: "heading", level: 3, text: trimmed.replace(/^###\s+/, "") });
      continue;
    }
    if (trimmed.startsWith("- ")) {
      listItems.push(trimmed.replace(/^-\s+/, ""));
      continue;
    }
    flushList();
    blocks.push({ type: "paragraph", text: trimmed });
  }

  flushList();
  if (codeLines.length > 0) blocks.push({ type: "code", text: codeLines.join("\n") });
  return blocks;
};

export function MarkdownReport({ markdown }: MarkdownReportProps) {
  const blocks = parseMarkdown(markdown ?? "");

  if (blocks.length === 0) {
    return <p className="text-sm text-muted-foreground">暂无分析简报</p>;
  }

  return (
    <article className="space-y-5 text-sm leading-7">
      {blocks.map((block, index) => {
        if (block.type === "heading" && block.level === 2) {
          return (
            <h2 key={index} className="text-xl font-semibold tracking-tight text-foreground">
              {block.text}
            </h2>
          );
        }
        if (block.type === "heading") {
          return (
            <h3 key={index} className="rounded-md bg-muted/60 px-3 py-2 text-base font-semibold">
              {block.text}
            </h3>
          );
        }
        if (block.type === "list") {
          return (
            <ul key={index} className="space-y-2">
              {block.items.map((item, itemIndex) => (
                <li key={itemIndex} className="rounded-md border bg-background/70 px-3 py-2 text-muted-foreground">
                  <span className="text-foreground">{item.split(":")[0]}</span>
                  {item.includes(":") ? `:${item.split(":").slice(1).join(":")}` : ""}
                </li>
              ))}
            </ul>
          );
        }
        if (block.type === "code") {
          return (
            <pre
              key={index}
              className="max-h-96 overflow-auto rounded-md border bg-muted/70 p-4 text-xs leading-6"
            >
              {block.text}
            </pre>
          );
        }
        return (
          <p key={index} className="text-muted-foreground">
            {block.text}
          </p>
        );
      })}
    </article>
  );
}
