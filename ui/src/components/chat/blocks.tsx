import { useState } from "react";
import { Bell, Building2, CalendarClock, CheckCircle2, Circle, MapPin, Route, Users } from "lucide-react";
import { scheduleReminder } from "@/lib/analytics";
import { cn } from "@/lib/cn";
import { dedupeOffices } from "@/lib/services";
import { FlowChart } from "./FlowChart";
import type { Block } from "./types";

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
  if (!data.items?.length) return null;
  return (
    <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm space-y-2 animate-fade-in-up">
      <div className="flex items-center gap-2 text-sm font-display font-bold text-foreground">
        <CheckCircle2 className="h-4 w-4 text-accent" />
        Checklist{data.service ? ` · ${data.service}` : ""}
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
        <table className="w-full text-sm">
          <tbody>
            {Object.entries(fields).map(([k, v]) => (
              <tr key={k}>
                <td className="py-0.5 pr-3 text-muted">{k}</td>
                <td className="py-0.5 text-foreground">{String(v)}</td>
              </tr>
            ))}
          </tbody>
        </table>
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
