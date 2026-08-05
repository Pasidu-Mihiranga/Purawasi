import { useEffect, useState } from "react";
import { AlertTriangle, Clock, TrendingUp } from "lucide-react";
import { adminTiming, type TimingIntelligence, type TimingRow } from "@/lib/api";
import { cn } from "@/lib/cn";

const WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;

/** Never let a seeded prior be read as a measurement. */
function SourceBadge({ row }: { row: TimingRow }) {
  const observed = row.source === "community_observed";
  const official = row.source === "official";
  return (
    <span
      className={cn(
        "shrink-0 whitespace-nowrap rounded-lg px-1.5 py-0.5 text-[10px] font-semibold shadow-neu-inset-sm",
        official || observed ? "text-accent-secondary" : "text-muted",
      )}
    >
      {official
        ? "official"
        : observed
          ? `${row.sample_size} reports`
          : "estimate only"}
    </span>
  );
}

export function TimingBoard() {
  const [data, setData] = useState<TimingIntelligence | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    adminTiming().then(setData).catch((e) => setErr(String(e)));
  }, []);

  if (err) return <p className="text-xs text-muted">Timing intelligence unavailable.</p>;
  if (!data) return <p className="text-xs text-muted">Loading timing intelligence…</p>;

  const maxWeekday = Math.max(1, ...Object.values(data.observed_weekday_minutes));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 font-display font-bold">
          <Clock className="h-4 w-4 text-accent" /> Visit timing intelligence
        </h2>
        <span className="text-[11px] text-muted">
          {data.total_observations} citizen report{data.total_observations === 1 ? "" : "s"}
          {" · "}
          {data.services_with_observed_data} of{" "}
          {data.services_with_observed_data + data.services_still_on_prior} services
          have real data
        </span>
      </div>

      <p className="rounded-xl bg-base p-3 text-[11px] leading-relaxed text-muted shadow-neu-inset-sm">
        {data.disclaimer} A service needs {data.promote_after_observations} reports
        before it counts as observed.
      </p>

      {data.biggest_gaps.length > 0 ? (
        <section className="space-y-2">
          <h3 className="flex items-center gap-1.5 text-sm font-bold">
            <TrendingUp className="h-3.5 w-3.5 text-accent" />
            Where reality differs most from the estimate
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[34rem] text-xs">
              <thead>
                <tr className="text-left text-muted">
                  <th className="py-1 pr-3 font-semibold">Service</th>
                  <th className="py-1 pr-3 font-semibold">District</th>
                  <th className="py-1 pr-3 text-right font-semibold">Estimated</th>
                  <th className="py-1 pr-3 text-right font-semibold">Reported</th>
                  <th className="py-1 pr-3 text-right font-semibold">Ratio</th>
                  <th className="py-1 font-semibold">Evidence</th>
                </tr>
              </thead>
              <tbody>
                {data.biggest_gaps.map((row, i) => (
                  <tr key={i} className="border-t border-placeholder/20">
                    <td className="py-1.5 pr-3 text-foreground">{row.service}</td>
                    <td className="py-1.5 pr-3 text-muted">{row.district ?? "all"}</td>
                    <td className="py-1.5 pr-3 text-right tabular-nums text-muted">
                      {row.prior_minutes ?? "—"}
                    </td>
                    <td className="py-1.5 pr-3 text-right tabular-nums text-foreground">
                      {row.current_estimate_minutes ?? "—"}
                    </td>
                    <td
                      className={cn(
                        "py-1.5 pr-3 text-right font-bold tabular-nums",
                        (row.gap_ratio ?? 1) > 1.2 ? "text-accent" : "text-accent-secondary",
                      )}
                    >
                      {row.gap_ratio ? `${row.gap_ratio}×` : "—"}
                    </td>
                    <td className="py-1.5">
                      <SourceBadge row={row} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <p className="rounded-xl bg-base p-3 text-xs text-muted shadow-neu-inset-sm">
          No service has enough citizen reports yet to compare against its
          estimate. Every reported visit moves one closer.
        </p>
      )}

      {Object.keys(data.observed_weekday_minutes).length > 0 && (
        <section className="space-y-2">
          <h3 className="text-sm font-bold">Reported wait by weekday</h3>
          <div className="space-y-1">
            {WEEKDAYS.filter((d) => data.observed_weekday_minutes[d]).map((day) => {
              const value = data.observed_weekday_minutes[day];
              return (
                <div key={day} className="flex items-center gap-2 text-xs">
                  <span className="w-8 shrink-0 uppercase text-muted">{day}</span>
                  <div className="h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-base shadow-neu-inset-sm">
                    <div
                      className="h-full rounded-full bg-accent"
                      style={{ width: `${(value / maxWeekday) * 100}%` }}
                    />
                  </div>
                  <span className="w-14 shrink-0 text-right tabular-nums text-foreground">
                    {value} min
                  </span>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {data.turned_away.length > 0 && (
        <section className="space-y-2">
          <h3 className="flex items-center gap-1.5 text-sm font-bold">
            <AlertTriangle className="h-3.5 w-3.5 text-accent-saffron" />
            Wasted trips reported
          </h3>
          <div className="flex flex-wrap gap-1.5">
            {data.turned_away.map(([label, count]) => (
              <span
                key={label}
                className="rounded-lg px-2 py-1 text-[11px] shadow-neu-inset-sm"
              >
                {label}: <span className="font-bold text-accent">{count}</span>
              </span>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
