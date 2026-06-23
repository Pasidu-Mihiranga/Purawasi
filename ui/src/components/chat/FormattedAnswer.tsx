import type { ReactNode } from "react";

/** Renders assistant text with headings, lists, and indentation. */
export function FormattedAnswer({ text }: { text: string }) {
  if (!text) return null;
  const lines = text.split("\n");
  const nodes: ReactNode[] = [];
  let listBuf: string[] = [];
  let listType: "ol" | "ul" | null = null;

  function flushList() {
    if (!listBuf.length || !listType) return;
    const Tag = listType;
    nodes.push(
      <Tag
        key={`list-${nodes.length}`}
        className={
          listType === "ol"
            ? "my-2 ml-1 list-decimal space-y-1.5 pl-5"
            : "my-2 ml-1 list-disc space-y-1.5 pl-5"
        }
      >
        {listBuf.map((item, i) => (
          <li key={i} className="pl-1 text-[0.9375rem] leading-relaxed">
            {item}
          </li>
        ))}
      </Tag>,
    );
    listBuf = [];
    listType = null;
  }

  for (let i = 0; i < lines.length; i++) {
    const raw = lines[i];
    const line = raw.trimEnd();
    const trimmed = line.trim();

    if (!trimmed) {
      flushList();
      continue;
    }

    const ol = trimmed.match(/^(\d+)[.)]\s+(.+)/);
    const ul = trimmed.match(/^[-*•]\s+(.+)/);
    const heading = trimmed.match(/^#{1,3}\s+(.+)/);

    if (heading) {
      flushList();
      nodes.push(
        <h4
          key={`h-${i}`}
          className="mt-3 mb-1.5 border-l-4 border-accent-gold pl-3 font-display text-sm font-bold text-accent"
        >
          {heading[1]}
        </h4>,
      );
      continue;
    }

    if (ol) {
      if (listType && listType !== "ol") flushList();
      listType = "ol";
      listBuf.push(ol[2]);
      continue;
    }

    if (ul) {
      if (listType && listType !== "ul") flushList();
      listType = "ul";
      listBuf.push(ul[1]);
      continue;
    }

    flushList();
    const indent = raw.match(/^(\s+)/)?.[1]?.length ?? 0;
    nodes.push(
      <p
        key={`p-${i}`}
        className="text-[0.9375rem] leading-relaxed"
        style={{ paddingLeft: indent > 0 ? `${Math.min(indent, 8) * 4}px` : undefined }}
      >
        {trimmed}
      </p>,
    );
  }
  flushList();

  return <div className="space-y-1">{nodes}</div>;
}
