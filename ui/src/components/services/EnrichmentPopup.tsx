import { useState } from "react";
import { X } from "lucide-react";
import { NeuButton, NeuInput } from "@/components/neu";
import { DISTRICTS, submitEnrichment } from "@/lib/services";

const TYPES = [
  { id: "document", label: "Extra document" },
  { id: "fee", label: "Extra fee" },
  { id: "step", label: "Extra step" },
  { id: "office", label: "Office detail" },
  { id: "other", label: "Other" },
];

/** Post-visit capture: "Did you come across anything not on this list?" (plan §7). */
export function EnrichmentPopup({
  service,
  district,
  onClose,
}: {
  service: string;
  district?: string;
  onClose: () => void;
}) {
  const [type, setType] = useState("document");
  const [selDistrict, setSelDistrict] = useState(district || "Colombo");
  const [description, setDescription] = useState("");
  const [done, setDone] = useState(false);

  async function submit() {
    if (!description.trim()) return;
    await submitEnrichment({ service, district: selDistrict, type, description });
    setDone(true);
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-foreground/20 backdrop-blur-sm p-0 sm:items-center sm:p-4">
      <div className="max-h-[90dvh] w-full max-w-md space-y-4 overflow-y-auto rounded-t-3xl bg-base p-5 shadow-neu sm:rounded-neu sm:p-6 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
        <div className="flex items-center justify-between">
          <h3 className="font-display font-bold text-lg">Help other citizens</h3>
          <button onClick={onClose} aria-label="Close" className="text-muted">
            <X className="h-5 w-5" />
          </button>
        </div>

        {done ? (
          <div className="text-center py-6 space-y-2">
            <p className="font-display font-semibold text-accent-secondary">Thank you!</p>
            <p className="text-sm text-muted">
              Your report is pending verification. Once confirmed by other citizens or an officer,
              it will help everyone.
            </p>
            <NeuButton variant="primary" onClick={onClose} className="mt-2">
              Done
            </NeuButton>
          </div>
        ) : (
          <>
            <p className="text-sm text-muted">
              Did you come across anything not on the list? (an extra document, fee, step, or
              office detail)
            </p>
            <div className="flex gap-3 flex-wrap">
              <select
                value={type}
                onChange={(e) => setType(e.target.value)}
                className="rounded-2xl bg-base px-4 py-2.5 shadow-neu-inset text-foreground outline-none"
              >
                {TYPES.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.label}
                  </option>
                ))}
              </select>
              <select
                value={selDistrict}
                onChange={(e) => setSelDistrict(e.target.value)}
                className="rounded-2xl bg-base px-4 py-2.5 shadow-neu-inset text-foreground outline-none"
              >
                {DISTRICTS.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>
            <NeuInput
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Describe what you found…"
            />
            <NeuButton variant="primary" onClick={submit} className="w-full">
              Submit report
            </NeuButton>
          </>
        )}
      </div>
    </div>
  );
}
