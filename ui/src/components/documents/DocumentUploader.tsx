import { useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, ShieldAlert, Upload } from "lucide-react";
import { UploadResult, uploadDocument } from "@/lib/documents";

/** Deep-inset drop-well + OCR/validation feedback (plan §10). */
export function DocumentUploader({ service }: { service?: string }) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<UploadResult | null>(null);

  async function handleFile(file: File) {
    setBusy(true);
    setResult(null);
    try {
      setResult(await uploadDocument(file, service));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <button
        onClick={() => inputRef.current?.click()}
        className="w-full rounded-neu bg-base p-10 shadow-neu-inset-deep grid place-items-center text-center transition-all duration-300 hover:shadow-neu-inset"
        aria-label="Upload a document"
      >
        <div className="grid place-items-center rounded-full bg-base shadow-neu h-16 w-16 mb-3">
          <Upload className="h-7 w-7 text-accent" />
        </div>
        <p className="font-display font-semibold">
          {busy ? "Reading document…" : "Upload a document to check"}
        </p>
        <p className="text-sm text-muted">Photo or PDF of NIC, birth certificate, form, etc.</p>
      </button>
      <input
        ref={inputRef}
        type="file"
        accept="image/*,application/pdf"
        className="hidden"
        onChange={(e) => e.target.files?.[0] && handleFile(e.target.files[0])}
      />

      {result && (
        <div className="space-y-3">
          {result.warnings.length === 0 ? (
            <div className="flex items-center gap-2 rounded-2xl bg-base p-3 shadow-neu-inset-sm text-accent-secondary">
              <CheckCircle2 className="h-5 w-5" />
              <span className="text-sm">Looks good — quality checks passed.</span>
            </div>
          ) : (
            result.warnings.map((w, i) => (
              <div
                key={i}
                className="flex items-start gap-2 rounded-2xl bg-base p-3 shadow-neu-inset-sm text-foreground"
              >
                <AlertTriangle className="h-5 w-5 text-accent shrink-0" />
                <span className="text-sm">{w}</span>
              </div>
            ))
          )}

          {result.detected_pii.length > 0 && (
            <div className="flex items-start gap-2 rounded-2xl bg-base p-3 shadow-neu-inset-sm">
              <ShieldAlert className="h-5 w-5 text-accent shrink-0" />
              <span className="text-sm text-muted">
                Detected personal info ({result.detected_pii.join(", ")}). It is masked before
                storage and kept securely separate.
              </span>
            </div>
          )}

          {Object.keys(result.autofill).length > 0 && (
            <div className="rounded-2xl bg-base p-4 shadow-neu">
              <p className="font-display font-semibold mb-2">Suggested form values</p>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                {Object.entries(result.autofill).map(([k, v]) => (
                  <div key={k} className="rounded-xl bg-base px-3 py-2 shadow-neu-inset-sm">
                    <dt className="text-muted text-xs">{k.replace(/_/g, " ")}</dt>
                    <dd className="text-foreground">{String(v)}</dd>
                  </div>
                ))}
              </dl>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
