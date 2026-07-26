/** In-memory chat state so agent runs survive sidebar / session switches. */

import type { Message } from "@/components/chat/types";

export const DRAFT_SESSION = "__draft__";

export function sessionKey(id: string | null | undefined): string {
  return id ?? DRAFT_SESSION;
}

interface SessionCache {
  messages: Message[];
  loaded: boolean;
}

const cache = new Map<string, SessionCache>();
const running = new Set<string>();
const listeners = new Set<() => void>();

function notify() {
  listeners.forEach((fn) => fn());
}

export function subscribe(fn: () => void): () => void {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function getMessages(key: string): Message[] {
  return cache.get(key)?.messages ?? [];
}

export function setMessages(key: string, messages: Message[]) {
  const entry = cache.get(key) ?? { messages: [], loaded: false };
  entry.messages = messages;
  cache.set(key, entry);
  notify();
}

export function markLoaded(key: string) {
  const entry = cache.get(key) ?? { messages: [], loaded: false };
  entry.loaded = true;
  cache.set(key, entry);
}

export function isLoaded(key: string): boolean {
  return cache.get(key)?.loaded ?? false;
}

export function isRunning(key: string): boolean {
  return running.has(key);
}

export function runningSessionIds(): string[] {
  return [...running];
}

export function setRunning(key: string, on: boolean) {
  if (on) running.add(key);
  else running.delete(key);
  notify();
}

/** Move live state when the backend assigns a real session id mid-stream.
 *
 * The source (draft) entry is intentionally kept, not deleted: the component is
 * still keyed on the draft id until the parent re-renders with the new session
 * id, and deleting here produced a one-frame empty render (the chat appeared to
 * vanish, then everything popped back). `resetDraft` clears it when the user
 * actually starts a new conversation. */
export function migrateSession(fromKey: string, toKey: string) {
  if (fromKey === toKey) return;
  const from = cache.get(fromKey);
  if (from) {
    cache.set(toKey, { messages: [...from.messages], loaded: true });
  }
  if (running.has(fromKey)) {
    running.delete(fromKey);
    running.add(toKey);
  }
  notify();
}

/** Clear the draft slot when starting a brand-new conversation. */
export function resetDraft() {
  cache.delete(DRAFT_SESSION);
  running.delete(DRAFT_SESSION);
  notify();
}

export function patchLastAssistant(key: string, patch: Partial<Message>) {
  const msgs = getMessages(key);
  if (!msgs.length) return;
  const copy = [...msgs];
  copy[copy.length - 1] = { ...copy[copy.length - 1], ...patch };
  setMessages(key, copy);
}

export function appendMessages(key: string, ...rows: Message[]) {
  setMessages(key, [...getMessages(key), ...rows]);
}
