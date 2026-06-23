import { useState } from "react";
import { Check, ChevronDown, Loader2, Zap } from "lucide-react";
import { cn } from "@/lib/cn";
import type { RouteInfo, Stage, Timings } from "./types";

/** Maps a route kind → Soft-UI badge accent (adapted from the reference UI, not copied). */
const ROUTE_STYLE: Record<string, string> = {
  cag: "text-accent-secondary",
  direct: "text-muted",
  rag: "text-accent",
  web: "text-accent",
  community: "text-accent-secondary",
  service: "text-accent",
  document: "text-accent",
  guardrail_out: "text-rose-500",
};

const STAGE_ORDER = ["decision", "recall", "retrieval", "synth", "verify", "save"];
const STAGE_LABEL: Record<string, string> = {
  decision: "decide",
  recall: "recall",
  retrieval: "retrieval",
  synth: "synth",
  verify: "verify",
  save: "save",
};

function fmtMs(ms?: number): string {
  if (ms == null) return "0ms";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${Math.round(ms)}ms`;
}

/** Live agent stages — rendered inside the streaming bubble (no extra outer box). */
export function ThinkingChecklist({
  stages,
  inline,
}: {
  stages: Stage[];
  inline?: boolean;
}) {
  if (!stages.length) return null;
  const active = stages.find((s) => s.status === "running") ?? stages[stages.length - 1];
  return (
    <div className={cn("space-y-1.5", !inline && "rounded-2xl bg-base p-3 shadow-neu-inset-sm mb-2 animate-fade-in")}>
      {stages.map((s, i) => (
        <div key={`${s.stage}-${i}`} className="flex items-center gap-2 text-xs">
          {s.status === "running" ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin text-accent shrink-0" />
          ) : (
            <Check className="h-3.5 w-3.5 text-accent-secondary shrink-0" />
          )}
          <span className={cn(s.status === "done" ? "text-foreground" : "text-muted")}>
            {s.stage}
          </span>
          {s.detail && <span className="text-muted/70 truncate">· {s.detail}</span>}
        </div>
      ))}
      {inline && active?.status === "running" && (
        <p className="text-[11px] text-muted pt-0.5">Agents working — {active.stage}…</p>
      )}
    </div>
  );
}

/** Route badge + total latency + expandable per-stage timings (completed turns). */
export function RouteBar({
  route,
  timings,
}: {
  route?: RouteInfo;
  timings?: Timings;
}) {
  const [open, setOpen] = useState(false);
  if (!route && !timings) return null;
  const total = timings?.total;
  const stageChips = timings
    ? STAGE_ORDER.filter((k) => timings[k] != null).map((k) => ({
        k,
        label: STAGE_LABEL[k] ?? k,
        ms: timings[k],
      }))
    : [];

  return (
    <div className="mb-2 space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        {route && (
          <span
            className={cn(
              "inline-flex items-center gap-1.5 rounded-xl bg-base px-2.5 py-1 text-xs font-semibold shadow-neu-sm",
              ROUTE_STYLE[route.kind] ?? "text-muted",
            )}
          >
            <Zap className="h-3 w-3" />
            {route.label}
          </span>
        )}
        {total != null && (
          <span className="inline-flex items-center gap-1 rounded-xl bg-base px-2.5 py-1 text-xs text-accent-gold font-semibold shadow-neu-inset-sm tabular-nums">
            ⏱ {fmtMs(total)}
          </span>
        )}
        {stageChips.length > 0 && (
          <button
            onClick={() => setOpen((v) => !v)}
            className="inline-flex items-center gap-1 rounded-xl bg-base px-2.5 py-1 text-xs text-muted shadow-neu-sm transition-all duration-300 hover:text-accent"
          >
            details
            <ChevronDown className={cn("h-3 w-3 transition-transform", open && "rotate-180")} />
          </button>
        )}
      </div>
      {open && stageChips.length > 0 && (
        <div className="flex flex-wrap gap-1.5 animate-fade-in">
          {stageChips.map((c) => (
            <span
              key={c.k}
              className="rounded-lg bg-base px-2 py-0.5 text-[11px] text-muted shadow-neu-inset-sm tabular-nums"
            >
              {c.label} <span className="text-foreground">{fmtMs(c.ms)}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
