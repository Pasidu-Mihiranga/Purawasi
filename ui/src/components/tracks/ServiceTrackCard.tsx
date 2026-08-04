import { useEffect, useState } from "react";
import { CheckCircle2, ChevronDown, Loader2, MapPin, Route } from "lucide-react";
import { cn } from "@/lib/cn";
import {
  completeTask,
  getTrack,
  reopenTask,
  type ServiceTrack,
  type TrackDetail,
} from "@/lib/tasks";
import { DocumentChecklist } from "./DocumentChecklist";

/** Small progress ring. Reads as a glance-able "how far am I". */
function ProgressRing({ percent }: { percent: number }) {
  const radius = 16;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - Math.min(100, Math.max(0, percent)) / 100);
  return (
    <svg viewBox="0 0 40 40" className="h-10 w-10 shrink-0" role="img"
         aria-label={`${percent}% complete`}>
      <circle cx="20" cy="20" r={radius} fill="none" strokeWidth="4"
              className="stroke-placeholder/30" />
      <circle
        cx="20" cy="20" r={radius} fill="none" strokeWidth="4" strokeLinecap="round"
        className="stroke-accent transition-[stroke-dashoffset] duration-500 motion-reduce:transition-none"
        strokeDasharray={circumference} strokeDashoffset={offset}
        transform="rotate(-90 20 20)"
      />
      <text x="20" y="24" textAnchor="middle" className="fill-foreground"
            style={{ fontSize: 11, fontWeight: 700 }}>
        {percent}
      </text>
    </svg>
  );
}

export function ServiceTrackCard({
  track,
  defaultOpen = false,
  onChange,
}: {
  track: ServiceTrack;
  defaultOpen?: boolean;
  onChange: () => void;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const [detail, setDetail] = useState<TrackDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [closing, setClosing] = useState(false);

  const done = track.status === "completed";

  async function load() {
    setLoading(true);
    try {
      setDetail(await getTrack(track.id));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (open && !detail) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  async function refresh() {
    await load();
    onChange();
  }

  async function toggleTrack() {
    setClosing(true);
    try {
      if (done) await reopenTask(track.id);
      else await completeTask(track.id);
      await refresh();
      window.dispatchEvent(new CustomEvent("purawasi:tasks-updated"));
    } finally {
      setClosing(false);
    }
  }

  // A finished track collapses to one quiet line so it stops competing for
  // attention with work still outstanding.
  if (done) {
    return (
      <div className="flex items-center gap-2 rounded-2xl bg-base px-3 py-2.5 opacity-60 shadow-neu-inset-sm">
        <CheckCircle2 className="h-4 w-4 shrink-0 text-accent-secondary" />
        <span className="min-w-0 flex-1 truncate text-sm text-foreground line-through">
          {track.title}
        </span>
        <button
          type="button"
          onClick={toggleTrack}
          disabled={closing}
          className="min-h-[36px] shrink-0 rounded-lg px-2 text-xs font-semibold text-muted hover:text-accent"
        >
          Reopen
        </button>
      </div>
    );
  }

  const progress = track.progress;

  return (
    <section className="rounded-2xl bg-base p-3 shadow-neu sm:p-4">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 text-left"
      >
        <ProgressRing percent={progress.percent} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-bold text-foreground">
            {track.title}
          </span>
          <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted">
            <span>
              {progress.done} of {progress.total} done
            </span>
            {progress.required_remaining > 0 && (
              <span className="text-accent">
                · {progress.required_remaining} required left
              </span>
            )}
            {track.district && (
              <span className="inline-flex items-center gap-0.5">
                <MapPin className="h-2.5 w-2.5" />
                {track.district}
              </span>
            )}
          </span>
        </span>
        <ChevronDown
          className={cn(
            "h-4 w-4 shrink-0 text-muted transition-transform duration-300 motion-reduce:transition-none",
            open && "rotate-180",
          )}
        />
      </button>

      {progress.ready_to_complete && (
        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-xl bg-base p-2.5 shadow-neu-inset-sm">
          <span className="min-w-0 flex-1 text-xs text-accent-secondary">
            Everything required is ready. Finished with this service?
          </span>
          <button
            type="button"
            onClick={toggleTrack}
            disabled={closing}
            className="min-h-[40px] shrink-0 rounded-xl bg-accent px-3 py-2 text-xs font-bold text-white shadow-neu-sm disabled:opacity-50"
          >
            {closing ? "Saving…" : "Mark complete"}
          </button>
        </div>
      )}

      {open && (
        <div className="mt-3 space-y-4">
          {loading && !detail ? (
            <p className="flex items-center gap-2 text-xs text-muted">
              <Loader2 className="h-3 w-3 animate-spin" /> Loading…
            </p>
          ) : (
            detail && (
              <>
                <div className="space-y-2">
                  <h4 className="text-xs font-bold uppercase tracking-wide text-muted">
                    Documents
                  </h4>
                  <DocumentChecklist
                    items={detail.documents}
                    emptyLabel="No documents listed for this service."
                    allowMarkMissing
                    onChange={refresh}
                  />
                </div>

                {detail.steps.length > 0 && (
                  <div className="space-y-2">
                    <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-muted">
                      <Route className="h-3 w-3" /> Steps
                    </h4>
                    <DocumentChecklist
                      items={detail.steps}
                      emptyLabel="No steps listed."
                      onChange={refresh}
                    />
                  </div>
                )}
              </>
            )
          )}
        </div>
      )}
    </section>
  );
}
