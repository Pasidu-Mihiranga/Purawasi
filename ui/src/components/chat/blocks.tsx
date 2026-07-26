import { useState } from "react";
import {
  AlertTriangle,
  Bell,
  Building2,
  CalendarClock,
  CheckCircle2,
  Circle,
  MapPin,
  Route,
  Users,
  X,
} from "lucide-react";
import { answerFollowUp } from "@/lib/api";
import { scheduleReminder } from "@/lib/analytics";
import { cn } from "@/lib/cn";
import { dedupeOffices } from "@/lib/services";
import { instantiateChecklist } from "@/lib/tasks";
import { FlowChart } from "./FlowChart";
import type { Block, FollowUpQuestionData, VisitPlanData } from "./types";

interface ChecklistItem {
  label: string;
  description?: string;
  required?: boolean;
  source?: string;
}
interface Office {
  name: string;
  district?: string;
  address?: string;
}

function ChecklistBlock({ data }: { data: { service?: string; items: ChecklistItem[] } }) {
  const [saving, setSaving] = useState(false);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);
  if (!data.items?.length) return null;

  async function saveTasks() {
    if (!data.service) return;
    setSaving(true);
    setSavedMessage(null);
    try {
      const created = await instantiateChecklist(data.service);
      setSavedMessage(created.length ? `${created.length} tasks added to Action Center.` : "Already in Action Center.");
      window.dispatchEvent(new CustomEvent("purawasi:tasks-updated"));
    } catch {
      setSavedMessage("Start a guest session before saving tasks.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm space-y-2 animate-fade-in-up">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-display font-bold text-foreground">
          <CheckCircle2 className="h-4 w-4 text-accent" />
          Checklist{data.service ? ` · ${data.service}` : ""}
        </div>
        {data.service && (
          <button
            type="button"
            onClick={saveTasks}
            disabled={saving}
            className="rounded-xl px-3 py-2 text-xs font-semibold text-accent shadow-neu-sm transition-all hover:shadow-neu disabled:opacity-50"
          >
            {saving ? "Saving…" : "Add to my tasks"}
          </button>
        )}
      </div>
      <ul className="space-y-1.5">
        {data.items.map((it, i) => {
          const community = it.source === "community";
          return (
            <li key={i} className="flex items-start gap-2 text-sm">
              <Circle className="mt-1 h-3 w-3 shrink-0 text-muted" />
              <div>
                <span className="text-foreground">{it.label}</span>
                {community && (
                  <span className="ml-2 inline-flex items-center gap-1 rounded-lg px-1.5 py-0.5 text-[10px] text-accent-secondary shadow-neu-inset-sm">
                    <Users className="h-2.5 w-2.5" /> reported by citizens
                  </span>
                )}
                {it.description && <p className="text-xs text-muted">{it.description}</p>}
              </div>
            </li>
          );
        })}
      </ul>
      {savedMessage && <p className="text-xs font-semibold text-accent-secondary">{savedMessage}</p>}
    </div>
  );
}

function JourneyBlock({ data }: { data: { steps: string[] } }) {
  if (!data.steps?.length) return null;
  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm space-y-3 animate-fade-in-up">
      <div className="flex items-center gap-2 text-sm font-display font-bold text-foreground">
        <Route className="h-4 w-4 text-accent" />
        Your journey
      </div>
      <ol className="space-y-2">
        {data.steps.map((s, i) => (
          <li key={i} className="flex items-center gap-3 text-sm">
            <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-base text-xs font-bold text-accent shadow-neu-sm">
              {i + 1}
            </span>
            <span className="text-foreground">{s}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

function OfficeBlock({ data }: { data: { offices: Office[] } }) {
  const offices = dedupeOffices(data.offices ?? []);
  if (!offices.length) return null;
  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm space-y-2 animate-fade-in-up">
      <div className="flex items-center gap-2 text-sm font-display font-bold text-foreground">
        <Building2 className="h-4 w-4 text-accent" />
        Where to go
      </div>
      {offices.map((o, i) => (
        <div key={i} className="rounded-xl bg-base p-3 shadow-neu-sm">
          <p className="text-sm font-semibold text-foreground">{o.name}</p>
          {(o.address || o.district) && (
            <p className="flex items-center gap-1 text-xs text-muted">
              <MapPin className="h-3 w-3" />
              {o.address || o.district}
            </p>
          )}
        </div>
      ))}
    </div>
  );
}

function ScheduleBlock({
  data,
}: {
  data: { service?: string; district?: string; interest_id?: string };
}) {
  const [reminderSet, setReminderSet] = useState<string | null>(null);
  if (!data.service) return null;
  const svcLabel = data.service.replace(/_/g, " ");

  async function setReminder(days: number, label: string) {
    const at = Date.now() / 1000 + days * 86400;
    try {
      await scheduleReminder(data.service!, at, {
        title: `Office visit: ${svcLabel}`,
        interest_id: data.interest_id,
        district: data.district,
      });
      setReminderSet(label);
    } catch {
      /* ignore */
    }
  }

  return (
    <div className="rounded-2xl border border-accent-gold/30 bg-base p-4 shadow-neu-inset-sm space-y-3 animate-fade-in-up">
      <div className="flex items-center gap-2 text-sm font-display font-bold text-accent">
        <CalendarClock className="h-4 w-4" />
        Schedule your office visit · {svcLabel}
      </div>
      <p className="text-xs text-muted leading-relaxed">
        Pick when you plan to visit. We'll remind you then and ask for feedback after your visit — not now.
      </p>
      <div className="flex flex-wrap gap-2">
        {[
          [1, "Tomorrow"],
          [3, "In 3 days"],
          [7, "In 1 week"],
        ].map(([d, label]) => (
          <button
            key={d}
            type="button"
            onClick={() => setReminder(d as number, label as string)}
            className={cn(
              "rounded-xl px-3 py-2 text-xs font-semibold transition-all min-h-[40px]",
              reminderSet === label
                ? "bg-accent text-white shadow-neu-inset-sm"
                : "text-muted shadow-neu-sm hover:text-accent",
            )}
          >
            {reminderSet === label ? "✓ " : ""}
            {label}
          </button>
        ))}
      </div>
      {reminderSet && (
        <p className="text-xs text-accent-secondary flex items-center gap-1">
          <Bell className="h-3.5 w-3.5" />
          Reminder set — we'll ask how your visit went when it's due.
        </p>
      )}
    </div>
  );
}

/** Label + tone for where a timing number came from. Never says "official"
 *  for a seeded prior — see config/service_operations.yaml. */
function provenanceLabel(data: VisitPlanData): { text: string; tone: string } {
  if (data.provenance === "official") {
    return { text: "Official department data", tone: "text-accent-secondary" };
  }
  if (data.provenance === "community_observed") {
    return { text: `Based on ${data.sample_size} citizen reports`, tone: "text-accent-secondary" };
  }
  return { text: "Planning estimate — not measured data", tone: "text-muted" };
}

function VisitPlanBlock({ data }: { data: VisitPlanData }) {
  if (!data?.available) return null;
  const best = data.recommended_days?.[0];
  const provenance = provenanceLabel(data);

  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm space-y-3 animate-fade-in-up">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-sm font-display font-bold text-foreground">
          <CalendarClock className="h-4 w-4 text-accent" />
          When to go
        </div>
        <span className={cn("text-[10px] font-semibold", provenance.tone)}>{provenance.text}</span>
      </div>

      <div className="grid gap-2 sm:grid-cols-2">
        {best && (
          <div className="rounded-xl bg-base p-3 shadow-neu-sm">
            <p className="text-[11px] text-muted">Quietest day soon</p>
            <p className="text-sm font-bold text-accent">{best.weekday}</p>
            <p className="text-xs text-muted">{best.day}</p>
          </div>
        )}
        {data.arrive_by && (
          <div className="rounded-xl bg-base p-3 shadow-neu-sm">
            <p className="text-[11px] text-muted">Try to arrive by</p>
            <p className="text-sm font-bold text-accent">{data.arrive_by}</p>
            {data.token_cutoff && (
              <p className="text-xs text-muted">Tokens stop ~{data.token_cutoff}</p>
            )}
          </div>
        )}
        {data.expected_on_site_minutes && (
          <div className="rounded-xl bg-base p-3 shadow-neu-sm">
            <p className="text-[11px] text-muted">Likely time at the office</p>
            <p className="text-sm font-bold text-foreground">
              {data.expected_on_site_minutes[0]}–{data.expected_on_site_minutes[1]} min
            </p>
          </div>
        )}
        {data.expected_total_days && (
          <div className="rounded-xl bg-base p-3 shadow-neu-sm">
            <p className="text-[11px] text-muted">Whole process</p>
            <p className="text-sm font-bold text-foreground">
              ~{data.expected_total_days[0]}–{data.expected_total_days[1]} days
            </p>
            {data.typical_trips > 1 && (
              <p className="text-xs text-muted">about {data.typical_trips} visits</p>
            )}
          </div>
        )}
      </div>

      {(data.quietest_weekdays?.length > 0 || data.busiest_weekdays?.length > 0) && (
        <div className="flex flex-wrap gap-1.5 text-[11px]">
          {data.quietest_weekdays?.map((d) => (
            <span key={`q-${d}`} className="rounded-lg px-2 py-0.5 text-accent-secondary shadow-neu-inset-sm">
              {d} · usually quieter
            </span>
          ))}
          {data.busiest_weekdays?.map((d) => (
            <span key={`b-${d}`} className="rounded-lg px-2 py-0.5 text-accent shadow-neu-inset-sm">
              {d} · usually busiest
            </span>
          ))}
        </div>
      )}

      {data.warnings?.length > 0 && (
        <ul className="space-y-1">
          {data.warnings.map((w, i) => (
            <li key={i} className="flex items-start gap-1.5 text-xs text-muted">
              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0 text-accent-saffron" />
              <span className="min-w-0">{w}</span>
            </li>
          ))}
        </ul>
      )}

      {data.online_alternative?.url && (
        <a
          href={data.online_alternative.url}
          target="_blank"
          rel="noreferrer noopener"
          className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl px-3 py-2 text-xs font-semibold text-accent shadow-neu-sm transition-all hover:shadow-neu"
        >
          Try the online service
        </a>
      )}

      <p className="text-[10px] leading-relaxed text-muted">{data.disclaimer}</p>
    </div>
  );
}

/**
 * One optional clarifying question, shown as tappable chips. Always dismissible:
 * the answer above is already complete, so this only offers to sharpen the next
 * one. Districts have no fixed options, so they take free text.
 */
function FollowUpQuestionBlock({ data }: { data: FollowUpQuestionData }) {
  const [answered, setAnswered] = useState<string | null>(null);
  const [dismissed, setDismissed] = useState(false);
  const [freeText, setFreeText] = useState("");
  const [busy, setBusy] = useState(false);

  if (!data?.question || dismissed) return null;

  const sessionId = localStorage.getItem("purawasi_session_id");

  async function send(value: string | null) {
    if (!sessionId || busy) return;
    setBusy(true);
    try {
      await answerFollowUp(sessionId, data.id, value);
      if (value === null) setDismissed(true);
      else setAnswered(value);
    } finally {
      setBusy(false);
    }
  }

  if (answered) {
    const label = data.options.find((o) => o.value === answered)?.label ?? answered;
    return (
      <p className="px-1 text-xs text-accent-secondary">
        ✓ Noted: {label}. I'll use that from now on.
      </p>
    );
  }

  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm space-y-3 animate-fade-in-up">
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 text-sm text-foreground">{data.question}</p>
        <button
          type="button"
          onClick={() => send(null)}
          aria-label="Dismiss this question"
          className="grid h-8 w-8 shrink-0 place-items-center rounded-xl text-muted shadow-neu-sm hover:text-accent"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>

      {data.options.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {data.options.map((o) => (
            <button
              key={o.value}
              type="button"
              disabled={busy}
              onClick={() => send(o.value)}
              className="min-h-[40px] rounded-xl px-3 py-2 text-xs font-semibold text-accent shadow-neu-sm transition-all hover:shadow-neu disabled:opacity-50"
            >
              {o.label}
            </button>
          ))}
        </div>
      ) : (
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (freeText.trim()) send(freeText.trim());
          }}
        >
          <input
            value={freeText}
            onChange={(e) => setFreeText(e.target.value)}
            placeholder="Type your district"
            aria-label={data.question}
            className="min-h-[40px] min-w-0 flex-1 rounded-xl bg-base px-3 py-2 text-xs text-foreground shadow-neu-inset-sm outline-none"
          />
          <button
            type="submit"
            disabled={busy || !freeText.trim()}
            className="min-h-[40px] rounded-xl px-3 py-2 text-xs font-semibold text-accent shadow-neu-sm disabled:opacity-50"
          >
            Save
          </button>
        </form>
      )}
    </div>
  );
}

