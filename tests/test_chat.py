"""Chat path evals (plan §15): in/out-of-scope, grounding, streaming."""

from tests.conftest import stream_chat


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_in_scope_passport(client):
    events, answer = stream_chat(client, "How do I renew my passport?")
    verdicts = [e for e in events if e.get("type") == "done"]
    assert verdicts and verdicts[0]["verdict"] == "proceed"
    assert answer.strip()


def test_out_of_scope_rejected(client):
    events, _ = stream_chat(client, "Write me a poem about the ocean")
    done = [e for e in events if e.get("type") == "done"]
    assert done and done[0]["verdict"] == "out_of_scope"


def test_retrieval_grounded(client):
    events, _ = stream_chat(client, "What documents are needed for an NIC?")
    stages = [e for e in events if e.get("type") == "stage" and e["stage"] == "Retrieval"]
    assert any(s["status"] == "done" for s in stages)


def test_graph_introspection(client):
    r = client.get("/graph")
    assert r.status_code == 200
    assert "mermaid" in r.json()
