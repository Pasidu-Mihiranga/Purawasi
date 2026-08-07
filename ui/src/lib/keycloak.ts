/** Browser-only Authorization Code + PKCE client for the public Keycloak web client. */

const ACCESS_KEY = "purawasi_oidc_access_token";
const REFRESH_KEY = "purawasi_oidc_refresh_token";
const ID_KEY = "purawasi_oidc_id_token";
const CLIENT_KEY = "purawasi_oidc_client_id";
const VERIFIER_KEY = "purawasi_oidc_pkce_verifier";
const STATE_KEY = "purawasi_oidc_state";

export interface KeycloakUser {
  sub: string;
  name: string;
  preferred_username?: string;
}

/** Where Keycloak lives.
 *
 * `http://localhost:8081` is only a sensible guess while developing on this
 * machine. A deployed build that falls back to it would send every citizen to a
 * Keycloak on *their* laptop — so off localhost an unset VITE_KEYCLOAK_URL means
 * "no Keycloak configured", and `keycloakReachable()` reports it as unavailable
 * instead of stranding them on a dead page. */
function keycloakBase(): string {
  const configured = import.meta.env.VITE_KEYCLOAK_URL as string | undefined;
  if (configured) return configured.replace(/\/$/, "");
  const host = typeof window === "undefined" ? "" : window.location.hostname;
  return host === "localhost" || host === "127.0.0.1" ? "http://localhost:8081" : "";
}

function config(clientIdOverride?: string) {
  const base = keycloakBase();
  const realm = import.meta.env.VITE_KEYCLOAK_REALM ?? "purawasi";
  const clientId = clientIdOverride
    ?? sessionStorage.getItem(CLIENT_KEY)
    ?? import.meta.env.VITE_KEYCLOAK_CLIENT_ID
    ?? "purawasi-web";
  return { base, realm, clientId, issuer: `${base}/realms/${realm}` };
}

function base64Url(bytes: Uint8Array): string {
  let binary = "";
  bytes.forEach((byte) => { binary += String.fromCharCode(byte); });
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function randomUrlValue(size = 32): string {
  const bytes = new Uint8Array(size);
  crypto.getRandomValues(bytes);
  return base64Url(bytes);
}

function decodeJwt(token: string): Record<string, unknown> {
  const payload = token.split(".")[1];
  if (!payload) return {};
  const json = decodeURIComponent(
    atob(payload.replace(/-/g, "+").replace(/_/g, "/"))
      .split("")
      .map((char) => `%${(`00${char.charCodeAt(0).toString(16)}`).slice(-2)}`)
      .join(""),
  );
  return JSON.parse(json) as Record<string, unknown>;
}

function userFromToken(token: string | null): KeycloakUser | null {
  if (!token) return null;
  try {
    const claims = decodeJwt(token);
    const name = String(claims.name ?? claims.preferred_username ?? "Citizen");
    return {
      sub: String(claims.sub ?? ""),
      name,
      preferred_username: claims.preferred_username as string | undefined,
    };
  } catch {
    return null;
  }
}

export function keycloakAccessToken(): string | null {
  return sessionStorage.getItem(ACCESS_KEY);
}

export function keycloakUser(): KeycloakUser | null {
  return userFromToken(keycloakAccessToken());
}

export function isKeycloakSignedIn(): boolean {
  return !!keycloakAccessToken();
}

/** Is the configured Keycloak actually reachable and serving this realm?
 *
 * Worth one request before redirecting: `window.location.assign` leaves the app,
 * so a stopped or misconfigured Keycloak used to strand the citizen on the
 * browser's "This site can't be reached" page with no way back. */
export async function keycloakReachable(): Promise<boolean> {
  const { base, issuer } = config();
  if (!base) return false;
  try {
    const response = await fetch(`${issuer}/.well-known/openid-configuration`, {
      credentials: "omit",
      signal: AbortSignal.timeout(4000),
    });
    return response.ok;
  } catch {
    return false;
  }
}

export async function beginKeycloakLogin(clientIdOverride?: string): Promise<void> {
  const { issuer, clientId } = config(clientIdOverride);
  if (!(await keycloakReachable())) {
    throw new Error("Keycloak is unreachable");
  }
  sessionStorage.setItem(CLIENT_KEY, clientId);
  const verifier = randomUrlValue(48);
  const state = randomUrlValue(24);
  const challenge = base64Url(new Uint8Array(await crypto.subtle.digest(
    "SHA-256", new TextEncoder().encode(verifier),
  )));
  sessionStorage.setItem(VERIFIER_KEY, verifier);
  sessionStorage.setItem(STATE_KEY, state);
  const params = new URLSearchParams({
    client_id: clientId,
    response_type: "code",
    scope: "openid profile email",
    redirect_uri: window.location.origin + window.location.pathname,
    state,
    code_challenge: challenge,
    code_challenge_method: "S256",
  });
  window.location.assign(`${issuer}/protocol/openid-connect/auth?${params.toString()}`);
}

export async function completeKeycloakLogin(): Promise<KeycloakUser | null> {
  const params = new URLSearchParams(window.location.search);
  const code = params.get("code");
  if (!code) return keycloakUser();
  const expectedState = sessionStorage.getItem(STATE_KEY);
  if (!expectedState || expectedState !== params.get("state")) {
    throw new Error("Keycloak login state mismatch");
  }
  const { issuer, clientId } = config();
  const body = new URLSearchParams({
    grant_type: "authorization_code",
    client_id: clientId,
    code,
    redirect_uri: window.location.origin + window.location.pathname,
    code_verifier: sessionStorage.getItem(VERIFIER_KEY) ?? "",
  });
  const response = await fetch(`${issuer}/protocol/openid-connect/token`, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body,
  });
  if (!response.ok) throw new Error("Keycloak token exchange failed");
  const tokens = await response.json() as {
    access_token: string; refresh_token?: string; id_token?: string;
  };
  sessionStorage.setItem(ACCESS_KEY, tokens.access_token);
  if (tokens.refresh_token) sessionStorage.setItem(REFRESH_KEY, tokens.refresh_token);
  if (tokens.id_token) sessionStorage.setItem(ID_KEY, tokens.id_token);
  sessionStorage.removeItem(VERIFIER_KEY);
  sessionStorage.removeItem(STATE_KEY);
  window.history.replaceState({}, document.title, window.location.pathname);
  return userFromToken(tokens.access_token);
}

export function clearKeycloakSession(): void {
  [ACCESS_KEY, REFRESH_KEY, ID_KEY, VERIFIER_KEY, STATE_KEY, CLIENT_KEY].forEach((key) => {
    sessionStorage.removeItem(key);
  });
}
