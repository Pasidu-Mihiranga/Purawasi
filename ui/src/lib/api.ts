/** Thin API client. Uses the Vite proxy (`/api` → backend) in dev. */

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

function accessToken(): string | null {
  return sessionStorage.getItem("purawasi_oidc_access_token")
    ?? localStorage.getItem("purawasi_token");
}

export interface Identity {
  user_id: string;
  session_id: string;
  role: string;
  token?: string;
}

function headers(extra?: Record<string, string>): HeadersInit {
  const uid = localStorage.getItem("purawasi_user_id");
  const token = accessToken();
  // Identity/role come from the signed session token (Bearer). X-User-Id is sent
  // only as an unauthenticated continuity hint; the server never derives a role
  // from a header.
  return {
    "Content-Type": "application/json",
    ...(uid ? { "X-User-Id": uid } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...extra,
  };
}

export async function createGuest(): Promise<Identity> {
  const res = await fetch(`${BASE}/citizens/guest`, { method: "POST", headers: headers() });
  const data = await res.json();
  localStorage.setItem("purawasi_user_id", data.user_id);
  if (data.token) localStorage.setItem("purawasi_token", data.token);
  if (data.session_id) localStorage.setItem("purawasi_session_id", data.session_id);
  else localStorage.removeItem("purawasi_session_id");
  localStorage.setItem("purawasi_role", data.role);
  return data;
}

/** Make sure this browser holds a token the server will accept.
 *
 * A bare `purawasi_user_id` no longer identifies anyone — the server only trusts
 * a signed token — so a device left holding an id without a token would see an
 * empty, 401-ing app. Bootstrapping a fresh guest is the right recovery: the old
 * id was never provably this visitor's anyway. */
export async function ensureGuestIdentity(): Promise<void> {
  if (accessToken()) return;
  await createGuest();
}

// ── Personalization (KYC sign-in, profile, suggestions, news feed) ──

export interface UserProfile {
  user_id: string;
  display_name: string;
  verified: boolean;
  district: string;
  top_services: { slug: string; label: string }[];
  interests: number;
}
export interface Suggestion {
  slug: string;
  label: string;
  reason: string;
  prompt: string;
}
export interface FeedItem {
  title: string;
  url: string;
  summary: string;
}

/** KYC sign-in (demo): upgrades the device user to a verified citizen, retaining
 * the same user_id (and all prior chats). Persists the new citizen token. */
export async function kycSignIn(
  displayName: string,
  opts?: { nic?: string; district?: string },
): Promise<{ display_name: string; verified: boolean }> {
  const res = await fetch(`${BASE}/citizens/kyc/signin`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ display_name: displayName, nic: opts?.nic, district: opts?.district }),
  });
  if (!res.ok) throw new Error("Sign-in failed");
  const data = await res.json();
  if (data.token) localStorage.setItem("purawasi_token", data.token);
  if (data.user_id) localStorage.setItem("purawasi_user_id", data.user_id);
  if (data.role) localStorage.setItem("purawasi_role", data.role);
  if (data.display_name) localStorage.setItem("purawasi_name", data.display_name);
  return data;
}

/** Sign out and leave the browser with no way back into the previous account's
 * history — the next visitor on this device starts as a brand-new anonymous
 * user, so the signed-in person's conversations are not left on screen. */
export function signOutCitizen() {
  ["purawasi_name", "purawasi_token", "purawasi_user_id", "purawasi_session_id"].forEach(
    (key) => localStorage.removeItem(key),
  );
  localStorage.setItem("purawasi_role", "guest");
  ["purawasi_oidc_access_token", "purawasi_oidc_refresh_token", "purawasi_oidc_id_token"].forEach(
    (key) => sessionStorage.removeItem(key),
  );
}

export async function getMyProfile(): Promise<UserProfile | null> {
  const res = await fetch(`${BASE}/me/profile`, { headers: headers() });
  return res.ok ? res.json() : null;
}

export async function getSuggestions(): Promise<Suggestion[]> {
  const res = await fetch(`${BASE}/me/suggestions`, { headers: headers() });
  if (!res.ok) return [];
  return (await res.json()).suggestions ?? [];
}

export async function getFeed(): Promise<FeedItem[]> {
  const res = await fetch(`${BASE}/me/feed`, { headers: headers() });
  if (!res.ok) return [];
  return (await res.json()).items ?? [];
}

