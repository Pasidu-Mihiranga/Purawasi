import { BadgeCheck, Globe, Users } from "lucide-react";
import { cn } from "@/lib/cn";
import { RouteBar, ThinkingChecklist } from "./ThinkingStages";
import { BlockRenderer } from "./blocks";
import { FormattedAnswer } from "./FormattedAnswer";
import { FlowChart, stepsFromText } from "./FlowChart";
import type { Message } from "./types";

// Reference styling per source kind — clearly separates official gov sources
// from web (Tavily) and community (Reddit) advice.
const REF_META = {
  official: { tag: "Official", icon: BadgeCheck, color: "text-accent" },
  web: { tag: "Web", icon: Globe, color: "text-muted" },
  community: { tag: "Community", icon: Users, color: "text-accent-secondary" },
} as const;

function domainOf(url?: string): string {
  if (!url) return "";
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

export function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === "user";
  const hasFlowBlock = message.blocks?.some((b) => b.kind === "flow");
  const textSteps = !hasFlowBlock && !message.streaming ? stepsFromText(message.content) : [];

  return (
    <div className={cn("flex animate-fade-in-up px-0.5", isUser ? "justify-end" : "justify-start")}>
      <div className={cn("w-full max-w-[92%] sm:max-w-[85%] space-y-1.5", isUser && "flex flex-col items-end")}>
        {!isUser && !message.streaming && (
          <RouteBar route={message.route} timings={message.timings} />
        )}
        <div
          className={cn(
            "rounded-2xl sm:rounded-neu px-4 py-3 sm:px-5 sm:py-3.5 leading-relaxed",
            isUser
              ? "bg-accent text-white shadow-neu max-w-[95%]"
              : "bg-base text-foreground shadow-neu border border-accent-gold/10",
          )}
        >
          {isUser ? (
            <p className="text-[0.9375rem] whitespace-pre-wrap">{message.content}</p>
          ) : message.content ? (
            <>
              {message.streaming && message.stages && message.stages.length > 0 && (
                <ThinkingChecklist stages={message.stages} inline />
              )}
              <FormattedAnswer text={message.content} />
            </>
          ) : message.streaming ? (
            message.stages && message.stages.length > 0 ? (
              <ThinkingChecklist stages={message.stages} inline />
            ) : (
              <span className="inline-flex items-center gap-2 text-sm text-muted">
                <span className="h-2 w-2 rounded-full bg-accent animate-pulse" />
                Agents starting…
              </span>
            )
          ) : null}
        </div>
        {!isUser && textSteps.length >= 2 && (
          <FlowChart steps={textSteps} title="Steps overview" />
        )}
        {!isUser && <BlockRenderer blocks={message.blocks} />}
        {!isUser && message.sources && message.sources.length > 0 && (
          <div className="pt-1.5">
            <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-muted">
              References
            </div>
            <div className="flex flex-wrap gap-1.5">
              {message.sources.slice(0, 5).map((s, i) => {
                const kind = s.source === "community" ? "community"
                  : s.source === "web" ? "web" : "official";
                const meta = REF_META[kind];
                const Icon = meta.icon;
                const label = kind === "official"
                  ? s.section_title || "Official gov source"
                  : kind === "web"
                    ? domainOf(s.source_url) || "Web result"
                    : s.section_title || "Citizens' experience (Reddit)";
                return (
                  <a
                    key={i}
                    href={s.source_url || "#"}
                    target="_blank"
                    rel="noreferrer"
                    title={`${meta.tag} — ${label}`}
                    className={cn(
                      "flex items-center gap-1 rounded-xl px-2 py-1 text-[11px] sm:text-xs shadow-neu-inset-sm transition-all hover:shadow-neu-sm",
                      meta.color,
                    )}
                  >
                    <Icon className="h-3 w-3 shrink-0" />
                    <span className="rounded bg-base px-1 text-[9px] font-bold uppercase opacity-80">
                      {meta.tag}
                    </span>
                    <span className="truncate max-w-[140px] sm:max-w-none">{label}</span>
                  </a>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
