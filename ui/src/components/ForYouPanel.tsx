import { useEffect, useState } from "react";
import { Newspaper, Sparkles, ArrowUpRight } from "lucide-react";
import { getFeed, getSuggestions, type FeedItem, type Suggestion } from "@/lib/api";

/** Personalized "For you" rail: next-service suggestions (from the user's history
 * via the affinity graph) and a profile-ranked news feed. */
export function ForYouPanel({
  refreshKey,
  onAsk,
}: {
  refreshKey?: number;
  onAsk?: (prompt: string) => void;
}) {
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [feed, setFeed] = useState<FeedItem[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    Promise.all([getSuggestions(), getFeed()])
      .then(([s, f]) => {
        if (!alive) return;
        setSuggestions(s);
        setFeed(f);
      })
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [refreshKey]);

  if (loading && suggestions.length === 0 && feed.length === 0) {
    return (
      <div className="rounded-neu bg-base p-4 shadow-neu">
        <p className="text-xs text-muted">Personalizing for you…</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {suggestions.length > 0 && (
        <div className="rounded-neu bg-base p-4 shadow-neu">
          <div className="mb-2 flex items-center gap-2 text-sm font-display font-bold text-foreground">
            <Sparkles className="h-4 w-4 text-accent" /> Suggested for you
          </div>
          <div className="flex flex-col gap-2">
            {suggestions.map((s) => (
              <button
                key={s.slug}
                type="button"
                onClick={() => onAsk?.(s.prompt)}
                className="group rounded-2xl bg-base px-3 py-2 text-left shadow-neu-sm transition-all hover:shadow-neu active:shadow-neu-inset-sm"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold text-foreground">{s.label}</span>
                  <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-muted group-hover:text-accent" />
                </div>
                <p className="text-[11px] text-muted">{s.reason}</p>
              </button>
            ))}
          </div>
        </div>
      )}

      {feed.length > 0 && (
        <div className="rounded-neu bg-base p-4 shadow-neu">
          <div className="mb-2 flex items-center gap-2 text-sm font-display font-bold text-foreground">
            <Newspaper className="h-4 w-4 text-accent" /> Relevant updates
          </div>
          <div className="space-y-2">
            {feed.map((it, i) => (
              <a
                key={i}
                href={it.url || "#"}
                target="_blank"
                rel="noreferrer"
                className="block rounded-2xl bg-base px-3 py-2 shadow-neu-inset-sm transition-all hover:shadow-neu-sm"
              >
                <p className="text-xs font-semibold text-foreground line-clamp-2">{it.title}</p>
                {it.summary && (
                  <p className="mt-0.5 text-[11px] text-muted line-clamp-2">{it.summary}</p>
                )}
              </a>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
