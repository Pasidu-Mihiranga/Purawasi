import { useState } from "react";
import { ShieldCheck, X } from "lucide-react";
import { NeuButton, NeuInput } from "@/components/neu";
import { kycSignIn } from "@/lib/api";
import { DISTRICTS } from "@/lib/services";

/** KYC sign-in modal (functional demo — not a real digital-ID provider).
 * Upgrades the device user to a verified citizen, keeping the same id so all
 * prior chats and personalization carry over. */
export function KycModal({
  onClose,
  onSuccess,
  notice,
}: {
  onClose: () => void;
  onSuccess: (name: string) => void;
  /** Shown above the form when this modal opened as a fallback (e.g. Keycloak
   * sign-in was unreachable), so the citizen knows why they landed here. */
  notice?: string;
}) {
  const [name, setName] = useState("");
  const [nic, setNic] = useState("");
  const [district, setDistrict] = useState(localStorage.getItem("purawasi_district") ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function submit() {
    if (!name.trim()) {
      setError("Please enter your name.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const data = await kycSignIn(name.trim(), { nic: nic.trim() || undefined, district });
      if (district) localStorage.setItem("purawasi_district", district);
      onSuccess(data.display_name || name.trim());
    } catch {
      setError("Sign-in failed. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/30 backdrop-blur-sm p-0 sm:p-4"
      onClick={onClose}
    >
      <div
        className="relative w-full sm:max-w-sm rounded-t-3xl sm:rounded-neu bg-base p-6 shadow-neu pb-[max(1.5rem,env(safe-area-inset-bottom))] animate-fade-in-up"
        onClick={(e) => e.stopPropagation()}
        role="dialog"
        aria-labelledby="kyc-title"
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-4 top-4 flex h-9 w-9 items-center justify-center rounded-2xl text-muted shadow-neu active:shadow-neu-inset-sm"
        >
          <X className="h-4 w-4" />
        </button>
        <div className="mb-1 flex items-center gap-2">
          <ShieldCheck className="h-6 w-6 text-accent" />
          <h2 id="kyc-title" className="text-lg font-extrabold">KYC sign in</h2>
        </div>
        {notice && (
          <p
            role="status"
            className="mb-3 rounded-xl bg-base px-3 py-2 text-xs text-accent shadow-neu-inset-sm leading-relaxed"
          >
            {notice}
          </p>
        )}
        <p className="mb-4 text-xs text-muted leading-relaxed">
          Sign in to personalize your guidance and keep your history. Demo only — not
          connected to a real digital-ID provider; your NIC is masked and never shared.
        </p>
        <div className="space-y-3">
          <NeuInput value={name} onChange={(e) => setName(e.target.value)}
                    placeholder="Full name" aria-label="Full name" />
          <NeuInput value={nic} onChange={(e) => setNic(e.target.value)}
                    placeholder="NIC (optional)" aria-label="NIC (optional)" />
          <select
            value={district}
            onChange={(e) => setDistrict(e.target.value)}
            aria-label="District"
            className="w-full rounded-xl bg-base px-3 py-2.5 text-sm text-foreground shadow-neu-inset-sm outline-none"
          >
            <option value="">Select your district (optional)</option>
            {DISTRICTS.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
          {error && <p className="text-sm text-rose-500">{error}</p>}
          <NeuButton variant="primary" className="w-full" onClick={submit} disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </NeuButton>
        </div>
      </div>
    </div>
  );
}
