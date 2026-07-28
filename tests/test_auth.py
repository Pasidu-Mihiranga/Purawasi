"""Auth & access-control regression tests (issues #7, #8, #9, #15).

Locks in: roles cannot be elevated via a header, admin analytics/enrichment are
behind the admin token, and session transcripts can't be read cross-user (IDOR).
"""

from tests.conftest import admin_auth_headers, new_guest, stream_chat


def test_keycloak_claim_roles_are_mapped_without_network():
    from src.infrastructure.security.oidc import claims_to_identity

    claims = {
        "sub": "keycloak-sub-1",
        "realm_access": {"roles": ["citizen"]},
        "resource_access": {"purawasi-api": {"roles": ["officer"]}},
    }
    identity = claims_to_identity(claims)
    assert identity["sub"] == "keycloak-sub-1"
    assert identity["role"] == "officer"
    assert identity["provider"] == "keycloak"


async def test_keycloak_identity_provider_uses_verified_claims(monkeypatch):
    from src.api import deps

    monkeypatch.setattr(deps.settings, "keycloak_url", "http://keycloak.test")
    monkeypatch.setattr(
        deps,
        "verify_keycloak_token",
        lambda token: {"sub": "kc-citizen-1", "role": "analyst"},
    )

    identity = await deps.get_identity(authorization="Bearer verified-token")

    assert identity.user_id == "kc-citizen-1"
    assert identity.role.value == "analyst"
    assert identity.authenticated is True
    assert identity.provider == "keycloak"


async def test_keycloak_analyst_can_read_analytics(monkeypatch):
    from src.infrastructure.security import admin_auth

    monkeypatch.setattr(admin_auth.settings, "keycloak_url", "http://keycloak.test")
    monkeypatch.setattr(
        admin_auth,
        "verify_token",
        lambda token: None,
    )
    monkeypatch.setattr(
        "src.infrastructure.security.oidc.verify_keycloak_token",
        lambda token: {"sub": "kc-analyst-1", "role": "analyst"},
    )

    claims = await admin_auth.require_analytics_access("Bearer verified-token")

    assert claims["sub"] == "kc-analyst-1"


def test_role_header_cannot_grant_analytics(client):
    # A spoofed role header must not unlock institutional analytics.
    for path in (
        "/admin/analytics/bottlenecks",
        "/admin/analytics/feedback",
        "/admin/analytics/service-quality",
    ):
        assert client.get(path, headers={"X-User-Role": "officer"}).status_code == 401
        assert client.get(path, headers={"X-User-Role": "admin"}).status_code == 401


def test_admin_token_unlocks_analytics(client):
    r = client.get("/admin/analytics/service-quality", headers=admin_auth_headers())
    assert r.status_code == 200


def test_guest_gets_signed_token(client):
    data = client.post("/citizens/guest").json()
    assert data["user_id"].startswith("guest-")
    assert data["token"], "guest bootstrap must return a signed session token"


def test_session_turns_idor_blocked(client):
    # Owner creates a session with one turn.
    owner_id, owner_hdrs = new_guest(client)
    events, _ = stream_chat(client, "How do I renew my passport?", headers=owner_hdrs)
    sid = next(e["session_id"] for e in events if e.get("type") == "meta")

    # Owner can read their own transcript.
    assert client.get(f"/sessions/{sid}/turns", headers=owner_hdrs).status_code == 200

    # A different user (their own token) cannot read it.
    _, intruder_hdrs = new_guest(client)
    assert client.get(f"/sessions/{sid}/turns", headers=intruder_hdrs).status_code == 403

    # Nor can someone who simply echoes the owner's id back in a header, or who
    # sends nothing at all. Anonymous history is only reachable with its token.
    assert client.get(
        f"/sessions/{sid}/turns", headers={"X-User-Id": owner_id}
    ).status_code == 403
    assert client.get(f"/sessions/{sid}/turns").status_code == 403


