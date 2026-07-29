"""Citizen Action Center endpoint and ownership regression tests."""


def _session(client):
    data = client.post("/citizens/guest").json()
    return data, {"Authorization": f"Bearer {data['token']}"}


def test_task_crud_and_cross_user_mutations_are_blocked(client):
    owner, owner_headers = _session(client)
    _, intruder_headers = _session(client)

    assert client.post("/me/tasks", json={"title": "Get a certified copy"}).status_code == 401
    task = client.post(
        "/me/tasks",
        json={"title": "Get a certified copy", "service": "birth_certificate", "priority": "high"},
        headers=owner_headers,
    ).json()
    task_id = task["id"]
    assert task["user_id"] == owner["user_id"]
    assert client.get("/me/tasks", headers=owner_headers).json()[0]["id"] == task_id

    assert client.patch(
        f"/me/tasks/{task_id}", json={"title": "Updated"}, headers=intruder_headers
    ).status_code == 404
    assert client.post(f"/me/tasks/{task_id}/complete", headers=intruder_headers).status_code == 404
    assert client.delete(f"/me/tasks/{task_id}", headers=intruder_headers).status_code == 404

    updated = client.patch(
        f"/me/tasks/{task_id}", json={"title": "Updated"}, headers=owner_headers
    ).json()
    assert updated["title"] == "Updated"
    completed = client.post(f"/me/tasks/{task_id}/complete", headers=owner_headers).json()
    assert completed["status"] == "completed"
    reopened = client.post(f"/me/tasks/{task_id}/reopen", headers=owner_headers).json()
    assert reopened["status"] == "open"


def test_checklist_instantiation_is_idempotent_and_action_center_is_connected(client):
    _, headers = _session(client)

    first = client.post("/me/checklists/passport/instantiate", headers=headers)
    assert first.status_code == 200
    assert len(first.json()) >= 2
    second = client.post("/me/checklists/passport/instantiate", headers=headers)
    assert second.status_code == 200
    assert second.json() == []

    center = client.get("/me/action-center", headers=headers)
    assert center.status_code == 200
    data = center.json()
    # `tasks` now also contains the service_track container row. That row groups
    # the checklist rather than being something the citizen can do, so it is
    # excluded from the open-task badge count.
    actionable = [t for t in data["tasks"]
                  if t["status"] == "open" and t["kind"] != "service_track"]
    assert data["open_task_count"] == len(actionable)
    assert data["tracks"], "the checklist is grouped under a service track"
    assert data["next_actions"]


def test_deleted_tasks_disappear_from_lists(client):
    _, headers = _session(client)
    task = client.post("/me/tasks", json={"title": "Temporary"}, headers=headers).json()
    assert client.delete(f"/me/tasks/{task['id']}", headers=headers).status_code == 204
    assert client.get("/me/tasks", headers=headers).json() == []
