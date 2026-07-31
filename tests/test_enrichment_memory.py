"""Enrichment loop, memory, and RBAC evals (plan §7, §9, §15)."""

import uuid

from tests.conftest import admin_auth_headers, new_guest, stream_chat


def test_enrichment_promotion_threshold(client):
    desc = f"Bring an extra stamped copy {uuid.uuid4().hex[:6]}"
    body = {"service": "passport", "district": "Galle", "type": "document", "description": desc}
    for u in ["guest-a", "guest-b", "guest-c"]:
        client.post("/enrichment", json={**body, "reporter_user_id": u})
    pending = client.get("/admin/enrichment", headers=admin_auth_headers()).json()
    assert all(p["description"] != desc for p in pending), "should auto-promote at threshold"
    cl = client.get("/services/passport/checklist?district=Galle").json()
    assert any(it["source"] == "community" for it in cl["items"])


def test_enrichment_rbac(client):
    # No admin token → rejected. A spoofed role header must not grant access.
    assert client.get("/admin/enrichment").status_code == 401
    assert client.get("/admin/enrichment", headers={"X-User-Role": "officer"}).status_code == 401


def test_memory_distill_and_rbac(client):
    uid, hdrs = new_guest(client)
    stream_chat(client, "I live in Matara and need a birth certificate", headers=hdrs)
    mem = client.get(f"/memory/{uid}", headers=hdrs).json()
    assert "facts" in mem
    # Another user cannot read it, and neither can a bare header claiming to be
    # the owner — only the signed token counts.
    _, intruder_hdrs = new_guest(client)
    assert client.get(f"/memory/{uid}", headers=intruder_hdrs).status_code == 403
    assert client.get(f"/memory/{uid}", headers={"X-User-Id": uid}).status_code == 403