def test_notifications_and_reminders_are_owner_scoped(client):
    owner = client.post("/citizens/guest").json()
    intruder = client.post("/citizens/guest").json()
    owner_headers = {"Authorization": f"Bearer {owner['token']}"}
    intruder_headers = {"Authorization": f"Bearer {intruder['token']}"}

    notification = client.post("/notifications/test", headers=owner_headers).json()
    notification_id = notification["id"]
    assert client.post(f"/notifications/{notification_id}/read", headers=intruder_headers).status_code == 404
    assert client.post(f"/notifications/{notification_id}/read", headers=owner_headers).status_code == 200

    reminder = client.post(
        "/services/reminders",
        json={"service": "passport", "remind_at": 4102444800},
        headers=owner_headers,
    ).json()
    reminder_id = reminder["id"]
    assert client.post(
        "/services/feedback-done",
        json={"reminder_id": reminder_id},
        headers=intruder_headers,
    ).status_code == 404


def test_application_endpoints_are_owner_scoped(client):
    owner = client.post("/citizens/guest").json()
    intruder = client.post("/citizens/guest").json()
    owner_headers = {"Authorization": f"Bearer {owner['token']}"}
    intruder_headers = {"Authorization": f"Bearer {intruder['token']}"}
    app = client.post("/applications?service=passport", headers=owner_headers).json()
    aid = app["id"]
    assert client.get(f"/applications/{aid}/status", headers=intruder_headers).status_code == 404
    assert client.post(f"/applications/{aid}/journey", headers=intruder_headers).status_code == 404
    assert client.post(f"/applications/{aid}/advance", headers=intruder_headers).status_code == 404


# ── Anonymous (signed-out) chat is private, ChatGPT-style ──


def test_anonymous_chat_mints_its_own_identity(client):
    """A signed-out visitor gets a fresh guest plus a token in the meta event."""
    events, _ = stream_chat(client, "How do I renew my passport?")
    meta = next(e for e in events if e.get("type") == "meta")
    assert meta["user_id"].startswith("guest-")
    assert meta["token"], "an unrecognized caller must be handed a session token"

    # That token — and nothing else — reopens the conversation.
    hdrs = {"Authorization": f"Bearer {meta['token']}"}
    assert client.get(f"/sessions/{meta['session_id']}/turns", headers=hdrs).status_code == 200
    assert [s["session_id"] for s in client.get("/citizens/sessions", headers=hdrs).json()] == [
        meta["session_id"]
    ]


def test_anonymous_visitors_cannot_see_each_other(client):
    """Two signed-out visitors must not see one another's chats."""
    first, _ = stream_chat(client, "How do I get a birth certificate?")
    first_meta = next(e for e in first if e.get("type") == "meta")
    second, _ = stream_chat(client, "How do I renew my NIC?")
    second_meta = next(e for e in second if e.get("type") == "meta")

    assert first_meta["user_id"] != second_meta["user_id"]
    second_hdrs = {"Authorization": f"Bearer {second_meta['token']}"}

    # The second visitor's sidebar holds only their own conversation...
    listed = {s["session_id"] for s in client.get("/citizens/sessions", headers=second_hdrs).json()}
    assert listed == {second_meta["session_id"]}
    # ...and they cannot read the first visitor's transcript, even knowing both ids.
    assert client.get(
        f"/sessions/{first_meta['session_id']}/turns", headers=second_hdrs
    ).status_code == 403
    assert client.get(
        f"/sessions/{first_meta['session_id']}/turns",
        headers={**second_hdrs, "X-User-Id": first_meta["user_id"]},
    ).status_code == 403


def test_body_user_id_cannot_claim_another_visitor(client):
    """Naming someone else in the request body must not write into their history."""
    owner_id, owner_hdrs = new_guest(client)
    events, _ = stream_chat(client, "How do I renew my passport?", headers=owner_hdrs)
    owner_session = next(e["session_id"] for e in events if e.get("type") == "meta")

    hijack, _ = stream_chat(
        client, "sneaking in", user_id=owner_id, session_id=owner_session
    )
    hijack_meta = next(e for e in hijack if e.get("type") == "meta")
    assert hijack_meta["user_id"] != owner_id
    assert hijack_meta["session_id"] != owner_session

    # The owner's transcript is untouched by the impostor's turn.
    turns = client.get(f"/sessions/{owner_session}/turns", headers=owner_hdrs).json()
    assert all(t["content"] != "sneaking in" for t in turns)


def test_signed_out_caller_has_no_personal_surfaces(client):
    """With no token there is no identity, so nothing personal is served."""
    assert client.get("/citizens/sessions").json() == []
    assert client.get("/notifications").json() == []
    assert client.post("/notifications/x/read").status_code == 401
    profile = client.get("/me/profile").json()
    assert profile["display_name"] == "" and profile["top_services"] == []
