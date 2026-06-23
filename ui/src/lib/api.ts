/** Thin API client. Uses the Vite proxy (`/api` → backend) in dev. */

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

export interface Identity {
  user_id: string;
  session_id: string;
  role: string;
  token?: string;
}

function headers(extra?: Record<string, string>): HeadersInit {
  const uid = localStorage.getItem("purawasi_user_id");
  const token = localStorage.getItem("purawasi_token");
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

export async function getHealth() {
  const res = await fetch(`${BASE}/health`, { headers: headers() });
  return res.json();
}

// ---- Admin (JWT) ----
function adminHeaders(): HeadersInit {
  const token = localStorage.getItem("purawasi_admin_token");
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
  const token = localStorage.getItem("purawasi_token");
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
