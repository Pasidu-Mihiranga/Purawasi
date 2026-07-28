"""Guest continuity is preserved when a signed Keycloak subject arrives."""


async def test_keycloak_claim_links_guest_owned_rows(monkeypatch):
    from src.api import deps
    from src.infrastructure.db.store import get_store

    store = get_store()
    guest = "guest-link-source"
    await store.insert("chat_sessions", {"id": "link-session", "user_id": guest, "title": "Demo"})
    monkeypatch.setattr(deps.settings, "keycloak_url", "http://keycloak.test")
    monkeypatch.setattr(
        deps,
        "verify_keycloak_token",
        lambda token: {"sub": "kc-linked-citizen", "role": "citizen"},
    )

    identity = await deps.get_identity(
        authorization="Bearer verified-token", x_user_id=guest
    )

    assert identity.user_id == "kc-linked-citizen"
    assert (await store.get("chat_sessions", "link-session"))["user_id"] == "kc-linked-citizen"
    assert await store.list("identity_links", where={"keycloak_sub": "kc-linked-citizen"})
