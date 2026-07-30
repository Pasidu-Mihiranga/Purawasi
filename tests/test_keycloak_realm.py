"""Static checks for the local Keycloak realm contract."""

import json
from pathlib import Path

from src.infrastructure.config import Settings


def test_local_realm_is_secret_free_and_has_required_clients():
    path = Path(__file__).parents[1] / "infra" / "keycloak" / "realm-purawasi.json"
    realm = json.loads(path.read_text())
    clients = {client["clientId"]: client for client in realm["clients"]}
    roles = {role["name"] for role in realm["roles"]["realm"]}

    assert realm["realm"] == "purawasi"
    assert {"citizen", "analyst", "officer", "admin"} <= roles
    assert {
        "purawasi-api", "purawasi-web", "purawasi-mobile", "purawasi-admin-web",
        "purawasi-worker",
    } <= clients.keys()
    assert all("secret" not in client for client in realm["clients"])
    assert clients["purawasi-web"]["attributes"]["pkce.code.challenge.method"] == "S256"


def test_web_client_accepts_the_local_ui_origins():
    """The browser sends redirect_uri = window.location.origin + pathname. If the
    origin the UI actually runs on is missing here, Keycloak rejects the login."""
    path = Path(__file__).parents[1] / "infra" / "keycloak" / "realm-purawasi.json"
    realm = json.loads(path.read_text())
    web = next(c for c in realm["clients"] if c["clientId"] == "purawasi-web")
    # 5173 = vite dev, 4173 = vite preview, 8080 = the nginx image from compose.
    for port in (5173, 4173, 8080):
        assert f"http://localhost:{port}/*" in web["redirectUris"]
        assert f"http://localhost:{port}" in web["webOrigins"]


def test_realm_seeds_a_signin_ready_demo_citizen():
    """A local realm with no users leaves the sign-in button with nothing to sign
    in as. The seeded citizen is local-only — never import this realm anywhere
    shared."""
    path = Path(__file__).parents[1] / "infra" / "keycloak" / "realm-purawasi.json"
    realm = json.loads(path.read_text())
    demo = next(u for u in realm["users"] if u["username"] == "demo.citizen")
    assert demo["enabled"] and "citizen" in demo["realmRoles"]
    assert demo["credentials"][0]["type"] == "password"


def test_docker_api_can_use_public_issuer_and_internal_jwks_url():
    settings = Settings(
        keycloak_url="http://localhost:8081",
        keycloak_jwks_url_override="http://keycloak:8080/realms/purawasi/protocol/openid-connect/certs",
    )
    assert settings.keycloak_issuer == "http://localhost:8081/realms/purawasi"
    assert settings.keycloak_jwks_url.startswith("http://keycloak:8080/")