// On-demand translation for the whole-page translate toggle (cached per text+lang).
const _translateCache = new Map<string, string>();
export async function translateText(text: string, target: string): Promise<string> {
  const key = `${target}|${text}`;
  const hit = _translateCache.get(key);
  if (hit !== undefined) return hit;
  try {
    const res = await fetch(`${BASE}/translate`, {
      method: "POST",
      headers: headers(),
      body: JSON.stringify({ text, target }),
    });
    if (!res.ok) return text;
    const data = await res.json();
    const out = (data.text as string) || text;
    _translateCache.set(key, out);
    return out;
  } catch {
    return text;
  }
}

/**
 * Answer a follow-up question, or decline it by passing `null`.
 * Declining is recorded so the citizen is never asked the same thing twice.
 */
export async function answerFollowUp(
  sessionId: string,
  followUpId: string,
  value: string | null,
): Promise<boolean> {
  const res = await fetch(`${BASE}/chat/followup`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ session_id: sessionId, follow_up_id: followUpId, value }),
  });
  return res.ok;
}

export async function getHealth() {
  const res = await fetch(`${BASE}/health`, { headers: headers() });
  return res.json();
}

// ---- Admin (JWT) ----
function adminHeaders(): HeadersInit {
  // Do not reuse the citizen guest token here. A browser can hold both a guest
  // continuity token and an admin token; the former must never shadow the latter.
  // A verified Keycloak staff token is preferred, otherwise use the admin-login
  // token issued by /admin/login.
  const token = sessionStorage.getItem("purawasi_oidc_access_token")
    ?? localStorage.getItem("purawasi_admin_token");
  return {
    "Content-Type": "application/json",
    "X-User-Role": "admin",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export async function adminLogin(username: string, password: string): Promise<boolean> {
  const res = await fetch(`${BASE}/admin/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) return false;
  const data = await res.json();
  localStorage.setItem("purawasi_admin_token", data.token);
  return true;
}

export function adminLogout() {
  localStorage.removeItem("purawasi_admin_token");
}

export function hasAdminToken(): boolean {
  return !!localStorage.getItem("purawasi_admin_token");
}

export async function adminOverview() {
  const res = await fetch(`${BASE}/admin/observability/overview`, { headers: adminHeaders() });
  if (res.status === 401) {
    adminLogout();
    throw new Error("unauthorized");
  }
  if (!res.ok) throw new Error(`Failed (${res.status})`);
  return res.json();
}

export interface Forecast {
  history: { labels: string[]; volume: number[]; cost: number[]; grounded_rate: (number | null)[] };
  forecast: { labels: string[]; volume: number[]; cost: number[] };
  predicted_volume_next: number;
  predicted_cost_next_usd: number;
  horizon_days: number;
}

/** One row of the timing board. `source` decides how it may be described. */
export interface TimingRow {
  service: string;
  district?: string | null;
  prior_minutes?: number | null;
  current_estimate_minutes?: number | null;
  gap_ratio?: number | null;
  sample_size: number;
  source: "synthetic_prior" | "community_observed" | "official";
  confidence: string;
}

export interface TimingIntelligence {
  services: TimingRow[];
  biggest_gaps: TimingRow[];
  observed_weekday_minutes: Record<string, number>;
  turned_away: [string, number][];
  total_observations: number;
  services_with_observed_data: number;
  services_still_on_prior: number;
  promote_after_observations: number;
  disclaimer: string;
}

export async function adminTiming(): Promise<TimingIntelligence> {
  const res = await fetch(`${BASE}/admin/analytics/timing`, { headers: adminHeaders() });
  if (res.status === 401) {
    adminLogout();
    throw new Error("unauthorized");
  }
  if (!res.ok) throw new Error(`Failed (${res.status})`);
  return res.json();
}

export async function adminForecast(days = 14, horizon = 7): Promise<Forecast> {
  const res = await fetch(
    `${BASE}/admin/observability/forecast?days=${days}&horizon=${horizon}`,
    { headers: adminHeaders() },
  );
  if (res.status === 401) {
    adminLogout();
    throw new Error("unauthorized");
  }
  if (!res.ok) throw new Error(`Failed (${res.status})`);
  return res.json();
}

export async function adminSeedDemo() {
  const res = await fetch(`${BASE}/admin/seed-demo`, {
    method: "POST",
    headers: adminHeaders(),
  });
  if (!res.ok) throw new Error(`Failed (${res.status})`);
  return res.json();
}

export interface SessionInfo {
  session_id: string;
  user_id: string;
  title: string;
  kind: string;
  created_at: number;
}

export async function listSessions(): Promise<SessionInfo[]> {
  const res = await fetch(`${BASE}/citizens/sessions`, { headers: headers() });
  if (!res.ok) return [];
  return res.json();
}

export interface Turn {
  role: "user" | "assistant";
  content: string;
  language?: string;
  timings?: Record<string, number>;
  route?: { kind: string; label: string };
  blocks?: { kind: string; data: unknown }[];
}

export async function getTurns(sessionId: string): Promise<Turn[]> {
  const res = await fetch(`${BASE}/sessions/${sessionId}/turns`, { headers: headers() });
  if (!res.ok) return [];
  const data = await res.json();
  return (data.turns ?? data) as Turn[];
}

export interface FeedbackDue {
  id: string;
  service: string;
  district?: string;
  interest_id?: string;
}

export async function getFeedbackDue(): Promise<FeedbackDue[]> {
  const res = await fetch(`${BASE}/services/feedback-due`, { headers: headers() });
  if (!res.ok) return [];
  return res.json();
}

export async function mirofishStatus(): Promise<boolean> {
  try {
    const res = await fetch(`${BASE}/agents/mirofish/status`, { headers: headers() });
    return res.ok ? (await res.json()).available : false;
  } catch {
    return false;
  }
}

export async function runMirofish(message: string): Promise<{ response?: string; error?: string }> {
  const res = await fetch(`${BASE}/agents/mirofish`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ message }),
  });
  if (!res.ok) return { error: `MiroFish failed (${res.status})` };
  return res.json();
}

/** Upload a document for OCR + validation; returns extracted fields + quality report. */
export async function uploadDocument(file: File, service?: string) {
  const fd = new FormData();
  fd.append("file", file);
  if (service) fd.append("service", service);
  const uid = localStorage.getItem("purawasi_user_id");
  const token = accessToken();
  const res = await fetch(`${BASE}/documents/upload`, {
    method: "POST",
    headers: {
      ...(uid ? { "X-User-Id": uid } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: fd,
  });
  if (!res.ok) throw new Error(`Upload failed (${res.status})`);
  return res.json();
}

export interface ChatStage {
  stage: string;
  status: string;
  detail?: string;
}

export interface StreamCallbacks {
  onStage?: (s: ChatStage) => void;
  onMeta?: (m: { session_id?: string; user_id?: string }) => void;
  onToken?: (t: string) => void;
  onSources?: (s: unknown[]) => void;
  onRoute?: (r: { kind: string; label: string }) => void;
  onBlock?: (b: { kind: string; data: unknown }) => void;
  onDone?: (full: string, meta?: { timings?: Record<string, number>; route?: string }) => void;
  onError?: (e: string) => void;
}

/** Stream a chat turn over SSE. */
export async function streamChat(
  message: string,
  opts: { language?: string; lowBandwidth?: boolean; district?: string } = {},
  cb: StreamCallbacks = {},
) {
  const res = await fetch(`${BASE}/chat`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({
      message,
      user_id: localStorage.getItem("purawasi_user_id"),
      session_id: localStorage.getItem("purawasi_session_id"),
      language: opts.language ?? "auto",
      low_bandwidth: opts.lowBandwidth ?? false,
      district: opts.district || undefined,
    }),
  });

  if (!res.ok || !res.body) {
    cb.onError?.(`Request failed (${res.status})`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let full = "";
  let doneFired = false;

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";
    for (const evt of events) {
      const line = evt.split("\n").find((l) => l.startsWith("data:"));
      if (!line) continue;
      const payload = line.slice(5).trim();
      if (!payload) continue;
      try {
        const data = JSON.parse(payload);
        if (data.type === "stage") cb.onStage?.(data);
        else if (data.type === "meta") {
          if (data.session_id) localStorage.setItem("purawasi_session_id", data.session_id);
          if (data.user_id) localStorage.setItem("purawasi_user_id", data.user_id);
          // The server mints a guest token when it doesn't recognize the caller.
          // Storing it is what makes this browser — and only this browser — able
          // to reopen the conversation it just started.
          if (data.token) localStorage.setItem("purawasi_token", data.token);
          cb.onMeta?.({ session_id: data.session_id, user_id: data.user_id });
        }
        else if (data.type === "token") {
          full += data.content;
          cb.onToken?.(data.content);
        } else if (data.type === "sources") cb.onSources?.(data.sources);
        else if (data.type === "route") cb.onRoute?.({ kind: data.kind, label: data.label });
        else if (data.type === "block") cb.onBlock?.({ kind: data.kind, data: data.data });
        else if (data.type === "done") {
          doneFired = true;
          cb.onDone?.(full || data.answer, { timings: data.timings, route: data.route });
        }
        else if (data.type === "error") cb.onError?.(data.message);
      } catch {
        /* ignore keep-alive lines */
      }
    }
  }
  // Only fire onDone here if the stream ended without a 'done' event (e.g. the
  // connection dropped) — otherwise it would fire twice and drop route/timings.
  if (!doneFired && full) cb.onDone?.(full);
}
