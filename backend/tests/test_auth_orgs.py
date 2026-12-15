from fastapi.testclient import TestClient


def _register(client: TestClient, email: str, name: str) -> tuple[dict, int]:
    resp = client.post(
        "/api/auth/register",
        json={"email": email, "full_name": name, "password": "StrongPass!2026"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    orgs = client.get("/api/orgs", headers=headers).json()
    return headers, orgs[0]["id"]


def test_org_rbac_isolation_and_seed(client: TestClient) -> None:
    owner_h, org_id = _register(client, "lead@devflow.io", "Lead Dev")
    viewer_h, _ = _register(client, "viewer@devflow.io", "Viewer Dev")
    outsider_h, _ = _register(client, "other@devflow.io", "Other Dev")

    add = client.post(
        f"/api/orgs/{org_id}/members",
        headers=owner_h,
        json={"email": "viewer@devflow.io", "role": "viewer"},
    )
    assert add.status_code == 201

    assert client.post(f"/api/orgs/{org_id}/seed", headers=owner_h).json()["created"] == 5
    assert client.get(f"/api/orgs/{org_id}/tasks", headers=viewer_h).status_code == 200
    assert (
        client.post(f"/api/orgs/{org_id}/tasks", headers=viewer_h, json={"title": "Blocked"}).status_code
        == 403
    )
    assert client.get(f"/api/orgs/{org_id}/tasks", headers=outsider_h).status_code == 403
