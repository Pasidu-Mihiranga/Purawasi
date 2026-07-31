import { useEffect, useState } from "react";
import { AnalyticsFilters, Bottlenecks, getBottlenecks } from "@/lib/analytics";

function StatList({ title, rows }: { title: string; rows: [string, number][] }) {
  const max = Math.max(1, ...rows.map((r) => r[1]));
  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu">
      <h4 className="font-display font-semibold mb-3">{title}</h4>
      {rows.length === 0 ? (
        <p className="text-sm text-muted">No data yet.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map(([label, count]) => (
            <li key={label} className="space-y-1">
              <div className="flex justify-between text-sm">
                <span className="text-foreground truncate pr-2">{label}</span>
                <span className="text-muted">{count}</span>
              </div>
              <div className="h-2 rounded-full bg-base shadow-neu-inset-sm overflow-hidden">
                <div
                  className="h-full rounded-full bg-accent"
                  style={{ width: `${(count / max) * 100}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function BottleneckBoard({ filters = {} }: { filters?: AnalyticsFilters }) {
  const [data, setData] = useState<Bottlenecks | null>(null);

  useEffect(() => {
    getBottlenecks(filters).then(setData);
  }, [filters]);

  if (!data) return <p className="text-muted">No analytics access.</p>;

  return (
    <div className="grid gap-4 md:grid-cols-2">
      <StatList title="Most-requested services" rows={data.top_services} />
      <StatList title="Demand by district" rows={data.top_districts} />
      <StatList title="Where citizens get stuck" rows={data.stuck_steps} />
      <StatList title="Reported friction" rows={data.reported_friction} />
    </div>
  );
}
