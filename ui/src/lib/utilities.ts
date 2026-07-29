const BASE = import.meta.env.VITE_API_BASE ?? "/api";
import { keycloakAccessToken } from "./keycloak";

function headers(): HeadersInit {
  const uid = localStorage.getItem("purawasi_user_id");
  const token = keycloakAccessToken() ?? localStorage.getItem("purawasi_token");
  return {
    ...(uid ? { "X-User-Id": uid } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export interface Notification {
  id: string;
  title: string;
  body: string;
  read: boolean;
  created_at: number;
  meta?: {
    type?: string;
    reminder_id?: string;
    service?: string;
    district?: string;
    interest_id?: string;
  };
}

export async function getNotifications(): Promise<Notification[]> {
  const res = await fetch(`${BASE}/notifications`, { headers: headers() });
  if (!res.ok) return [];
  return res.json();
}

export async function markRead(id: string) {
  return fetch(`${BASE}/notifications/${id}/read`, { method: "POST", headers: headers() });
}

export function servicePackUrl(service: string, district?: string) {
  const q = district ? `?district=${encodeURIComponent(district)}` : "";
  return `${BASE}/servicepack/${service}.pdf${q}`;
}
