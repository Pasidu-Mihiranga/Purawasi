import { useCallback, useEffect, useState } from "react";
import { Bell, ClipboardList, Inbox } from "lucide-react";
import { DocumentChecklist } from "./DocumentChecklist";
import { ServiceTrackCard } from "./ServiceTrackCard";
import { getActionCenter, type ActionCenterData } from "@/lib/tasks";

/**
 * "My Services" — the citizen's own view of everything they have in progress.
 *
 * Replaces the old Action Center accordion, which showed a flat, ungrouped
 * slice of six tasks with no indication of which service they belonged to.
 */
export function MyServicesPanel({ refreshKey = 0 }: { refreshKey?: number }) {
  const [data, setData] = useState<ActionCenterData | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setData(await getActionCenter());
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  useEffect(() => {
    const handler = () => load();
    window.addEventListener("purawasi:tasks-updated", handler);
    return () => window.removeEventListener("purawasi:tasks-updated", handler);
  }, [load]);

  const tracks = data?.tracks ?? [];
  const active = tracks.filter((t) => t.status !== "completed");
  const finished = tracks.filter((t) => t.status === "completed");
  const standalone = data?.standalone_tasks ?? [];
  const reminders = data?.pending_reminders ?? [];

  if (loading) {
    return <p className="p-4 text-sm text-muted">Loading your services…</p>;
  }

  const empty = !tracks.length && !standalone.length;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h2 className="font-display text-lg font-bold text-foreground">My Services</h2>
          <p className="text-xs text-muted">
            {data?.open_task_count ?? 0} open step
            {(data?.open_task_count ?? 0) === 1 ? "" : "s"}
            {active.length ? ` across ${active.length} service${active.length === 1 ? "" : "s"}` : ""}
          </p>
        </div>
        {reminders.length > 0 && (
          <span className="inline-flex items-center gap-1.5 rounded-xl px-2.5 py-1.5 text-[11px] font-semibold text-accent shadow-neu-inset-sm">
            <Bell className="h-3 w-3" />
            {reminders.length} upcoming
          </span>
        )}
      </header>

      {empty && (
        <div className="rounded-2xl bg-base p-6 text-center shadow-neu-inset-sm">
          <Inbox className="mx-auto h-6 w-6 text-placeholder" />
          <p className="mt-2 text-sm text-muted">Nothing here yet.</p>
          <p className="mt-1 text-xs text-muted">
            Ask about a government service in chat, then tap “Add to my tasks” to
            start tracking it here.
          </p>
        </div>
      )}

      {active.length > 0 && (
        <div className="space-y-3">
          {active.map((track, i) => (
            <ServiceTrackCard
              key={track.id}
              track={track}
              defaultOpen={i === 0 && active.length === 1}
              onChange={load}
            />
          ))}
        </div>
      )}

      {standalone.length > 0 && (
        <section className="space-y-2 rounded-2xl bg-base p-3 shadow-neu sm:p-4">
          <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-muted">
            <ClipboardList className="h-3 w-3" /> Other tasks
          </h3>
          <DocumentChecklist
            items={standalone}
            emptyLabel="No other tasks."
            onChange={load}
          />
        </section>
      )}

      {finished.length > 0 && (
        <section className="space-y-2">
          <h3 className="text-xs font-bold uppercase tracking-wide text-muted">
            Completed ({finished.length})
          </h3>
          <div className="space-y-2">
            {finished.map((track) => (
              <ServiceTrackCard key={track.id} track={track} onChange={load} />
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
