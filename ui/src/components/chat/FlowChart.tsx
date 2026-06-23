import { GitBranch } from "lucide-react";
import { cn } from "@/lib/cn";

/** Vertical flowchart + radial mind-map nodes for service steps. */
export function FlowChart({
  title,
  steps,
}: {
  title?: string;
  steps: string[];
}) {
  if (!steps?.length) return null;
  const center = steps[0];
  const branches = steps.slice(1);

  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm animate-fade-in-up overflow-x-auto">
      <div className="flex items-center gap-2 text-sm font-display font-bold text-foreground mb-4 min-w-[260px]">
        <GitBranch className="h-4 w-4 text-accent-secondary shrink-0" />
        {title ? `${title.replace(/_/g, " ")} — process map` : "Process map"}
      </div>

      {/* Mind-map hub */}
      <div className="relative flex flex-col items-center min-w-[260px] pb-2">
        <div className="rounded-2xl border-2 border-accent-gold bg-base px-4 py-2.5 text-center text-sm font-bold text-accent shadow-neu-sm max-w-[90%]">
          {center}
        </div>
        {branches.length > 0 && (
          <div className="my-2 h-6 w-0.5 bg-gradient-to-b from-accent-gold to-accent-secondary" />
        )}
      </div>

      {/* Flowchart steps */}
      <div className="flex flex-col items-center gap-0 min-w-[260px]">
        {branches.map((step, i) => (
          <div key={i} className="flex flex-col items-center w-full max-w-md">
            <div
              className={cn(
                "w-full rounded-xl px-4 py-2.5 text-sm text-foreground shadow-neu-sm border-l-4",
                i % 3 === 0 && "border-accent",
                i % 3 === 1 && "border-accent-secondary",
                i % 3 === 2 && "border-accent-gold",
              )}
            >
              <span className="mr-2 inline-flex h-6 w-6 items-center justify-center rounded-full bg-base text-xs font-bold text-accent shadow-neu-inset-sm">
                {i + 2}
              </span>
              {step}
            </div>
            {i < branches.length - 1 && (
              <div className="flex flex-col items-center py-1">
                <div className="h-4 w-0.5 bg-muted/40" />
                <div className="h-0 w-0 border-l-[5px] border-r-[5px] border-t-[6px] border-l-transparent border-r-transparent border-t-muted/50" />
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

/** Extract numbered/bullet steps from plain text when no structured journey exists. */
export function stepsFromText(text: string): string[] {
  const steps: string[] = [];
  for (const line of text.split("\n")) {
    const t = line.trim();
    const m = t.match(/^(\d+)[.)]\s+(.+)/) || t.match(/^[-*•]\s+(.+)/);
    if (m) steps.push(m[2] ?? m[1]);
  }
  return steps.length >= 2 ? steps : [];
}
