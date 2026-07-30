import { useEffect, useState } from "react";
import { Activity, AlertTriangle, DollarSign, GitBranch, LogOut, ShieldCheck, Timer } from "lucide-react";
import { NeuButton, NeuCard, NeuInput } from "@/components/neu";
import { adminLogin, adminLogout, adminOverview, hasAdminToken } from "@/lib/api";
import {
  beginKeycloakLogin,
  clearKeycloakSession,
  completeKeycloakLogin,
  isKeycloakSignedIn,
} from "@/lib/keycloak";
import { BottleneckBoard } from "./BottleneckBoard";
import { FeedbackInsights } from "./FeedbackInsights";
import { EnrichmentReview } from "./EnrichmentReview";
import { ServiceQualityBoard } from "./ServiceQualityBoard";
import { PredictionChart } from "./PredictionChart";
import { TimingBoard } from "./TimingBoard";
import { DISTRICTS, SERVICES } from "@/lib/services";
import { AnalyticsFilters, downloadAnalyticsCsv } from "@/lib/analytics";

function fmtMs(ms?: number) {
  if (ms == null) return "—";
  return ms >= 1000 ? `${(ms / 1000).toFixed(2)}s` : `${Math.round(ms)}ms`;
}

function Metric({ icon: Icon, label, value }: { icon: typeof Activity; label: string; value: string }) {
  return (
    <div className="min-w-0 rounded-2xl bg-base p-3 shadow-neu-inset-sm sm:p-4">
      <div className="flex min-w-0 items-center gap-2 text-xs text-muted">
        <Icon className="h-3.5 w-3.5 shrink-0" />
        <span className="truncate">{label}</span>
      </div>
      {/* Values like "1234ms / 5678ms" overflow a 2-column grid at 360px, so
          shrink the type and expose the full value via the title attribute. */}
      <div
        title={value}
        className="mt-1 truncate text-base font-extrabold tabular-nums text-foreground sm:text-xl"
      >
        {value}
      </div>
    </div>
  );
}

interface Overview {
  latency: { count: number; total: { p50: number; p95: number }; stages: Record<string, { p50: number; p95: number }> };
  cost: { total_cost_usd: number; by_model: Record<string, { calls: number; tokens: number; cost_usd: number }> };
  routes: Record<string, number>;
  drift: { recent_grounded_rate: number | null; baseline_grounded_rate: number | null; samples: number };
  errors: { where_at?: string; message: string; ts: number }[];
}

