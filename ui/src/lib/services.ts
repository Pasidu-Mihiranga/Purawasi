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

// Admin-only enrichment review is gated by the admin token (not a header role).
function adminHeaders(): HeadersInit {
  const token = localStorage.getItem("purawasi_admin_token");
  return {
    "Content-Type": "application/json",
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export interface ChecklistItem {
  label: string;
  description?: string;
  source: "official" | "community";
  required?: boolean;
}
export interface Checklist {
  service: string;
  district?: string | null;
  eligibility: string[];
  items: ChecklistItem[];
  journey: string[];
}
export interface Office {
  name: string;
  district?: string;
  address?: string;
  local?: boolean;
}

/** Drop duplicate office rows (same name + address) from API/seed glitches. */
export function dedupeOffices(offices: Office[]): Office[] {
  const seen = new Set<string>();
  return offices.filter((o) => {
    const key = `${(o.name ?? "").trim().toLowerCase()}|${(o.address ?? "").trim().toLowerCase()}`;
    if (!key.replace("|", "") || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export const SERVICES = [
  { id: "passport", label: "Passport" },
  { id: "nic", label: "NIC" },
  { id: "birth_certificate", label: "Birth Certificate" },
  { id: "marriage_certificate", label: "Marriage Certificate" },
  { id: "vehicle_registration", label: "Vehicle Registration" },
  { id: "business_registration", label: "Business Registration" },
  { id: "land_deed", label: "Land Deed" },
  { id: "welfare", label: "Welfare" },
];

// All 25 administrative districts of Sri Lanka (matches config/districts.yaml).
export const DISTRICTS = [
  "Colombo", "Gampaha", "Kalutara", "Kandy", "Matale", "Nuwara Eliya", "Galle", "Matara",
  "Hambantota", "Jaffna", "Kilinochchi", "Mannar", "Vavuniya", "Mullaitivu", "Batticaloa",
  "Ampara", "Trincomalee", "Kurunegala", "Puttalam", "Anuradhapura", "Polonnaruwa",
  "Badulla", "Monaragala", "Ratnapura", "Kegalle",
];

export async function getChecklist(service: string, district?: string): Promise<Checklist> {
  const q = district ? `?district=${encodeURIComponent(district)}` : "";
  const res = await fetch(`${BASE}/services/${service}/checklist${q}`, { headers: headers() });
  return res.json();
}

export async function getOffices(service: string, district?: string): Promise<Office[]> {
  const q = district ? `?district=${encodeURIComponent(district)}` : "";
  const res = await fetch(`${BASE}/services/${service}/offices${q}`, { headers: headers() });
  return res.json();
}

export async function submitEnrichment(body: {
  service: string;
  district: string;
  office?: string;
  type: string;
  description: string;
}) {
  const res = await fetch(`${BASE}/enrichment`, {
    method: "POST",
    headers: headers(),
    body: JSON.stringify({ ...body, reporter_user_id: localStorage.getItem("purawasi_user_id") }),
  });
  return res.json();
}

export interface EnrichmentItem {
  id: string;
  service: string;
  district: string;
  type: string;
  description: string;
  confirm_count: number;
  status: string;
}

export async function getEnrichmentQueue(): Promise<EnrichmentItem[]> {
  const res = await fetch(`${BASE}/admin/enrichment`, { headers: adminHeaders() });
  if (!res.ok) return [];
  return res.json();
}

export async function promoteEnrichment(id: string) {
  return fetch(`${BASE}/admin/enrichment/${id}/promote`, { method: "POST", headers: adminHeaders() });
}

export async function rejectEnrichment(id: string) {
  return fetch(`${BASE}/admin/enrichment/${id}/reject`, { method: "POST", headers: adminHeaders() });
}
