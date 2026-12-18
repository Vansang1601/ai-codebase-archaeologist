from app.contextual_intent import contextual_plan, source_reference


def test_normalized_multitask():
    plan = contextual_plan("cn, ERD và api", [])
    assert plan.tasks == ("technology", "database", "api")
    assert "foreign key" in plan.query


def test_followup_combines_history_and_selection():
    plan = contextual_plan("ở đâu", [{"role": "assistant", "content": "The callback uses load_settings."}],
                           path="app/main.py")
    assert plan.tasks == ("locate",)
    assert "load_settings" in plan.query
    assert "app/main.py" in plan.query


def test_model_may_rewrite_but_cannot_authorize_an_edit():
    plan = contextual_plan("cnnghe dự án", [],
                           classify=lambda _: '{"tasks":["technology","shell","edit",{}],"query":"manifest"}')
    assert plan.tasks == ("technology", "edit")
    assert "manifest" in plan.query
    assert not plan.explicit_edit


def test_patch_needs_explicit_intent():
    assert contextual_plan("sửa đi", []).explicit_edit
    assert not contextual_plan("explain what this patch changes", []).explicit_edit


def test_typo_alias_and_ambiguous_source_reference():
    assert contextual_plan("co so du liu + endpiont", []).tasks == ("database", "api")
    assert source_reference("sửa đi", [{"role": "assistant", "content": "src/app.py:11-14 [E1]"}]) == ("src/app.py", 11, 14)
    assert source_reference("sửa đi", [
        {"role": "assistant", "content": "src/a.py:1 và src/b.py:2."}
    ]) is None


def test_snapshot_tools_extract_static_routes_and_schema():
    from types import SimpleNamespace

    from app.snapshot_tools import inspect_snapshot

    files = [
        SimpleNamespace(path="schema.sql", content="CREATE TABLE tickets (id INTEGER PRIMARY KEY);"),
        SimpleNamespace(path="app.py", content='@app.get("/tickets")\ndef tickets():\n    return []\n'),
    ]
    database, api = inspect_snapshot(("database", "api"), files, "en")
    assert database.summary["tables"][0]["name"] == "tickets"
    assert database.locations == (("schema.sql", 1),)
    assert api.summary["routes"][0]["route"] == "/tickets"


def test_chat_patch_preview_is_snapshot_scoped_and_does_not_mutate(monkeypatch):
    from uuid import uuid4

    from test_auth import _auth_header, _make_user, client
    from app.database import Base, SessionLocal, engine
    from app.models import CodeFile, Repository, Snapshot

    Base.metadata.create_all(bind=engine)
    owner = _make_user("patch-owner@example.com")
    other = _make_user("patch-other@example.com")
    old = "def value():\n    return 1\n"
    sha = uuid4().hex + "deadbeef"
    with SessionLocal() as db:
        repo = Repository(tenant_id=owner["tenant_id"], canonical_url=f"zip://{sha}", owner="test", name="patch")
        db.add(repo)
        db.flush()
        repo_id = repo.id
        snapshot = Snapshot(repository_id=repo_id, commit_sha=sha)
        db.add(snapshot)
        db.flush()
        source = CodeFile(snapshot_id=snapshot.id, path="app.py", content=old, content_hash="old", line_count=2)
        db.add(source)
        db.flush()
        source_id = source.id
        db.commit()
    monkeypatch.setattr("app.chat_router.propose_edit", lambda *_: "    return 2")
    body = {"project_id": repo_id, "commit_sha": sha, "message": "sửa đi", "stream": False,
            "selection": {"path": "app.py", "line_start": 2, "line_end": 2}}
    denied = client.post("/api/chat", json=body, headers=_auth_header(other["access_token"]))
    assert denied.status_code in (403, 404)
    response = client.post("/api/chat", json=body, headers=_auth_header(owner["access_token"]))
    assert response.status_code == 200
    assert "+    return 2" in response.json()["patch"]["patch"]
    assert response.json()["patch"]["validation"] == "python_ast"
    with SessionLocal() as db:
        assert db.get(CodeFile, source_id).content == old

    class FailingProvider:
        def chat(self, *_args, **_kwargs):
            raise RuntimeError("provider offline")

    monkeypatch.setattr("app.chat_router.get_llm_client", FailingProvider)
    body["message"] = "file nào"
    response = client.post("/api/chat", json=body, headers=_auth_header(owner["access_token"]))
    assert response.status_code == 200
    assert response.json()["warning"] == "model_unavailable"
    assert response.json()["grounded"] is False
    assert response.json()["evidence"][0]["commit_sha"] == sha
    body["stream"] = True
    response = client.post("/api/chat", json=body, headers=_auth_header(owner["access_token"]))
    assert "event: done" in response.text and "model_unavailable" in response.text
