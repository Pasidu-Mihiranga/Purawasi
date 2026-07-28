const BASE = import.meta.env.VITE_API_BASE ?? "/api";
import { keycloakAccessToken } from "./keycloak";

function authHeaders(): Record<string, string> {
  const uid = localStorage.getItem("purawasi_user_id");
  const token = keycloakAccessToken() ?? localStorage.getItem("purawasi_token");
  return {
    ...(uid ? { "X-User-Id": uid } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

export interface UploadResult {
  document_id: string;
  extracted_fields: Record<string, unknown>;
  autofill: Record<string, string>;
  quality: Record<string, number>;
  pages: number;
  detected_pii: string[];
  warnings: string[];
}

export async function uploadDocument(file: File, service?: string): Promise<UploadResult> {
  const form = new FormData();
  form.append("file", file);
  if (service) form.append("service", service);
  const res = await fetch(`${BASE}/documents/upload`, {
    method: "POST",
    headers: authHeaders(),
    body: form,
  });
  return res.json();
}

export async function getFormGuidance(service: string): Promise<{ fields: Record<string, string> }> {
  const res = await fetch(`${BASE}/documents/form-guidance/${service}`, { headers: authHeaders() });
  return res.json();
}
