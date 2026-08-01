/** Shared API client (mirrors ui/src/lib/api.ts) for the mobile app. */
import Constants from "expo-constants";

const API_BASE: string =
  (Constants.expoConfig?.extra as any)?.apiBase ?? "http://localhost:8000";

let userId: string | null = null;
let sessionId: string | null = null;
let accessToken: string | null = null;

export function setAuthenticatedSession(token: string, idToken?: string) {
  accessToken = token;
  // The API derives the authenticated subject from the verified token. Keep the
  // access token in memory and avoid decoding or persisting identity claims here.
  void idToken;
}

export function clearAuthenticatedSession() {
  accessToken = null;
  userId = null;
  sessionId = null;
}

function headers(): Record<string, string> {
  return {
    "Content-Type": "application/json",
    ...(userId ? { "X-User-Id": userId } : {}),
    ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : { "X-User-Role": "guest" }),
  };
}

export async function ensureGuest() {
  // A user_id alone no longer identifies anyone to the API — only the signed
  // token does — so bootstrap until we actually hold one.
  if (accessToken) return;
  const res = await fetch(`${API_BASE}/citizens/guest`, { method: "POST", headers: headers() });
  if (!res.ok) throw new Error(`Guest session failed (${res.status})`);
  const data = await res.json();
  userId = data.user_id;
  sessionId = data.session_id;
  if (data.token) accessToken = data.token;
}

export interface ChecklistItem {
  label: string;
  description?: string;
  required?: boolean;
}

export interface Checklist {
  service: string;
  title?: string;
  items: ChecklistItem[];
  [key: string]: unknown;
}

export interface ActionCenter {
  tasks: Array<Record<string, any>>;
  open_task_count: number;
  applications: Array<Record<string, any>>;
  pending_reminders: Array<Record<string, any>>;
  unread_notifications: Array<Record<string, any>>;
  next_actions: Array<Record<string, any>>;
}

async function jsonRequest<T>(path: string, init?: RequestInit): Promise<T> {
  await ensureGuest();
  const res = await fetch(`${API_BASE}${path}`, { ...init, headers: { ...headers(), ...init?.headers } });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(body || `Request failed (${res.status})`);
  }
  return res.json() as Promise<T>;
}

export function getChecklist(service: string, district?: string) {
  const query = district ? `?district=${encodeURIComponent(district)}` : "";
  return jsonRequest<Checklist>(`/services/${encodeURIComponent(service)}/checklist${query}`);
}

export function getActionCenter() {
  return jsonRequest<ActionCenter>("/me/action-center");
}

export function completeTask(taskId: string) {
  return jsonRequest<Record<string, any>>(`/me/tasks/${encodeURIComponent(taskId)}/complete`, { method: "POST" });
}

export interface ChatHandlers {
  onToken: (t: string) => void;
  onStage?: (stage: string, status: string) => void;
  onDone: () => void;
}

/**
 * Stream a chat turn. React Native's fetch lacks a streaming body reader on some
 * platforms, so we read the full SSE text and parse events (works on web + most
 * RN runtimes). For true token streaming use an EventSource polyfill.
 */
export async function sendChat(message: string, language: string, h: ChatHandlers) {
  await ensureGuest();
  const res = await fetch(`${API_BASE}/chat`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ message, user_id: userId, session_id: sessionId, language }),
  });
  if (!res.ok) throw new Error(`Chat request failed (${res.status})`);
  const text = await res.text();
  let doneFired = false;
  for (const block of text.split("\n\n")) {
    const line = block.split("\n").find((l) => l.startsWith("data:"));
    if (!line) continue;
    try {
      const d = JSON.parse(line.slice(5).trim());
      if (d.type === "meta") {
        sessionId = d.session_id ?? sessionId;
        userId = d.user_id ?? userId;
        // The API mints a guest token whenever it doesn't recognize the caller.
        if (d.token) accessToken = d.token;
      }
      if (d.type === "token") h.onToken(d.content);
      else if (d.type === "stage") h.onStage?.(d.stage, d.status);
      else if (d.type === "done") {
        doneFired = true;
        h.onDone();
      }
    } catch {
      /* ignore */
    }
  }
  if (!doneFired) h.onDone();
}
