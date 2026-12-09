from uuid import uuid4

from test_auth import _auth_header, _make_user, _setup_db, client


def test_same_url_is_reused_only_within_its_workspace():
    a = _auth_header(_make_user("scope-a@example.com")["access_token"])
    b = _auth_header(_make_user("scope-b@example.com")["access_token"])
    payload = {"url": f"https://github.com/testowner/scope-{uuid4().hex}"}

    def register(headers):
        response = client.post("/api/repos", headers=headers, json=payload)
        assert response.status_code == 200, response.text
        return response.json()["id"]

    first = register(a)
    second = register(b)
    guest = register({})
    assert len({first, second, guest}) == 3
    assert [register(a), register(b), register({})] == [first, second, guest]

    for headers, repo_id in ((a, first), (b, second), ({}, guest)):
        job = client.post(f"/api/repos/{repo_id}/sync", headers=headers, json={})
        assert job.status_code == 200
        assert job.json()["repository_id"] == repo_id
        assert client.get(f"/api/jobs/{job.json()['id']}", headers=headers).status_code == 200

    library = client.get("/api/repos", headers=b).json()
    assert second in {repo["id"] for repo in library}
    assert first not in {repo["id"] for repo in library}
    assert client.get(f"/api/repos/{first}", headers=b).status_code == 403
    assert client.get(f"/api/repos/{first}").status_code == 401