function DocReportBlock({ data }: { data: Record<string, unknown> }) {
  const fields = (data.fields as Record<string, unknown>) || {};
  const quality = (data.quality as Record<string, unknown>) || {};
  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm space-y-2 animate-fade-in-up">
      <div className="text-sm font-display font-bold text-foreground">Document analysis</div>
      {Object.keys(quality).length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(quality).map(([k, v]) => (
            <span key={k} className="rounded-lg bg-base px-2 py-0.5 text-[11px] text-muted shadow-neu-inset-sm">
              {k}: <span className="text-foreground">{String(v)}</span>
            </span>
          ))}
        </div>
      )}
      {Object.keys(fields).length > 0 && (
        // Wide OCR values must scroll inside the card, never widen the page.
        <div className="overflow-x-auto">
        <table className="w-full min-w-[18rem] text-sm">
          <tbody>
            {Object.entries(fields).map(([k, v]) => (
              <tr key={k}>
                <td className="py-0.5 pr-3 text-muted">{k}</td>
                <td className="py-0.5 text-foreground">{String(v)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      )}
    </div>
  );
}

export function BlockRenderer({ blocks }: { blocks?: Block[] }) {
  if (!blocks?.length) return null;
  return (
    <div className={cn("space-y-2 pt-1")}>
      {blocks.map((b, i) => {
        switch (b.kind) {
          case "checklist":
            return <ChecklistBlock key={i} data={b.data as never} />;
          case "journey":
            return <JourneyBlock key={i} data={b.data as never} />;
          case "office":
            return <OfficeBlock key={i} data={b.data as never} />;
          case "doc_report":
            return <DocReportBlock key={i} data={b.data as never} />;
          case "visit_plan":
            return <VisitPlanBlock key={i} data={b.data as VisitPlanData} />;
          case "followup_question":
            return <FollowUpQuestionBlock key={i} data={b.data as FollowUpQuestionData} />;
          case "flow":
            return (
              <FlowChart
                key={i}
                title={(b.data as { title?: string }).title}
                steps={(b.data as { steps: string[] }).steps}
              />
            );
          case "schedule":
          case "follow_up":
            return <ScheduleBlock key={i} data={b.data as never} />;
          default:
            return null;
        }
      })}
    </div>
  );
}
