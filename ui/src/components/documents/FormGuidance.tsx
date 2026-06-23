import { useEffect, useState } from "react";
import { HelpCircle } from "lucide-react";
import { getFormGuidance } from "@/lib/documents";

/** Per-field help in inset fields (plan §10). */
export function FormGuidance({ service }: { service: string }) {
  const [fields, setFields] = useState<Record<string, string>>({});

  useEffect(() => {
    getFormGuidance(service).then((r) => setFields(r.fields || {}));
  }, [service]);

  if (!Object.keys(fields).length) {
    return <p className="text-muted text-sm">No form guidance for this service yet.</p>;
  }

  return (
    <div className="space-y-3">
      {Object.entries(fields).map(([field, help]) => (
        <label key={field} className="block">
          <span className="flex items-center gap-1.5 text-sm font-display font-semibold mb-1">
            <HelpCircle className="h-3.5 w-3.5 text-accent" />
            {field.replace(/_/g, " ")}
          </span>
          <div className="rounded-2xl bg-base px-4 py-3 shadow-neu-inset text-sm text-muted">
            {help}
          </div>
        </label>
      ))}
    </div>
  );
}
