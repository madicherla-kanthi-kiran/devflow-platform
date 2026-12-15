from fastapi.testclient import TestClient


def test_analytics_and_calendar_views(client: TestClient) -> None:
    reg = client.post(
        "/api/auth/register",
        json={"email": "metrics@devflow.io", "full_name": "Metrics Owner", "password": "StrongPass!2026"},
    ).json()
    headers = {"Authorization": f"Bearer {reg['access_token']}"}
    org_id = client.get("/api/orgs", headers=headers).json()[0]["id"]
    assert client.post(f"/api/orgs/{org_id}/seed", headers=headers).status_code == 200

    analytics = client.get(f"/api/orgs/{org_id}/analytics", headers=headers)
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["total_tasks"] == 5
    assert data["done_tasks"] == 1
    assert data["completion_rate_pct"] == 20.0

    cal = client.get(f"/api/orgs/{org_id}/calendar", headers=headers)
    assert cal.status_code == 200
    assert len(cal.json()["days"]) == 5
