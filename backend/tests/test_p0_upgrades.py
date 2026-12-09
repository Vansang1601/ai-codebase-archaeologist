from uuid import uuid4
from test_auth import client, _make_user, _auth_header
from app.database import SessionLocal
from app.models import Repository, Snapshot, CodeFile


def test_llm_health_never_crashes():
    r = client.get("/api/llm/health")
    assert r.status_code == 200
    body = r.json()
    assert "available" in body
    assert "provider" in body


def test_display_name_and_evidence_notes_isolation():
    u1 = _make_user("notes1@example.com")
    u2 = _make_user("notes2@example.com")

    db = SessionLocal()
    try:
        repo = Repository(
            canonical_url=f"https://github.com/example/notes-repo-{uuid4().hex[:8]}.git",
            owner="example",
            name="notes-repo",
            display_name="Custom Notes Study",
            tenant_id=u1["tenant_id"],
            status="ready",
        )
        db.add(repo)
        db.flush()
        snap = Snapshot(repository_id=repo.id, commit_sha="a" * 40, branch="main", status="ready", file_count=1)
        db.add(snap)
        db.flush()
        cf = CodeFile(
            snapshot_id=snap.id,
            path="app.py",
            language="python",
            size_bytes=40,
            line_count=3,
            content_hash="h" * 64,
            content="def hello():\n    return 'world'\n",
        )
        db.add(cf)
        db.commit()
        repo_id = repo.id
    finally:
        db.close()

    h1 = _auth_header(u1["access_token"])
    h2 = _auth_header(u2["access_token"])

    # Update display_name
    r_patch = client.patch(f"/api/repos/{repo_id}", json={"display_name": "Updated Study"}, headers=h1)
    assert r_patch.status_code == 200
    assert r_patch.json()["display_name"] == "Updated Study"

    # Invalid line range rejected
    r_bad = client.post(
        f"/api/repos/{repo_id}/notes",
        json={"commit_sha": "a" * 40, "path": "app.py", "line_start": 1, "line_end": 99, "note": "bad"},
        headers=h1,
    )
    assert r_bad.status_code == 422

    # Valid note saved
    r_ok = client.post(
        f"/api/repos/{repo_id}/notes",
        json={"commit_sha": "a" * 40, "path": "app.py", "line_start": 1, "line_end": 2, "note": "Entry function"},
        headers=h1,
    )
    assert r_ok.status_code == 200
    note_id = r_ok.json()["id"]
    assert "def hello():" in r_ok.json()["snippet"]

    # Another user cannot read or delete u1's repo/notes
    r_other = client.get(f"/api/repos/{repo_id}/notes", headers=h2)
    assert r_other.status_code == 403
    r_del_other = client.delete(f"/api/repos/{repo_id}/notes/{note_id}", headers=h2)
    assert r_del_other.status_code == 404

    # Owner can list & delete
    r_list = client.get(f"/api/repos/{repo_id}/notes", headers=h1)
    assert r_list.status_code == 200
    assert len(r_list.json()) == 1
    r_del = client.delete(f"/api/repos/{repo_id}/notes/{note_id}", headers=h1)
    assert r_del.status_code == 200