function Dashboard({ onLogout }: { onLogout: () => void }) {
  const [data, setData] = useState<Overview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [filters, setFilters] = useState<AnalyticsFilters>({});

  function dateValue(value?: number) {
    return value ? new Date(value * 1000).toISOString().slice(0, 10) : "";
  }

  function setDate(key: "start" | "end", value: string) {
    setFilters((current) => {
      const next = { ...current };
      if (!value) delete next[key];
      else {
        const dayStart = new Date(`${value}T00:00:00`).getTime() / 1000;
        // The API treats end as inclusive; include the complete selected day.
        next[key] = key === "end" ? dayStart + 86400 - 1 : dayStart;
      }
      return next;
    });
  }

  async function exportCsv() {
    try {
      const blob = await downloadAnalyticsCsv(filters);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "purawasi-analytics.csv";
      anchor.click();
      URL.revokeObjectURL(url);
    } catch {
      setErr("Analytics export is unavailable.");
    }
  }

  useEffect(() => {
    const load = () =>
      adminOverview()
        .then(setData)
        .catch((e) => {
          if (e.message === "unauthorized") onLogout();
          else setErr(String(e));
        });
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [onLogout]);

  return (
    <div className="mx-auto max-w-6xl space-y-4 px-3 py-4 sm:space-y-6 sm:px-4 sm:py-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-6 w-6 text-accent" />
          <h1 className="text-xl font-extrabold">Purawasi Admin</h1>
        </div>
        <button onClick={onLogout}
                className="flex items-center gap-2 rounded-2xl px-4 py-2 text-sm font-semibold text-muted shadow-neu active:shadow-neu-inset-sm">
          <LogOut className="h-4 w-4" /> Sign out
        </button>
      </div>

      {err && <p className="text-sm text-rose-500">{err}</p>}

      <NeuCard className="p-4">
        <div className="grid grid-cols-1 gap-3 sm:flex sm:flex-wrap sm:items-end">
          <label className="text-xs text-muted">
            From
            <input
              type="date"
              value={dateValue(filters.start)}
              onChange={(e) => setDate("start", e.target.value)}
              className="mt-1 block w-full min-h-[44px] rounded-xl bg-base px-3 py-2 text-foreground shadow-neu-inset-sm sm:w-auto"
            />
          </label>
          <label className="text-xs text-muted">
            To
            <input
              type="date"
              value={dateValue(filters.end)}
              onChange={(e) => setDate("end", e.target.value)}
              className="mt-1 block w-full min-h-[44px] rounded-xl bg-base px-3 py-2 text-foreground shadow-neu-inset-sm sm:w-auto"
            />
          </label>
          <label className="text-xs text-muted">
            Service
            <select
              value={filters.service ?? ""}
              onChange={(e) => setFilters((f) => ({ ...f, service: e.target.value || undefined }))}
              className="mt-1 block w-full min-h-[44px] rounded-xl bg-base px-3 py-2 text-foreground shadow-neu-inset-sm sm:w-auto"
            >
              <option value="">All services</option>
              {SERVICES.map((service) => <option key={service.id} value={service.id}>{service.label}</option>)}
            </select>
          </label>
          <label className="text-xs text-muted">
            District
            <select
              value={filters.district ?? ""}
              onChange={(e) => setFilters((f) => ({ ...f, district: e.target.value || undefined }))}
              className="mt-1 block w-full min-h-[44px] rounded-xl bg-base px-3 py-2 text-foreground shadow-neu-inset-sm sm:w-auto"
            >
              <option value="">All districts</option>
              {DISTRICTS.map((district) => <option key={district} value={district}>{district}</option>)}
            </select>
          </label>
          <button
            type="button"
            onClick={exportCsv}
            className="min-h-[44px] w-full rounded-xl bg-accent px-4 py-2 text-xs font-bold text-white shadow-neu sm:w-auto"
          >
            Export filtered CSV
          </button>
        </div>
        <p className="mt-2 text-[11px] text-muted">Filters apply to demand, feedback, service quality, and the export.</p>
      </NeuCard>

      {/* Live observability */}
      <NeuCard className="p-5">
        <h2 className="mb-4 font-display font-bold">Live observability</h2>
        <div className="grid grid-cols-1 gap-3 min-[380px]:grid-cols-2 md:grid-cols-4">
          <Metric icon={Activity} label="Turns" value={String(data?.latency.count ?? 0)} />
          <Metric icon={Timer} label="Latency p50 / p95"
                  value={`${fmtMs(data?.latency.total.p50)} / ${fmtMs(data?.latency.total.p95)}`} />
          <Metric icon={DollarSign} label="Total cost"
                  value={`$${(data?.cost.total_cost_usd ?? 0).toFixed(4)}`} />
          <Metric icon={GitBranch} label="Grounded rate"
                  value={data?.drift.recent_grounded_rate != null ? `${Math.round(data.drift.recent_grounded_rate * 100)}%` : "—"} />
        </div>

        <div className="mt-5 grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm">
            <h3 className="mb-2 text-sm font-bold">Per-stage latency (p95)</h3>
            <div className="space-y-1">
              {Object.entries(data?.latency.stages ?? {}).map(([s, v]) => (
                <div key={s} className="flex items-center justify-between text-xs">
                  <span className="text-muted">{s}</span>
                  <span className="tabular-nums text-foreground">{fmtMs(v.p95)}</span>
                </div>
              ))}
              {!data?.latency.stages || Object.keys(data.latency.stages).length === 0 ? (
                <p className="text-xs text-muted">No data yet.</p>
              ) : null}
            </div>
          </div>

          <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm">
            <h3 className="mb-2 text-sm font-bold">Route mix</h3>
            <div className="flex flex-wrap gap-2">
              {Object.entries(data?.routes ?? {}).map(([k, n]) => (
                <span key={k} className="rounded-lg bg-base px-2 py-1 text-xs shadow-neu-sm">
                  {k}: <span className="font-bold text-foreground">{n}</span>
                </span>
              ))}
              {Object.keys(data?.routes ?? {}).length === 0 && (
                <p className="text-xs text-muted">No data yet.</p>
              )}
            </div>
          </div>
        </div>

        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm">
            <h3 className="mb-2 text-sm font-bold">Cost by model</h3>
            {Object.entries(data?.cost.by_model ?? {}).map(([m, v]) => (
              <div key={m} className="flex items-center justify-between text-xs">
                <span className="truncate text-muted">{m}</span>
                <span className="tabular-nums text-foreground">
                  {v.calls} calls · ${v.cost_usd.toFixed(4)}
                </span>
              </div>
            ))}
            {Object.keys(data?.cost.by_model ?? {}).length === 0 && (
              <p className="text-xs text-muted">No data yet.</p>
            )}
          </div>
          <div className="rounded-2xl bg-base p-4 shadow-neu-inset-sm">
            <h3 className="mb-2 flex items-center gap-1 text-sm font-bold">
              <AlertTriangle className="h-3.5 w-3.5 text-amber-600" /> Recent errors
            </h3>
            <div className="space-y-1 max-h-40 overflow-y-auto">
              {(data?.errors ?? []).map((e, i) => (
                <p key={i} className="text-xs text-muted">
                  <span className="text-foreground">{e.where_at}</span> · {e.message}
                </p>
              ))}
              {(data?.errors ?? []).length === 0 && <p className="text-xs text-muted">None.</p>}
            </div>
          </div>
        </div>
      </NeuCard>

      <NeuCard className="p-5">
        <h2 className="mb-4 font-display font-bold">Prediction & capacity planning</h2>
        <PredictionChart />
      </NeuCard>
      <NeuCard className="p-3 sm:p-5">
        <TimingBoard />
      </NeuCard>
      <NeuCard className="p-5">
        <h2 className="mb-4 font-display font-bold">Service quality & citizen feedback</h2>
        <ServiceQualityBoard filters={filters} />
      </NeuCard>
      <NeuCard className="p-5">
        <h2 className="mb-4 font-display font-bold">Process analytics & bottlenecks</h2>
        <BottleneckBoard filters={filters} />
      </NeuCard>
      <NeuCard className="p-5">
        <h2 className="mb-4 font-display font-bold">Feedback intelligence</h2>
        <FeedbackInsights filters={filters} />
      </NeuCard>
      <NeuCard className="p-5">
        <h2 className="mb-4 font-display font-bold">Community reports to review</h2>
        <EnrichmentReview />
      </NeuCard>
    </div>
  );
}

function Login({ onSuccess }: { onSuccess: () => void }) {
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    setError("");
    const ok = await adminLogin(username, password);
    setBusy(false);
    if (ok) onSuccess();
    else setError("Invalid credentials.");
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-base px-4">
      <NeuCard className="w-full max-w-sm p-8">
        <div className="mb-6 flex items-center gap-2">
          <ShieldCheck className="h-6 w-6 text-accent" />
          <h1 className="text-lg font-extrabold">Admin sign in</h1>
        </div>
        <div className="space-y-3">
          <NeuInput value={username} onChange={(e) => setUsername(e.target.value)}
                    placeholder="Username" aria-label="Username" />
          <NeuInput type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && submit()}
                    placeholder="Password" aria-label="Password" />
          {error && <p className="text-sm text-rose-500">{error}</p>}
          <NeuButton variant="primary" className="w-full" onClick={submit} disabled={busy}>
            {busy ? "Signing in…" : "Sign in"}
          </NeuButton>
          <button
            type="button"
            className="w-full rounded-2xl px-4 py-2.5 text-sm font-semibold text-accent shadow-neu"
            onClick={() => beginKeycloakLogin("purawasi-admin-web").catch(() => setError("Keycloak is unavailable."))}
          >
            Sign in with Keycloak staff account
          </button>
          <p className="text-[11px] leading-4 text-muted">
            Use the local admin credentials for the pitch demo, or a Keycloak user with
            the officer/admin realm role.
          </p>
        </div>
      </NeuCard>
    </div>
  );
}

export function AdminApp() {
  const [authed, setAuthed] = useState(hasAdminToken() || isKeycloakSignedIn());

  useEffect(() => {
    completeKeycloakLogin()
      .then((profile) => {
        if (profile && isKeycloakSignedIn()) setAuthed(true);
      })
      .catch(() => undefined);
  }, []);

  // Reused analytics/enrichment components authorize via the role header; elevate
  // it while in the (token-gated) admin app, and reset on sign-out.
  useEffect(() => {
    if (authed) localStorage.setItem("purawasi_role", "admin");
  }, [authed]);

  if (!authed) return <Login onSuccess={() => setAuthed(true)} />;
  return (
    <Dashboard
      onLogout={() => {
        adminLogout();
        clearKeycloakSession();
        localStorage.setItem("purawasi_role", "guest");
        setAuthed(false);
      }}
    />
  );
}
