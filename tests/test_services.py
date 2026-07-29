"""Service-workflow evals (plan §15): checklist completeness, eligibility, journey."""

import pytest

SERVICES_WITH_CHECKLISTS = ["passport", "nic", "birth_certificate", "vehicle_registration"]


@pytest.mark.parametrize("service", SERVICES_WITH_CHECKLISTS)
def test_checklist_complete(client, service):
    r = client.get(f"/services/{service}/checklist")
    assert r.status_code == 200
    data = r.json()
    assert len(data["items"]) >= 2, f"{service} checklist too short"
    assert all("label" in it and "source" in it for it in data["items"])


@pytest.mark.parametrize("service", SERVICES_WITH_CHECKLISTS)
def test_journey_present(client, service):
    data = client.get(f"/services/{service}/checklist").json()
    assert len(data["journey"]) >= 2


def test_eligibility(client):
    r = client.get("/services/nic/eligibility")
    assert r.status_code == 200
    assert r.json()["criteria"]


def test_application_lifecycle(client):
    session = client.post("/citizens/guest").json()
    h = {"Authorization": f"Bearer {session['token']}"}
    app = client.post("/applications?service=passport", headers=h).json()
    aid = app["id"]
    j = client.post(f"/applications/{aid}/journey", headers=h).json()
    assert j["timeline"][0]["state"] == "current"
    adv = client.post(f"/applications/{aid}/advance", headers=h).json()
    assert adv["current_step"] == 1
