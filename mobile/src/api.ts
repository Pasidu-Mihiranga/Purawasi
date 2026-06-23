/** Shared API client (mirrors ui/src/lib/api.ts) for the mobile app. */
import Constants from "expo-constants";

const API_BASE: string =
  (Constants.expoConfig?.extra as any)?.apiBase ?? "http://localhost:8000";

let userId: string | null = null;
let sessionId: string | null = null;

function headers(): Record<string, string> {
  return {
    "Content-Type": "application/json",
    ...(userId ? { "X-User-Id": userId } : {}),
    "X-User-Role": "guest",
  };
}

export async function ensureGuest() {
  if (userId) return;
  const res = await fetch(`${API_BASE}/citizens/guest`, { method: "POST", headers: headers() });
  const data = await res.json();
  userId = data.user_id;
  sessionId = data.session_id;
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
  const text = await res.text();
  for (const block of text.split("\n\n")) {
    const line = block.split("\n").find((l) => l.startsWith("data:"));
    if (!line) continue;
    try {
      const d = JSON.parse(line.slice(5).trim());
      if (d.type === "token") h.onToken(d.content);
      else if (d.type === "stage") h.onStage?.(d.stage, d.status);
      else if (d.type === "done") h.onDone();
    } catch {
      /* ignore */
    }
  }
  h.onDone();
}
