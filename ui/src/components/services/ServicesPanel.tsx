import { useEffect, useState } from "react";
import {
  Checklist,
  DISTRICTS,
  Office,
  SERVICES,
  getChecklist,
  getOffices,
} from "@/lib/services";
import { Download, MessageSquarePlus } from "lucide-react";
import { NeuButton } from "@/components/neu";
import { servicePackUrl } from "@/lib/utilities";
import { ServiceChecklist } from "./ServiceChecklist";
import { JourneyTimeline } from "./JourneyTimeline";
import { OfficeRoutingCard } from "./OfficeRoutingCard";
import { EnrichmentPopup } from "./EnrichmentPopup";
import { instantiateChecklist } from "@/lib/tasks";

export function ServicesPanel() {
  const [service, setService] = useState("passport");
  const [district, setDistrict] = useState("");
  const [checklist, setChecklist] = useState<Checklist | null>(null);
  const [offices, setOffices] = useState<Office[]>([]);
  const [loading, setLoading] = useState(false);
  const [showReport, setShowReport] = useState(false);
  const [savingTasks, setSavingTasks] = useState(false);
  const [taskMessage, setTaskMessage] = useState<string | null>(null);

  async function saveChecklistToTasks() {
    setSavingTasks(true);
    setTaskMessage(null);
    try {
      const created = await instantiateChecklist(service, district || undefined);
      setTaskMessage(created.length ? `${created.length} tasks added to Action Center.` : "Your Action Center already has this checklist.");
      window.dispatchEvent(new CustomEvent("purawasi:tasks-updated"));
    } catch {
      setTaskMessage("Sign in with a guest session before saving tasks.");
    } finally {
      setSavingTasks(false);
    }
  }

  useEffect(() => {
    setLoading(true);
    Promise.all([
      getChecklist(service, district || undefined),
      getOffices(service, district || undefined),
    ])
      .then(([c, o]) => {
        setChecklist(c);
        setOffices(o);
      })
      .finally(() => setLoading(false));
  }, [service, district]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap gap-3">
        <select
          value={service}
          onChange={(e) => setService(e.target.value)}
          className="rounded-2xl bg-base px-4 py-2.5 shadow-neu-inset text-foreground outline-none"
          aria-label="Service"
        >
          {SERVICES.map((s) => (
            <option key={s.id} value={s.id}>
              {s.label}
            </option>
          ))}
        </select>
        <select
          value={district}
          onChange={(e) => setDistrict(e.target.value)}
          className="rounded-2xl bg-base px-4 py-2.5 shadow-neu-inset text-foreground outline-none"
          aria-label="District"
        >
          <option value="">All districts</option>
          {DISTRICTS.map((d) => (
            <option key={d} value={d}>
              {d}
            </option>
          ))}
        </select>
        <a
          href={servicePackUrl(service, district || undefined)}
          target="_blank"
          rel="noreferrer"
          className="ml-auto rounded-2xl bg-base px-5 py-3 font-display font-semibold text-sm shadow-neu hover:-translate-y-px hover:shadow-neu-hover active:translate-y-0.5 active:shadow-neu-inset-sm transition-all duration-300 flex items-center gap-2 text-accent"
        >
          <Download className="h-4 w-4" />
          Service pack (PDF)
        </a>
        <NeuButton onClick={() => setShowReport(true)} className="text-sm">
          <span className="flex items-center gap-2">
            <MessageSquarePlus className="h-4 w-4" />
            Report missing
          </span>
        </NeuButton>
        <NeuButton onClick={saveChecklistToTasks} disabled={savingTasks} className="text-sm text-accent">
          {savingTasks ? "Saving…" : "Add to my tasks"}
        </NeuButton>
      </div>
      {taskMessage && <p className="text-xs font-semibold text-accent">{taskMessage}</p>}

      {showReport && (
        <EnrichmentPopup
          service={service}
          district={district || undefined}
          onClose={() => setShowReport(false)}
        />
      )}

      {loading && <p className="text-muted">Loading…</p>}

      {checklist && !loading && (
        <div className="grid gap-6 lg:grid-cols-2">
          <section className="space-y-3">
            <h3 className="font-display font-bold text-lg">Required documents</h3>
            <ServiceChecklist items={checklist.items} />
          </section>
          <div className="space-y-6">
            {checklist.eligibility?.length > 0 && (
              <section className="space-y-2">
                <h3 className="font-display font-bold text-lg">Who is eligible</h3>
                <ul className="rounded-2xl bg-base p-4 shadow-neu-inset space-y-1 text-sm text-muted">
                  {checklist.eligibility.map((e, i) => (
                    <li key={i}>• {e}</li>
                  ))}
                </ul>
              </section>
            )}
            {checklist.journey?.length > 0 && (
              <section className="space-y-3">
                <h3 className="font-display font-bold text-lg">Your journey</h3>
                <JourneyTimeline steps={checklist.journey} />
              </section>
            )}
            <section className="space-y-3">
              <h3 className="font-display font-bold text-lg">Where to go</h3>
              <OfficeRoutingCard offices={offices} />
            </section>
          </div>
        </div>
      )}
    </div>
  );
}
