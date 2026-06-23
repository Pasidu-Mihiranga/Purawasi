import { Check, Users } from "lucide-react";
import { cn } from "@/lib/cn";
import type { ChecklistItem } from "@/lib/services";

/** Extruded cards; official = neutral, community = accent-teal tag (plan §10). */
export function ServiceChecklist({ items }: { items: ChecklistItem[] }) {
  if (!items.length) return <p className="text-muted">No checklist items.</p>;
  return (
    <div className="space-y-3">
      {items.map((it, i) => {
        const community = it.source === "community";
        return (
          <div key={i} className="rounded-2xl bg-base p-4 shadow-neu flex gap-3">
            <div className="grid place-items-center rounded-xl bg-base shadow-neu-inset-sm h-9 w-9 shrink-0">
              {community ? (
                <Users className="h-4 w-4 text-accent-secondary" />
              ) : (
                <Check className="h-4 w-4 text-accent" />
              )}
            </div>
            <div className="min-w-0">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="font-display font-semibold">{it.label}</span>
                {community && (
                  <span className="rounded-full bg-base px-2 py-0.5 text-xs text-accent-secondary shadow-neu-inset-sm">
                    Reported by citizens
                  </span>
                )}
                {it.required === false && !community && (
                  <span className="text-xs text-muted">(if applicable)</span>
                )}
              </div>
              {it.description && (
                <p className={cn("text-sm text-muted mt-0.5")}>{it.description}</p>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
