import { useCallback, useEffect, useState } from "react";
import { ChevronRight, ListTodo } from "lucide-react";
import { getActionCenter, type ActionCenterData } from "@/lib/tasks";

/**
 * Compact "My Services" summary for the sidebar. Deliberately not interactive
 * beyond navigation: the full surface is where work gets done, and duplicating
 * the checklist here was how the old Action Center became unreadable.
 */
export function TrackSummary({
  refreshKey = 0,
  onOpen,
}: {
  refreshKey?: number;
  onOpen: () => void;
}) {
  const [data, setData] = useState<ActionCenterData | null>(null);

  const load = useCallback(async () => {
    setData(await getActionCenter());
  }, []);

  useEffect(() => {
    load();
  }, [load, refreshKey]);

  useEffect(() => {
    const handler = () => load();
    window.addEventListener("purawasi:tasks-updated", handler);
    return () => window.removeEventListener("purawasi:tasks-updated", handler);
  }, [load]);

  const tracks = (data?.tracks ?? []).filter((t) => t.status !== "completed");
  const openCount = data?.open_task_count ?? 0;

  return (
    <section className="rounded-2xl bg-base p-3 shadow-neu" aria-label="My Services">
      <button
        type="button"
        onClick={onOpen}
        className="flex min-h-[44px] w-full items-center gap-2 text-left"
      >
        <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl bg-accent/10 text-accent">
          <ListTodo className="h-4 w-4" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-bold">My Services</span>
          <span className="block text-[11px] text-muted">
            {openCount} open step{openCount === 1 ? "" : "s"}
            {tracks.length ? ` · ${tracks.length} service${tracks.length === 1 ? "" : "s"}` : ""}
          </span>
        </span>
        <ChevronRight className="h-4 w-4 shrink-0 text-muted" />
      </button>

      {tracks.length > 0 && (
        <ul className="mt-3 space-y-1.5">
          {tracks.slice(0, 3).map((track) => (
            <li key={track.id} className="rounded-xl px-2 py-1.5 shadow-neu-inset-sm">
              <div className="flex items-center justify-between gap-2">
                <span className="min-w-0 truncate text-xs text-foreground">
                  {track.title}
                </span>
                <span className="shrink-0 text-[10px] font-semibold text-accent">
                  {track.progress.done}/{track.progress.total}
                </span>
              </div>
              <div
                className="mt-1 h-1 overflow-hidden rounded-full bg-base shadow-neu-inset-sm"
                role="progressbar"
                aria-valuenow={track.progress.percent}
                aria-valuemin={0}
                aria-valuemax={100}
                aria-label={`${track.title} progress`}
              >
                <div
                  className="h-full rounded-full bg-accent transition-[width] duration-500 motion-reduce:transition-none"
                  style={{ width: `${track.progress.percent}%` }}
                />
              </div>
            </li>
          ))}
          {tracks.length > 3 && (
            <li className="px-2 text-[11px] text-muted">+{tracks.length - 3} more</li>
          )}
        </ul>
      )}
    </section>
  );
}
