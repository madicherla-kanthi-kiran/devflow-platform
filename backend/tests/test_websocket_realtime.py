from fastapi.testclient import TestClient


def test_websocket_realtime_task_broadcast_and_auth(client: TestClient) -> None:
    u1 = client.post(
        "/api/auth/register",
        json={"email": "ws1@devflow.io", "full_name": "WS User One", "password": "StrongPass!2026"},
    ).json()
    u2 = client.post(
        "/api/auth/register",
        json={"email": "ws2@devflow.io", "full_name": "WS User Two", "password": "StrongPass!2026"},
    ).json()

    h1 = {"Authorization": f"Bearer {u1['access_token']}"}
    org_id = client.get("/api/orgs", headers=h1).json()[0]["id"]
    client.post(f"/api/orgs/{org_id}/members", headers=h1, json={"email": "ws2@devflow.io", "role": "member"})

    with client.websocket_connect(f"/ws/orgs/{org_id}?token={u2['access_token']}") as ws:
        presence = ws.receive_json()
        assert presence["type"] == "presence_update"
        assert len(presence["online_users"]) == 1

        # Trigger REST mutation from user 1 -> user 2 receives real-time WS event
        created = client.post(
            f"/api/orgs/{org_id}/tasks",
            headers=h1,
            json={"title": "Real-time Sync Verification", "status": "todo", "priority": "critical"},
        )
        assert created.status_code == 201
        event = ws.receive_json()
        assert event["type"] == "task_created"
        assert event["task"]["title"] == "Real-time Sync Verification"

        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["type"] == "pong"
