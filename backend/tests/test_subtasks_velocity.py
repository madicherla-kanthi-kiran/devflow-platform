from fastapi.testclient import TestClient


def test_subtasks_checklist_and_velocity_endpoint(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={"email": "vel@devflow.io", "full_name": "Velocity Lead", "password": "StrongPass!2026"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    org_id = client.get("/api/orgs", headers=headers).json()[0]["id"]

    t1 = client.post(
        f"/api/orgs/{org_id}/tasks",
        headers=headers,
        json={
            "title": "Harden Auth Gateway",
            "status": "in_progress",
            "priority": "critical",
            "subtasks": [
                {"id": "s1", "title": "Add rate limiter", "done": True},
                {"id": "s2", "title": "Add CSP headers", "done": False},
            ],
        },
    )
    assert t1.status_code == 201
    task_id = t1.json()["id"]
    assert len(t1.json()["subtasks"]) == 2

    vel1 = client.get(f"/api/orgs/{org_id}/velocity", headers=headers).json()
    assert vel1["total_subtasks"] == 2
    assert vel1["completed_subtasks"] == 1
    assert vel1["subtask_completion_pct"] == 50.0
    assert vel1["open_critical"] == 1

    # Toggle second subtask complete & mark task done
    upd = client.patch(
        f"/api/orgs/{org_id}/tasks/{task_id}",
        headers=headers,
        json={
            "status": "done",
            "subtasks": [
                {"id": "s1", "title": "Add rate limiter", "done": True},
                {"id": "s2", "title": "Add CSP headers", "done": True},
            ],
        },
    )
    assert upd.status_code == 200
    vel2 = client.get(f"/api/orgs/{org_id}/velocity", headers=headers).json()
    assert vel2["subtask_completion_pct"] == 100.0
    assert vel2["open_critical"] == 0
