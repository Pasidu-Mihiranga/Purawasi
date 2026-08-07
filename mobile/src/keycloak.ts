import * as AuthSession from "expo-auth-session";
import * as WebBrowser from "expo-web-browser";
import Constants from "expo-constants";
import { useEffect } from "react";
import { setAuthenticatedSession } from "./api";

WebBrowser.maybeCompleteAuthSession();

const BASE = (Constants.expoConfig?.extra as { keycloakUrl?: string } | undefined)?.keycloakUrl
  ?? "http://localhost:8081";
const REALM = "purawasi";
const CLIENT_ID = "purawasi-mobile";
const discovery: AuthSession.DiscoveryDocument = {
  authorizationEndpoint: `${BASE}/realms/${REALM}/protocol/openid-connect/auth`,
  tokenEndpoint: `${BASE}/realms/${REALM}/protocol/openid-connect/token`,
  revocationEndpoint: `${BASE}/realms/${REALM}/protocol/openid-connect/logout`,
};

export function useKeycloakAuth() {
  const redirectUri = AuthSession.makeRedirectUri({ scheme: "purawasi", path: "oauth/callback" });
  const [request, response, promptAsync] = AuthSession.useAuthRequest(
    {
      clientId: CLIENT_ID,
      responseType: AuthSession.ResponseType.Code,
      scopes: ["openid", "profile", "email"],
      redirectUri,
      usePKCE: true,
    },
    discovery,
  );

  useEffect(() => {
    if (response?.type !== "success" || !request?.codeVerifier) return;
    AuthSession.exchangeCodeAsync(
      {
        clientId: CLIENT_ID,
        code: response.params.code,
        redirectUri,
        extraParams: { code_verifier: request.codeVerifier },
      },
      discovery,
    ).then((tokens) => {
      setAuthenticatedSession(tokens.accessToken, tokens.idToken);
    }).catch(() => undefined);
  }, [request, response, redirectUri]);

  return {
    ready: !!request,
    signedIn: response?.type === "success",
    signIn: () => promptAsync(),
  };
}
