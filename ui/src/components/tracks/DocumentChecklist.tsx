import { useState } from "react";
import { Check, Circle, HelpCircle, Loader2 } from "lucide-react";
import { cn } from "@/lib/cn";
import { completeTask, markMissing, reopenTask, type CitizenTask } from "@/lib/tasks";

interface Props {
  items: CitizenTask[];
  emptyLabel: string;
  /** Offer "I don't have this" — only meaningful for documents. */
  allowMarkMissing?: boolean;
  onChange: () => void;
  onSpawned?: (service: string) => void;
}

function ItemRow({
  task,
  allowMarkMissing,
  onChange,
  onSpawned,
}: {
  task: CitizenTask;
  allowMarkMissing?: boolean;
  onChange: () => void;
  onSpawned?: (service: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [missingBusy, setMissingBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const done = task.status === "completed";

  async function toggle() {
    setBusy(true);
    try {
      if (done) await reopenTask(task.id);
      else await completeTask(task.id);
      onChange();
      window.dispatchEvent(new CustomEvent("purawasi:tasks-updated"));
    } catch {
      setNote("Could not save — please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function iDontHaveThis() {
    setMissingBusy(true);
    setNote(null);
    try {
      const result = await markMissing(task.id, task.district ?? undefined);
      if (result.spawned && result.track) {
        setNote(`Added "${result.track.title}" as its own checklist.`);
        onSpawned?.(result.track.service ?? "");
        onChange();
        window.dispatchEvent(new CustomEvent("purawasi:tasks-updated"));
      } else {
        setNote("This one you collect yourself — it isn't a separate application.");
      }
    } finally {
      setMissingBusy(false);
    }
  }

  return (
    <li
      className={cn(
        "rounded-xl px-2.5 py-2 shadow-neu-inset-sm transition-all duration-300",
        // "Dull" on done: faded and struck through, but still visible so nothing
        // appears to vanish when a citizen ticks it.
        done && "opacity-50 saturate-50",
        !done && task.priority === "high" && "border-l-2 border-accent-gold",
      )}
    >
      <div className="flex items-start gap-2">
        <button
          type="button"
          onClick={toggle}
          disabled={busy}
          aria-label={done ? `Reopen ${task.title}` : `Mark ${task.title} as ready`}
          className="mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-lg text-accent disabled:opacity-50"
        >
          {busy ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : done ? (
            <Check className="h-4 w-4" />
          ) : (
            <Circle className="h-4 w-4" />
          )}
        </button>

        <div className="min-w-0 flex-1">
          <p className={cn("text-sm leading-5 text-foreground", done && "line-through")}>
            {task.title}
          </p>
          {task.description && !done && (
            <p className="mt-0.5 text-xs leading-4 text-muted">{task.description}</p>
          )}
          {note && <p className="mt-1 text-xs font-semibold text-accent-secondary">{note}</p>}
        </div>

        {allowMarkMissing && !done && (
          <button
            type="button"
            onClick={iDontHaveThis}
            disabled={missingBusy}
            title="I don't have this document"
            aria-label={`I don't have ${task.title}`}
            className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-muted shadow-neu-sm hover:text-accent disabled:opacity-50"
          >
            {missingBusy ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <HelpCircle className="h-3.5 w-3.5" />
            )}
          </button>
        )}
      </div>
    </li>
  );
}

/**
 * One track's checklist. Completed items collapse into their own group rather
 * than disappearing, so progress stays visible and nothing feels lost.
 */
export function DocumentChecklist({
  items,
  emptyLabel,
  allowMarkMissing,
  onChange,
  onSpawned,
}: Props) {
  const [showDone, setShowDone] = useState(false);
  if (!items.length) return <p className="px-1 text-xs text-muted">{emptyLabel}</p>;

  const open = items.filter((i) => i.status !== "completed");
  const done = items.filter((i) => i.status === "completed");

  return (
    <div className="space-y-2">
      {open.length > 0 && (
        <ul className="space-y-1.5">
          {open.map((task) => (
            <ItemRow
              key={task.id}
              task={task}
              allowMarkMissing={allowMarkMissing}
              onChange={onChange}
              onSpawned={onSpawned}
            />
          ))}
        </ul>
      )}

      {done.length > 0 && (
        <div className="space-y-1.5">
          <button
            type="button"
            onClick={() => setShowDone((v) => !v)}
            aria-expanded={showDone}
            className="min-h-[36px] text-xs font-semibold text-muted hover:text-accent"
          >
            {showDone ? "▾" : "▸"} Done ({done.length})
          </button>
          {showDone && (
            <ul className="space-y-1.5">
              {done.map((task) => (
                <ItemRow key={task.id} task={task} onChange={onChange} />
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
