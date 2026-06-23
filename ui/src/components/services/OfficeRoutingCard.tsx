import { MapPin } from "lucide-react";
import { dedupeOffices, type Office } from "@/lib/services";

export function OfficeRoutingCard({ offices }: { offices: Office[] }) {
  const unique = dedupeOffices(offices);
  if (!unique.length) return <p className="text-muted text-sm">No office data for this selection.</p>;
  return (
    <div className="space-y-3">
      {unique.map((o, i) => (
        <div key={i} className="rounded-2xl bg-base p-4 shadow-neu flex gap-3">
          <div className="grid place-items-center rounded-xl bg-base shadow-neu-inset-sm h-9 w-9 shrink-0">
            <MapPin className="h-4 w-4 text-accent" />
          </div>
          <div>
            <p className="font-display font-semibold">{o.name}</p>
            {o.address && <p className="text-sm text-muted">{o.address}</p>}
            {o.district && <p className="text-xs text-muted">{o.district}</p>}
          </div>
        </div>
      ))}
    </div>
  );
}
