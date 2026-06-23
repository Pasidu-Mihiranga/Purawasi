"""Auth & access-control regression tests (issues #7, #8, #9, #15).

Locks in: roles cannot be elevated via a header, admin analytics/enrichment are
behind the admin token, and session transcripts can't be read cross-user (IDOR).
"""

from tests.conftest import admin_auth_headers, stream_chat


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
    owner = client.post("/citizens/guest").json()
    owner_hdrs = {"Authorization": f"Bearer {owner['token']}"}
    events, _ = stream_chat(client, "How do I renew my passport?", user_id=owner["user_id"])
    sid = next(e["session_id"] for e in events if e.get("type") == "meta")

    # Owner can read their own transcript.
    assert client.get(f"/sessions/{sid}/turns", headers=owner_hdrs).status_code == 200

    # A different user (their own token) cannot read it.
    intruder = client.post("/citizens/guest").json()
    intruder_hdrs = {"Authorization": f"Bearer {intruder['token']}"}
    assert client.get(f"/sessions/{sid}/turns", headers=intruder_hdrs).status_code == 403
