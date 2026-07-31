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

// Admin-only analytics reads are gated by the admin token (not a header role).
function adminHeaders(): HeadersInit {
  const token = localStorage.getItem("purawasi_admin_token");
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export interface AnalyticsFilters {
  start?: number;
  end?: number;
  service?: string;
  district?: string;
  source?: string;
}

function query(filters: AnalyticsFilters = {}): string {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== "") params.set(key, String(value));
  });
  const encoded = params.toString();
  return encoded ? `?${encoded}` : "";
}

export interface Bottlenecks {
  top_services: [string, number][];
  top_districts: [string, number][];
  stuck_steps: [string, number][];
  reported_friction: [string, number][];
  total_events: number;
}

export interface FeedbackInsights {
  count: number;
  avg_rating: number | null;
  by_service: Record<string, number>;
  by_issue_type?: Record<string, number>;
  recent_comments: string[];
  delay_reports?: { service?: string; district?: string; comment?: string; rating?: number }[];
  officer_reports?: { service?: string; officer?: string; comment?: string }[];
}

export async function getBottlenecks(filters: AnalyticsFilters = {}): Promise<Bottlenecks | null> {
  const res = await fetch(`${BASE}/admin/analytics/bottlenecks${query(filters)}`, { headers: adminHeaders() });
  if (!res.ok) return null;
  return res.json();
}

export async function getFeedbackInsights(filters: AnalyticsFilters = {}): Promise<FeedbackInsights | null> {
  const res = await fetch(`${BASE}/admin/analytics/feedback${query(filters)}`, { headers: adminHeaders() });
  if (!res.ok) return null;
  return res.json();
}

export async function submitFeedback(
  service: string | null,
  rating: number,
  comment = "",
  extra: {
    district?: string;
    office?: string;
    officer?: string;
    issue_type?: string;
    session_id?: string;
    interest_id?: string;
  } = {},
) {
  return fetch(`${BASE}/feedback`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({
      service,
      rating,
      comment,
      district: extra.district,
      office: extra.office,
      officer: extra.officer,
      issue_type: extra.issue_type ?? "general",
      session_id: extra.session_id ?? localStorage.getItem("purawasi_session_id"),
      interest_id: extra.interest_id,
    }),
  });
}

export interface ServiceQuality {
  demand_by_service: [string, number][];
  demand_by_district: [string, number][];
  delay_by_service: [string, number][];
  delay_by_office: [string, number][];
  officer_mentions: [string, number][];
  active_interests: number;
  pending_reminders: number;
  community_delay_reports: {
    service?: string;
    district?: string;
    office?: string;
    description?: string;
    confirm_count?: number;
    type?: string;
  }[];
  positive_feedback_count: number;
}

export async function getServiceQuality(filters: AnalyticsFilters = {}): Promise<ServiceQuality | null> {
  const res = await fetch(`${BASE}/admin/analytics/service-quality${query(filters)}`, { headers: adminHeaders() });
  if (!res.ok) return null;
  return res.json();
}

export async function downloadAnalyticsCsv(filters: AnalyticsFilters = {}): Promise<Blob> {
  const res = await fetch(`${BASE}/admin/analytics/export${query(filters)}`, { headers: adminHeaders() });
  if (!res.ok) throw new Error(`Export failed (${res.status})`);
  return res.blob();
}

export async function scheduleReminder(
  service: string,
  remindAt: number,
  opts: { title?: string; interest_id?: string; district?: string } = {},
) {
  const res = await fetch(`${BASE}/services/reminders`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({
      service,
      remind_at: remindAt,
      title: opts.title,
      interest_id: opts.interest_id,
      district: opts.district,
    }),
  });
  if (!res.ok) throw new Error(`Reminder failed (${res.status})`);
  return res.json();
}

export interface FeedbackDue {
  id: string;
  service: string;
  district?: string;
  interest_id?: string;
}
