"""Enrichment loop, memory, and RBAC evals (plan §7, §9, §15)."""

import uuid

from tests.conftest import stream_chat


def test_enrichment_promotion_threshold(client):
    desc = f"Bring an extra stamped copy {uuid.uuid4().hex[:6]}"
    body = {"service": "passport", "district": "Galle", "type": "document", "description": desc}
    for u in ["guest-a", "guest-b", "guest-c"]:
        client.post("/enrichment", json={**body, "reporter_user_id": u})
    pending = client.get("/admin/enrichment", headers={"X-User-Role": "officer"}).json()
    assert all(p["description"] != desc for p in pending), "should auto-promote at threshold"
    cl = client.get("/services/passport/checklist?district=Galle").json()
    assert any(it["source"] == "community" for it in cl["items"])


def test_enrichment_rbac(client):
    r = client.get("/admin/enrichment", headers={"X-User-Role": "guest"})
    assert r.status_code == 403


def test_memory_distill_and_rbac(client):
    uid = client.post("/citizens/guest").json()["user_id"]
    sid = client.post("/citizens/guest").json()["session_id"]
    stream_chat(client, "I live in Matara and need a birth certificate", user_id=uid, session_id=sid)
    mem = client.get(f"/memory/{uid}", headers={"X-User-Id": uid}).json()
    assert "facts" in mem
    # another user cannot read
    other = client.get(f"/memory/{uid}", headers={"X-User-Id": "guest-intruder"})
    assert other.status_code == 403
