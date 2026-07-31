import { useEffect, useState } from "react";
import { Star } from "lucide-react";
import { AnalyticsFilters, FeedbackInsights as FB, getFeedbackInsights } from "@/lib/analytics";

export function FeedbackInsights({ filters = {} }: { filters?: AnalyticsFilters }) {
  const [data, setData] = useState<FB | null>(null);

  useEffect(() => {
    getFeedbackInsights(filters).then(setData);
  }, [filters]);

  if (!data) return null;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm">
          <p className="text-xs text-muted">Responses</p>
          <p className="text-2xl font-display font-bold">{data.count}</p>
        </div>
        <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm">
          <p className="text-xs text-muted">Avg rating</p>
          <p className="text-2xl font-display font-bold flex items-center gap-1">
            {data.avg_rating ?? "—"}
            <Star className="h-4 w-4 text-accent-secondary" />
          </p>
        </div>
      </div>
      {data.recent_comments.length > 0 && (
        <div className="rounded-2xl bg-base p-4 shadow-neu space-y-2">
          <h4 className="font-display font-semibold">Recent comments</h4>
          {data.recent_comments.map((c, i) => (
            <p key={i} className="text-sm text-muted rounded-xl bg-base px-3 py-2 shadow-neu-inset-sm">
              "{c}"
            </p>
          ))}
        </div>
      )}
      {(data.delay_reports?.length ?? 0) > 0 && (
        <div className="rounded-2xl bg-base p-4 shadow-neu space-y-2">
          <h4 className="font-display font-semibold text-rose-600">Delay reports</h4>
          {data.delay_reports!.map((r, i) => (
            <p key={i} className="text-xs text-muted rounded-xl bg-base px-3 py-2 shadow-neu-inset-sm">
              <span className="font-semibold text-foreground">{r.service?.replace(/_/g, " ")}</span>
              {r.district && ` · ${r.district}`} — {r.comment || `rating ${r.rating}/5`}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
