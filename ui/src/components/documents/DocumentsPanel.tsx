import { useState } from "react";
import { SERVICES } from "@/lib/services";
import { DocumentUploader } from "./DocumentUploader";
import { FormGuidance } from "./FormGuidance";

export function DocumentsPanel() {
  const [service, setService] = useState("passport");
  return (
    <div className="space-y-6">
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

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-3">
          <h3 className="font-display font-bold text-lg">Check a document</h3>
          <DocumentUploader service={service} />
        </section>
        <section className="space-y-3">
          <h3 className="font-display font-bold text-lg">Form field help</h3>
          <FormGuidance service={service} />
        </section>
      </div>
    </div>
  );
}
