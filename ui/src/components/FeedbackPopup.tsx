import { useState } from "react";
import { Star, X } from "lucide-react";
import { cn } from "@/lib/cn";
import { submitFeedback } from "@/lib/analytics";
import { keycloakAccessToken } from "@/lib/keycloak";

export interface FeedbackRequest {
  reminder_id: string;
  service: string;
  district?: string;
  interest_id?: string;
}

export function FeedbackPopup({
  request,
  onClose,
  onDone,
}: {
  request: FeedbackRequest;
  onClose: () => void;
  onDone: () => void;
}) {
  const [rating, setRating] = useState(0);
  const [issueType, setIssueType] = useState("general");
  const [comment, setComment] = useState("");
  const [officer, setOfficer] = useState("");
  const [busy, setBusy] = useState(false);

  const svcLabel = request.service.replace(/_/g, " ");

  async function submit() {
    if (!rating) return;
    setBusy(true);
    try {
      await submitFeedback(request.service, rating, comment, {
        district: request.district,
        officer: officer || undefined,
        issue_type: issueType,
        interest_id: request.interest_id,
      });
      await fetch(`${import.meta.env.VITE_API_BASE ?? "/api"}/services/feedback-done`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-User-Id": localStorage.getItem("purawasi_user_id") ?? "",
          ...(keycloakAccessToken() ?? localStorage.getItem("purawasi_token")
            ? { Authorization: `Bearer ${keycloakAccessToken() ?? localStorage.getItem("purawasi_token")}` }
            : {}),
        },
        body: JSON.stringify({ reminder_id: request.reminder_id }),
      });
      onDone();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-0 sm:p-4">
      <div className="absolute inset-0 bg-black/40 backdrop-blur-sm" onClick={onClose} />
      <div
        role="dialog"
        aria-labelledby="feedback-title"
        className="relative w-full max-w-md rounded-t-3xl sm:rounded-neu bg-base p-5 sm:p-6 shadow-neu animate-fade-in-up max-h-[90dvh] overflow-y-auto"
      >
        <button
          onClick={onClose}
          className="absolute right-4 top-4 flex h-9 w-9 items-center justify-center rounded-2xl text-muted shadow-neu active:shadow-neu-inset-sm"
          aria-label="Close"
        >
          <X className="h-4 w-4" />
        </button>

        <div className="mb-1 h-1 w-10 rounded-full bg-muted/30 mx-auto sm:hidden" />

        <h2 id="feedback-title" className="font-display text-lg font-bold text-accent pr-8">
          How was your visit?
        </h2>
        <p className="mt-1 text-sm text-muted">
          You scheduled a follow-up for <strong className="text-foreground">{svcLabel}</strong>.
          Tell us about your experience at the government office.
        </p>

        <div className="mt-4 flex justify-center gap-1">
          {[1, 2, 3, 4, 5].map((n) => (
            <button
              key={n}
              type="button"
              onClick={() => setRating(n)}
              className={cn(
                "rounded-xl p-2 transition-all",
                rating >= n ? "text-accent-gold scale-110" : "text-muted",
              )}
              aria-label={`Rate ${n}`}
            >
              <Star className="h-7 w-7" fill={rating >= n ? "currentColor" : "none"} />
            </button>
          ))}
        </div>

        <select
          value={issueType}
          onChange={(e) => setIssueType(e.target.value)}
          className="mt-4 w-full rounded-xl bg-base px-3 py-2.5 text-sm shadow-neu-inset-sm outline-none"
        >
          <option value="general">General feedback</option>
          <option value="delay">Service was delayed</option>
          <option value="officer">Officer / staff issue</option>
          <option value="document">Missing document / requirement</option>
          <option value="fee">Fee / payment issue</option>
          <option value="positive">Smooth, positive experience</option>
        </select>

        {(issueType === "officer" || issueType === "delay") && (
          <input
            placeholder="Officer or office name (optional)"
            value={officer}
            onChange={(e) => setOfficer(e.target.value)}
            className="mt-2 w-full rounded-xl bg-base px-3 py-2.5 text-sm shadow-neu-inset-sm outline-none"
          />
        )}

        <textarea
          placeholder="What happened during your visit?"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          rows={3}
          className="mt-2 w-full resize-none rounded-xl bg-base px-3 py-2.5 text-sm shadow-neu-inset-sm outline-none"
        />

        <button
          type="button"
          onClick={submit}
          disabled={!rating || busy}
          className="mt-4 w-full rounded-2xl bg-accent py-3 text-sm font-bold text-white shadow-neu-sm disabled:opacity-40"
        >
          {busy ? "Sending…" : "Submit feedback"}
        </button>
      </div>
    </div>
  );
}
