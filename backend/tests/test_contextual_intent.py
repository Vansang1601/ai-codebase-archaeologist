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


    class EmptyProvider:
        def chat(self, *_args, **kwargs):
            return iter(()) if kwargs.get("stream") else "   "

    monkeypatch.setattr("app.chat_router.get_llm_client", EmptyProvider)
    for stream in (False, True):
        response = client.post("/api/chat", json={**body, "stream": stream},
                               headers=_auth_header(owner["access_token"]))
        assert response.status_code == 200
        assert "model_unreliable" in response.text and "[E1]" in response.text
        if stream:
            assert "event: done" in response.text
        else:
            assert response.json()["grounded"] is False
            assert response.json()["evidence"][0]["commit_sha"] == sha


def test_selected_code_retrieves_referenced_context_from_same_file(monkeypatch):
    import json
    from types import SimpleNamespace
    from uuid import uuid4

    from test_auth import _auth_header, _make_user, client
    from app.database import Base, SessionLocal, engine
    from app.models import Chunk, CodeFile, Repository, Snapshot

    Base.metadata.create_all(bind=engine)
    owner = _make_user("same-file-context@example.com")
    source = 'VI_WORDS = {"catalog": "Danh mục"}\n\ndef controller_label(stem):\n    return VI_WORDS.get(stem, stem)\n'
    sha = uuid4().hex + "bead"
    with SessionLocal() as db:
        repo = Repository(tenant_id=owner["tenant_id"], canonical_url=f"zip://{sha}", owner="test", name="context")
        db.add(repo)
        db.flush()
        snapshot = Snapshot(repository_id=repo.id, commit_sha=sha, status="ready")
        db.add(snapshot)
        db.flush()
        file = CodeFile(snapshot_id=snapshot.id, path="analysis.py", language="python", content=source,
                        content_hash="source-hash", line_count=4)
        db.add(file)
        db.flush()
        chunk = Chunk(snapshot_id=snapshot.id, file_id=file.id, path=file.path, line_start=1, line_end=4,
                      content_hash="chunk-hash", content=source, vector_json=json.dumps({"hash": [], "semantic": None}))
        db.add(chunk)
        db.commit()
        repo_id = repo.id

    monkeypatch.setattr("app.chat_router.retrieve", lambda *_args, **_kwargs:
                        (None, [SimpleNamespace(chunk=chunk, score=0.9)]))
    captured = []

    class Capture:
        def chat(self, messages, **_kwargs):
            captured.extend(messages)
            return "`VI_WORDS` ánh xạ `catalog` thành `Danh mục` [E2]."

    monkeypatch.setattr("app.chat_router.get_llm_client", Capture)
    selected = "    return VI_WORDS.get(stem, stem)"
    response = client.post("/api/chat", headers=_auth_header(owner["access_token"]), json={
        "project_id": repo_id, "commit_sha": sha, "mode": "repo", "stream": False,
        "message": "Trong mã nguồn, catalog được ánh xạ thành nhãn nào?",
        "selection": {"path": "analysis.py", "line_start": 4, "line_end": 4,
                      "start_column": 0, "end_column": len(selected), "selected_text": selected},
    })
    assert response.status_code == 200, response.text
    result = response.json()
    prompt = "\n".join(message["content"] for message in captured)
    assert "Danh mục" in prompt
    assert "inspect its definition" in prompt
    assert [(e["path"], e["line_start"], e["line_end"]) for e in result["evidence"]] == [
        ("analysis.py", 4, 4), ("analysis.py", 1, 1)
    ]


def test_verified_controller_label_uses_selected_code_and_literal_mapping():
    from app.chat_router import _verified_named_mapping_answer
    from app.intelligence import citation_ids_valid, verify_claim_grounding
    from app.source_range import SourceRange

    selected_code = '''def controller_label(stem):
    base = re.sub(r"(?:Controller|Servlet)$", "", stem) or stem
admin = base.startswith("Admin") and len(base) > 5
if admin:
    base = base[5:]
words = re.findall(r"[A-Z][a-z0-9]*|[a-z0-9]+", base) or [base]
text = " ".join(VI_WORDS.get(w.lower(), w) for w in words)
return ("Quản trị · " + text) if admin else text'''
    mapping = 'VI_WORDS = {"catalog": "Danh mục"}'
    blocks = [
        {"id": "E1", "path": "backend/app/analysis_view.py", "line_start": 80,
         "line_end": 85, "content": selected_code},
        {"id": "E2", "path": "backend/app/analysis_view.py", "line_start": 20,
         "line_end": 20, "content": mapping},
    ]
    evidence = [{"id": block["id"], "path": block["path"],
                 "line_start": block["line_start"], "line_end": block["line_end"]}
                for block in blocks]
    selection = SourceRange(path="backend/app/analysis_view.py", line_start=80, line_end=85,
                            start_column=0, end_column=len(selected_code), selected_text=selected_code)
    answer = _verified_named_mapping_answer(
        "Với đầu vào AdminCatalogServlet, nhãn hiển thị thế nào?",
        selected_code, selection, evidence, blocks, "vi",
    )

    assert answer is not None
    assert "`catalog`" in answer and "`Danh mục`" in answer
    assert "tiền tố `Quản trị ·`" in answer
    assert citation_ids_valid(answer, 2)
    grounding = verify_claim_grounding(answer, blocks, strict=True)
    assert grounding["score"] == 100, grounding

    model_style = ("Hàm `controller_label` bỏ hậu tố `Servlet`, tra `catalog` qua `VI_WORDS` thành `Danh mục` "
                   "[E1][E2]. Nhánh `admin` dùng tiền tố Quản trị · [E1].")
    style_grounding = verify_claim_grounding(model_style, blocks, strict=True)
    assert style_grounding["score"] == 100, style_grounding
