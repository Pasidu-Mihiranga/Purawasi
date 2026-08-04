const BASE = import.meta.env.VITE_API_BASE ?? "/api";
import { keycloakAccessToken } from "./keycloak";

function headers(): HeadersInit {
  const uid = localStorage.getItem("purawasi_user_id");
  const token = keycloakAccessToken() ?? localStorage.getItem("purawasi_token");
  return {
    "Content-Type": "application/json",
    ...(uid ? { "X-User-Id": uid } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export type TaskKind = "service_track" | "document" | "step" | "custom";

export interface CitizenTask {
  id: string;
  title: string;
  description: string;
  service?: string;
  status: "open" | "completed";
  priority: "low" | "normal" | "high";
  due_at?: number | null;
  source?: string;
  created_at: number;
  completed_at?: number | null;
  parent_task_id?: string | null;
  kind?: TaskKind;
  checklist_item?: string | null;
  prerequisite_of?: string | null;
  target_date?: number | null;
  lead_time_days?: number | null;
  district?: string | null;
}

/** Completion rollup for one service track. */
export interface TrackProgress {
  total: number;
  done: number;
  open: number;
  required_total: number;
  required_remaining: number;
  percent: number;
  /** Nothing required is outstanding — prompt, do not auto-close. */
  ready_to_complete: boolean;
}

export interface ServiceTrack extends CitizenTask {
  children: CitizenTask[];
  progress: TrackProgress;
}

export interface TrackDetail extends ServiceTrack {
  documents: CitizenTask[];
  steps: CitizenTask[];
  next_action: CitizenTask | null;
}

export interface ActionCenterData {
  tasks: CitizenTask[];
  tracks: ServiceTrack[];
  standalone_tasks: CitizenTask[];
  open_task_count: number;
  applications: { id: string; service: string; status: string }[];
  pending_reminders: { id: string; service: string; remind_at: number }[];
  unread_notifications: { id: string; title: string; body: string }[];
  next_actions: CitizenTask[];
}

const EMPTY_ACTION_CENTER: ActionCenterData = {
  tasks: [], tracks: [], standalone_tasks: [], open_task_count: 0,
  applications: [], pending_reminders: [], unread_notifications: [],
  next_actions: [],
};

export async function getActionCenter(): Promise<ActionCenterData> {
  // Must never reject: callers use this to leave a loading state, so a network
  // failure would otherwise strand the panel on a spinner forever.
  try {
    const res = await fetch(`${BASE}/me/action-center`, { headers: headers() });
    if (!res.ok) return EMPTY_ACTION_CENTER;
    return await res.json();
  } catch {
    return EMPTY_ACTION_CENTER;
  }
}

export async function getTracks(): Promise<ServiceTrack[]> {
  try {
    const res = await fetch(`${BASE}/me/tracks`, { headers: headers() });
    if (!res.ok) return [];
    return await res.json();
  } catch {
    return [];
  }
}

export async function getTrack(id: string): Promise<TrackDetail | null> {
  try {
    const res = await fetch(`${BASE}/me/tracks/${id}`, { headers: headers() });
    if (!res.ok) return null;
    return await res.json();
  } catch {
    return null;
  }
}

/**
 * "I don't have this document." When the item is really a separate service
 * (a birth certificate is its own application), this spawns a nested track.
 */
export async function markMissing(
  taskId: string,
  district?: string,
): Promise<{ spawned: boolean; track: TrackDetail | null }> {
  const query = district ? `?district=${encodeURIComponent(district)}` : "";
  try {
    const res = await fetch(`${BASE}/me/tasks/${taskId}/mark-missing${query}`, {
      method: "POST", headers: headers(),
    });
    if (!res.ok) return { spawned: false, track: null };
    return await res.json();
  } catch {
    return { spawned: false, track: null };
  }
}

export async function completeTask(id: string) {
  const res = await fetch(`${BASE}/me/tasks/${id}/complete`, {
    method: "POST", headers: headers(),
  });
  if (!res.ok) throw new Error(`Task completion failed (${res.status})`);
  return res.json() as Promise<CitizenTask>;
}

export async function reopenTask(id: string) {
  const res = await fetch(`${BASE}/me/tasks/${id}/reopen`, {
    method: "POST", headers: headers(),
  });
  if (!res.ok) throw new Error(`Task reopen failed (${res.status})`);
  return res.json() as Promise<CitizenTask>;
}

export async function instantiateChecklist(service: string, district?: string) {
  const query = new URLSearchParams();
  if (district) query.set("district", district);
  const suffix = query.toString() ? `?${query}` : "";
  const res = await fetch(`${BASE}/me/checklists/${encodeURIComponent(service)}/instantiate${suffix}`, {
    method: "POST", headers: headers(),
  });
  if (!res.ok) throw new Error(`Could not save checklist (${res.status})`);
  return res.json() as Promise<CitizenTask[]>;
}
