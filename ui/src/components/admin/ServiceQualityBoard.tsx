import { useEffect, useState } from "react";
import { AlertTriangle, Building2, TrendingUp, UserCheck } from "lucide-react";
import { AnalyticsFilters, getServiceQuality, ServiceQuality } from "@/lib/analytics";

function RankList({
  title,
  icon: Icon,
  items,
  empty,
}: {
  title: string;
  icon: typeof TrendingUp;
  items: [string, number][];
  empty: string;
}) {
  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm">
      <div className="mb-2 flex items-center gap-2 text-sm font-bold">
        <Icon className="h-4 w-4 text-accent" />
        {title}
      </div>
      {items.length === 0 ? (
        <p className="text-xs text-muted">{empty}</p>
      ) : (
        <ul className="space-y-1">
          {items.map(([label, n]) => (
            <li key={label} className="flex items-center justify-between text-xs">
              <span className="truncate text-muted">{label.replace(/_/g, " ")}</span>
              <span className="ml-2 shrink-0 font-bold tabular-nums text-foreground">{n}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function ServiceQualityBoard({ filters = {} }: { filters?: AnalyticsFilters }) {
  const [data, setData] = useState<ServiceQuality | null>(null);

  useEffect(() => {
    getServiceQuality(filters).then(setData);
    const id = setInterval(() => getServiceQuality(filters).then(setData), 15000);
    return () => clearInterval(id);
  }, [filters]);

  if (!data) return null;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <div className="rounded-2xl bg-base p-3 shadow-neu-inset-sm">
          <p className="text-xs text-muted">Active pursuits</p>
          <p className="text-xl font-bold">{data.active_interests}</p>
        </div>
        <div className="rounded-2xl bg-base p-3 shadow-neu-inset-sm">
          <p className="text-xs text-muted">Pending reminders</p>
          <p className="text-xl font-bold">{data.pending_reminders}</p>
        </div>
        <div className="rounded-2xl bg-base p-3 shadow-neu-inset-sm">
          <p className="text-xs text-muted">Delay reports</p>
          <p className="text-xl font-bold text-rose-500">
            {data.delay_by_service.reduce((a, [, n]) => a + n, 0)}
          </p>
        </div>
        <div className="rounded-2xl bg-base p-3 shadow-neu-inset-sm">
          <p className="text-xs text-muted">Positive feedback</p>
          <p className="text-xl font-bold text-accent">{data.positive_feedback_count}</p>
        </div>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <RankList
          title="Most searched services"
          icon={TrendingUp}
          items={data.demand_by_service}
          empty="No service searches yet."
        />
        <RankList
          title="Delay reports by service"
          icon={AlertTriangle}
          items={data.delay_by_service}
          empty="No delay reports yet."
        />
        <RankList
          title="Friction by office"
          icon={Building2}
          items={data.delay_by_office}
          empty="No office-specific delays reported."
        />
        <RankList
          title="Officer mentions"
          icon={UserCheck}
          items={data.officer_mentions}
          empty="No officer feedback yet."
        />
      </div>

      {data.community_delay_reports.length > 0 && (
        <div className="rounded-2xl bg-base p-4 shadow-neu space-y-2">
          <h4 className="font-display font-semibold">Community-reported issues (pending review)</h4>
          {data.community_delay_reports.map((r, i) => (
            <div key={i} className="rounded-xl bg-base px-3 py-2 text-xs shadow-neu-inset-sm">
              <span className="font-semibold text-foreground">
                {r.service?.replace(/_/g, " ")} · {r.district}
              </span>
              {r.office && <span className="text-muted"> · {r.office}</span>}
              <span className="ml-2 rounded-lg px-1.5 py-0.5 text-[10px] shadow-neu-sm">
                {r.confirm_count} confirmation{r.confirm_count !== 1 ? "s" : ""}
              </span>
              <p className="mt-1 text-muted">{r.description}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
