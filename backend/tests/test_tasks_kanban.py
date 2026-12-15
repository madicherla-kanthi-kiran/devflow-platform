from fastapi.testclient import TestClient


def test_kanban_task_lifecycle_comments_and_notifications(client: TestClient) -> None:
    lead = client.post(
        "/api/auth/register",
        json={"email": "k1@devflow.io", "full_name": "Kanthi Lead", "password": "StrongPass!2026"},
    ).json()
    eng = client.post(
        "/api/auth/register",
        json={"email": "k2@devflow.io", "full_name": "Engineer Two", "password": "StrongPass!2026"},
    ).json()

    lead_h = {"Authorization": f"Bearer {lead['access_token']}"}
    eng_h = {"Authorization": f"Bearer {eng['access_token']}"}
    org_id = client.get("/api/orgs", headers=lead_h).json()[0]["id"]

    client.post(
        f"/api/orgs/{org_id}/members",
        headers=lead_h,
        json={"email": "k2@devflow.io", "role": "member"},
    )

    task_resp = client.post(
        f"/api/orgs/{org_id}/tasks",
        headers=lead_h,
        json={
            "title": "Build WebSocket Presence",
            "description": "Broadcast online roster updates.",
            "status": "todo",
            "priority": "high",
            "assignee_id": eng["user"]["id"],
            "due_date": "2026-12-20",
            "labels": ["realtime"],
        },
    )
    assert task_resp.status_code == 201
    task_id = task_resp.json()["id"]

    # Assignee should receive notification
    notifs = client.get(f"/api/orgs/{org_id}/notifications", headers=eng_h).json()
    assert len(notifs) == 1
    assert "assigned you" in notifs[0]["message"]

    # Engineer moves card and adds comment
    move = client.patch(
        f"/api/orgs/{org_id}/tasks/{task_id}",
        headers=eng_h,
        json={"status": "in_progress", "position": 0},
    )
    assert move.status_code == 200
    assert move.json()["status"] == "in_progress"

    comment = client.post(
        f"/api/orgs/{org_id}/tasks/{task_id}/comments",
        headers=lead_h,
        json={"body": "Looks great, verify reconnection handling."},
    )
    assert comment.status_code == 201

    search = client.get(f"/api/orgs/{org_id}/tasks?q=WebSocket", headers=lead_h).json()
    assert len(search) == 1
    assert search[0]["comment_count"] == 1

    activity = client.get(f"/api/orgs/{org_id}/activity", headers=lead_h).json()
    assert len(activity) >= 4
