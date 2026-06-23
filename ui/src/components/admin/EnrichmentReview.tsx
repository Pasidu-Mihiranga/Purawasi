import { useEffect, useState } from "react";
import { Check, X } from "lucide-react";
import { NeuButton } from "@/components/neu";
import {
  EnrichmentItem,
  getEnrichmentQueue,
  promoteEnrichment,
  rejectEnrichment,
} from "@/lib/services";

/** Admin approve/reject of community reports (plan §8, §10). */
export function EnrichmentReview() {
  const [items, setItems] = useState<EnrichmentItem[]>([]);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    setItems(await getEnrichmentQueue());
    setLoading(false);
  }

  useEffect(() => {
    load();
  }, []);

  async function act(id: string, fn: (id: string) => Promise<unknown>) {
    await fn(id);
    load();
  }

  if (loading) return <p className="text-muted">Loading…</p>;
  if (!items.length)
    return <p className="text-muted">No pending community reports.</p>;

  return (
    <div className="space-y-3">
      {items.map((it) => (
        <div key={it.id} className="rounded-2xl bg-base p-4 shadow-neu flex items-center gap-4">
          <div className="grid place-items-center rounded-xl bg-base shadow-neu-inset-sm h-10 w-10 text-sm font-bold text-accent shrink-0">
            {it.confirm_count}
          </div>
          <div className="flex-1 min-w-0">
            <p className="font-display font-semibold">{it.description}</p>
            <p className="text-xs text-muted">
              {it.service} · {it.district} · {it.type}
            </p>
          </div>
          <div className="flex gap-2 shrink-0">
            <NeuButton
              variant="primary"
              onClick={() => act(it.id, promoteEnrichment)}
              aria-label="Promote"
            >
              <Check className="h-4 w-4" />
            </NeuButton>
            <NeuButton onClick={() => act(it.id, rejectEnrichment)} aria-label="Reject">
              <X className="h-4 w-4" />
            </NeuButton>
          </div>
        </div>
      ))}
    </div>
  );
}
