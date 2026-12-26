"""Tests for the 4 essential real-world user features + unified single-model AI task engine."""
from __future__ import annotations

import io
import json
import zipfile
from uuid import uuid4

from test_auth import client, _make_user, _auth_header
from app.config import get_settings
from app.database import SessionLocal
from app.intelligence import verify_claim_grounding
from app.models import CodeFile, Snapshot


def _build_fullstack_zip() -> bytes:
    """Create a realistic mini fullstack repo (Next.js @/ alias + FastAPI prefixed router + SQLite/SQLAlchemy + .env.example + security risks)."""
    buf = io.BytesIO()
    secret_a = "AIza" + "SyFakeUnitTestKey12345678901234567890"
    secret_b = "ghp_" + "UnitTestToken1234567890abcdef12345"
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.md", "# Demo Shop\nFullstack sample application.\n")
        zf.writestr(".env.example", "DATABASE_URL=postgresql://localhost:5432/demo\nAUTH_SECRET=change-me\nSTRIPE_API_KEY=\n")
        zf.writestr("docker-compose.yml", "services:\n  api:\n    environment:\n      MY_SERVICE_PORT: ${MY_SERVICE_PORT:-8080}\n")
        zf.writestr(
            "frontend/tsconfig.json",
            json.dumps(
                {
                    "compilerOptions": {
                        "baseUrl": ".",
                        "paths": {"@/*": ["./src/*"]},
                    }
                }
            ),
        )
        zf.writestr(
            "frontend/package.json",
            json.dumps({"name": "demo-fe", "scripts": {"dev": "next dev", "build": "next build"}}),
        )
        zf.writestr(
            "frontend/src/lib/api.ts",
            'export async function fetchOrders() {\n  return fetch("/api/orders/list", { method: "GET" });\n}\n'
            'export async function renderBio(html: string) { return "<div dangerouslySetInnerHTML={{__html: html}} />"; }\n',
        )
        zf.writestr(
            "frontend/src/app/page.tsx",
            'import { fetchOrders } from "@/lib/api";\nexport default function HomePage() {\n  return fetchOrders();\n}\n',
        )
        zf.writestr(
            "backend/requirements.txt",
            "fastapi>=0.115\nsqlalchemy>=2.0\n",
        )
        zf.writestr(
            "backend/models.py",
            "class OrderRecord:\n    id: int\n",
        )
        zf.writestr(
            "backend/orders.py",
            "import os\n"
            "from fastapi import APIRouter\n"
            "from models import OrderRecord\n"
            'router = APIRouter(prefix="/api/orders")\n'
            f'GOOGLE_KEY = "{secret_a}"\n'
            f'GH_TOK = "{secret_b}"\n'
            'DB_DSN = os.getenv("CUSTOM_DB_DSN", "sqlite://")\n'
            '@router.get("/list")\n'
            "def list_orders(db, user_input: str = ''):\n"
            '    db.execute(f"SELECT * FROM orders WHERE name = {user_input}")\n'
            "    return db.query(OrderRecord).all()\n",
        )
    return buf.getvalue()


def test_essential_features_end_to_end(monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_provider", "mock")
    owner = _make_user(f"essential-owner-{uuid4().hex[:6]}@example.com")
    other = _make_user(f"essential-other-{uuid4().hex[:6]}@example.com")
    client.cookies.clear()

    # 1. Upload fullstack ZIP -> verifies @/ alias resolution + E2E cross-layer api_call edge
    zip_bytes = _build_fullstack_zip()
    up = client.post(
        "/api/repos/upload-zip",
        content=zip_bytes,
        headers={
            **_auth_header(owner["access_token"]),
            "X-Filename": "demo-shop.zip",
            "X-Project-Name": "Demo Shop",
            "X-Source-Mode": "zip",
        },
    )
    assert up.status_code == 200, up.text
    repo_id = up.json()["repository_id"]
    assert up.json()["dependency_count"] >= 2

    repo_resp = client.get(f"/api/repos/{repo_id}", headers=_auth_header(owner["access_token"]))
    assert repo_resp.status_code == 200
    sha = repo_resp.json()["snapshot"]["commit_sha"]

    # Check TS @/ alias + E2E cross-layer edge appear in graph & impact analysis
    graph_resp = client.get(f"/api/repos/{repo_id}/graph", params={"commit_sha": sha}, headers=_auth_header(owner["access_token"]))
    assert graph_resp.status_code == 200
    edges = {(e["source"], e["target"], e["kind"]) for e in graph_resp.json()["edges"]}
    assert ("frontend/src/app/page.tsx", "frontend/src/lib/api.ts", "import") in edges
    assert ("frontend/src/lib/api.ts", "backend/orders.py", "api_call") in edges

    # Impact on backend/orders.py propagates across api_call + @/ import up to page.tsx!
    imp_resp = client.post(
        f"/api/repos/{repo_id}/impact",
        json={"target_path": "backend/orders.py", "depth": 3, "commit_sha": sha},
        headers=_auth_header(owner["access_token"]),
    )
    assert imp_resp.status_code == 200
    assert "frontend/src/lib/api.ts" in imp_resp.json()["affected"]
    assert "frontend/src/app/page.tsx" in imp_resp.json()["affected"]

    # 2. E2E Flows API links UI caller -> API handler -> Data model
    e2e_resp = client.get(f"/api/repos/{repo_id}/e2e-flows", params={"commit_sha": sha}, headers=_auth_header(owner["access_token"]))
    assert e2e_resp.status_code == 200
    e2e = e2e_resp.json()
    assert e2e["summary"]["matched_frontend_calls"] >= 1
    flow0 = next((fl for fl in e2e["flows"] if fl["route"] == "/api/orders/list"), None)
    assert flow0 is not None
    assert flow0["verified"] == "full_stack"
    assert flow0["frontend"]["path"] == "frontend/src/lib/api.ts"
    assert flow0["backend"]["handler"] == "list_orders"
    assert any(m["name"] == "OrderRecord" for m in flow0["data_models"])

    # 3. Security & Secret Audit finds secrets (masked!) + SQLi
    sec_resp = client.get(f"/api/repos/{repo_id}/security-audit", params={"commit_sha": sha, "lang": "vi"}, headers=_auth_header(owner["access_token"]))
    assert sec_resp.status_code == 200
    sec = sec_resp.json()
    assert sec["security_score"] < 85
    kinds = {f["kind"] for f in sec["findings"]}
    assert "hardcoded_secret" in kinds
    assert "sql_injection" in kinds
    # Verify raw secrets are masked in returned snippets
    raw_dump = json.dumps(sec)
    assert "SyFakeUnitTestKey" not in raw_dump
    assert "UnitTestToken12345" not in raw_dump

    # 4. Smart Onboarding Runbook & .env Inspector
    ob_resp = client.get(f"/api/repos/{repo_id}/onboarding", params={"commit_sha": sha, "lang": "vi"}, headers=_auth_header(owner["access_token"]))
    assert ob_resp.status_code == 200
    ob = ob_resp.json()
    assert len(ob["reading_steps"]) >= 5
    env_names = {e["name"] for e in ob["env_vars"]}
    assert {"DATABASE_URL", "AUTH_SECRET", "CUSTOM_DB_DSN", "MY_SERVICE_PORT"}.issubset(env_names)
    cmds = {c["command"] for c in ob["commands"]}
    assert "docker compose up -d --build" in cmds

    # 5. Single-Model AI Tasks (all 4 tasks cite [E#] + work cleanly in fallback or active LLM mode)
    for task_payload in (
        {"task": "onboarding_guide", "lang": "vi", "commit_sha": sha},
        {"task": "security_explain", "target_path": "backend/orders.py", "line_start": 6, "line_end": 7, "lang": "vi", "commit_sha": sha},
        {"task": "flow_explain", "target_path": "backend/orders.py", "route": "/api/orders/list", "lang": "vi", "commit_sha": sha},
        {"task": "impact_explain", "target_path": "backend/orders.py", "lang": "vi", "commit_sha": sha},
    ):
        ai_resp = client.post(f"/api/repos/{repo_id}/ai-task", json=task_payload, headers=_auth_header(owner["access_token"]))
        assert ai_resp.status_code == 200, ai_resp.text
        body = ai_resp.json()
        assert "[E1]" in body["answer"]
        assert len(body["evidence"]) >= 1
        assert "SyFakeUnitTestKey" not in json.dumps(body)

    # 6. Multi-task Research Candidate Generation (for training 1 model for the whole site)
    cand_resp = client.get(
        f"/api/research/{repo_id}/candidates",
        params={"commit_sha": sha, "project_name": "Demo Shop", "task_focus": "multi_task"},
        headers=_auth_header(owner["access_token"]),
    )
    assert cand_resp.status_code == 200, cand_resp.text
    cand_tasks = {c["task_type"] for c in cand_resp.json()["candidates"]}
    assert {"code_and_description", "onboarding", "flow", "impact", "security_review"}.issubset(cand_tasks)

    # 7. 1-Click Share Link: Other user gets 403 before share, 200 read with X-Share-Token, still blocked from mutating, and 403 again after revoke!
    assert client.get(f"/api/repos/{repo_id}", headers=_auth_header(other["access_token"])).status_code == 403
    assert client.get(f"/api/repos/{repo_id}/onboarding").status_code == 401

    sh_en = client.post(f"/api/repos/{repo_id}/share", headers=_auth_header(owner["access_token"]))
    assert sh_en.status_code == 200
    share_token = sh_en.json()["share_token"]
    assert share_token

    # Teammate (even guest or another logged-in user) reads everything via X-Share-Token
    shared_repo = client.get(f"/api/repos/{repo_id}", headers={"X-Share-Token": share_token})
    assert shared_repo.status_code == 200
    assert shared_repo.json()["is_shared_view"] is True
    assert shared_repo.json()["share_token"] is None  # share_token itself is not echoed to viewer

    assert client.get(f"/api/repos/{repo_id}/onboarding", headers={"X-Share-Token": share_token}).status_code == 200
    assert client.get(f"/api/repos/{repo_id}/security-audit", headers={"X-Share-Token": share_token}).status_code == 200
    assert client.get(f"/api/repos/{repo_id}/e2e-flows", headers={"X-Share-Token": share_token}).status_code == 200
    assert client.get(f"/api/research/deep-audit/{repo_id}", headers={"X-Share-Token": share_token}).status_code == 200

    # Read-only check: viewer cannot sync, resume, or delete even with valid share token
    assert client.post(f"/api/repos/{repo_id}/sync", json={}, headers={"X-Share-Token": share_token}).status_code == 401
    assert client.post(f"/api/repos/{repo_id}/sync", json={}, headers={**_auth_header(other["access_token"]), "X-Share-Token": share_token}).status_code == 403
    assert client.delete(f"/api/repos/{repo_id}", headers={**_auth_header(other["access_token"]), "X-Share-Token": share_token}).status_code == 403

    # Revoke share link -> viewer access is immediately revoked
    sh_rev = client.delete(f"/api/repos/{repo_id}/share", headers=_auth_header(owner["access_token"]))
    assert sh_rev.status_code == 200
    assert sh_rev.json()["share_enabled"] is False
    assert client.get(f"/api/repos/{repo_id}", headers={"X-Share-Token": share_token}).status_code == 401
    assert client.get(f"/api/repos/{repo_id}", headers={**_auth_header(other["access_token"]), "X-Share-Token": share_token}).status_code == 403


def test_research_grounding_drift_coverage_and_snapshot_diff(monkeypatch):
    monkeypatch.setattr(get_settings(), "llm_provider", "mock")
    owner = _make_user(f"research-ext-{uuid4().hex[:6]}@example.com")
    client.cookies.clear()

    # 1. Unit test Post-Generation Claim Grounding Verifier (verified vs hallucinated claim)
    ev = [{"path": "backend/orders.py", "line_start": 1, "line_end": 3, "content": "def list_orders():\n    return []"}]
    ok_res = verify_claim_grounding("Hàm `list_orders` xử lý lấy đơn hàng [E1].", ev)
    assert ok_res["score"] == 100 and ok_res["verified_claims"] == 1

    bad_res = verify_claim_grounding("Hàm `nonexistent_magic_fn` xử lý thanh toán [E1].", ev)
    assert bad_res["score"] == 0 and bad_res["claims"][0]["status"] == "unverified"

    # 2. Upload repo with intentional README drift (docs cite /api/legacy/signup & MISSING_ENV_VAR & ghost/file.py)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "README.md",
            "# Sample\nCall `/api/legacy/signup` and `/api/orders/list`.\n"
            "See `ghost/old_file.py` and set `MISSING_OLD_VAR`.\n",
        )
        zf.writestr("backend/orders.py", 'from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/orders")\n@router.get("/list")\ndef list_orders():\n    return []\n')

    up = client.post(
        "/api/repos/upload-zip",
        content=buf.getvalue(),
        headers={**_auth_header(owner["access_token"]), "X-Filename": "drift.zip", "X-Project-Name": "DriftRepo"},
    )
    assert up.status_code == 200
    repo_id = up.json()["repository_id"]
    base_sha = client.get(f"/api/repos/{repo_id}", headers=_auth_header(owner["access_token"])).json()["snapshot"]["commit_sha"]

    # Check Code-vs-Docs Drift
    drift_resp = client.get(f"/api/repos/{repo_id}/docs-drift", headers=_auth_header(owner["access_token"]))
    assert drift_resp.status_code == 200
    drift_kinds = {d["kind"] for d in drift_resp.json()["drifts"]}
    assert {"route_missing_in_code", "file_missing_in_code", "env_not_in_code"}.issubset(drift_kinds)

    # Check Coverage Report denominators
    cov_resp = client.get(f"/api/repos/{repo_id}/coverage", headers=_auth_header(owner["access_token"]))
    assert cov_resp.status_code == 200
    assert cov_resp.json()["files_read"] == 2
    assert cov_resp.json()["routes"]["total"] == 1

    # 3. Seed a second snapshot and verify Temporal Snapshot Diff
    head_sha = "b" * 40
    with SessionLocal() as db:
        s2 = Snapshot(repository_id=repo_id, commit_sha=head_sha, branch="main", status="ready", file_count=3, symbol_count=2, dependency_count=0)
        db.add(s2)
        db.flush()
        db.add(CodeFile(snapshot_id=s2.id, path="README.md", language="markdown", size_bytes=10, line_count=1, content_hash="h1", content="# Updated"))
        db.add(CodeFile(snapshot_id=s2.id, path="backend/orders.py", language="python", size_bytes=100, line_count=5, content_hash="h2", content='from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/orders")\n@router.get("/list")\ndef list_orders():\n    return []\n'))
        db.add(CodeFile(snapshot_id=s2.id, path="backend/payments.py", language="python", size_bytes=90, line_count=4, content_hash="h3", content='from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/pay")\n@router.post("/charge")\ndef charge():\n    return {}\n'))
        db.commit()

    diff_resp = client.get(
        f"/api/repos/{repo_id}/snapshot-diff",
        params={"base_sha": base_sha, "head_sha": head_sha, "lang": "vi"},
        headers=_auth_header(owner["access_token"]),
    )
    assert diff_resp.status_code == 200, diff_resp.text
    diff_data = diff_resp.json()
    assert "backend/payments.py" in diff_data["files"]["added"]
    assert any("/api/pay/charge" in rt["route"] for rt in diff_data["routes"]["added"])


def test_zip_upload_skips_macosx_and_summary_infers_specific_domain():
    import io
    import zipfile

    owner = _make_user("zip_domain_owner@example.com")
    headers = _auth_header(owner["access_token"])

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("__MACOSX/._app.py", "junk")
        zf.writestr(
            "backend/routers/books.py",
            'from fastapi import APIRouter\nrouter = APIRouter(prefix="/api/books")\n'
            '@router.get("/")\ndef list_books():\n    return []\n'
            '@router.post("/borrow")\ndef borrow_book():\n    return {"status": "borrowed"}\n',
        )
        zf.writestr(
            "backend/models/library.py",
            "class Book:\n    pass\nclass BorrowRecord:\n    pass\nclass Member:\n    pass\n",
        )
        zf.writestr(
            "frontend/app/catalog/page.tsx",
            "export default function CatalogPage() { return <div>Library</div>; }\n",
        )
    buf.seek(0)

    up_resp = client.post(
        "/api/repos/upload-zip",
        headers=headers,
        files={"file": ("campus-library.zip", buf.getvalue(), "application/zip")},
        data={"name": "campus-library"},
    )
    assert up_resp.status_code == 200, up_resp.text
    repo_id = up_resp.json()["repository_id"]

    with SessionLocal() as db:
        snap = db.query(Snapshot).filter(Snapshot.repository_id == repo_id).first()
        assert snap is not None
        sha = snap.commit_sha
        paths = [f.path for f in db.query(CodeFile).filter(CodeFile.snapshot_id == snap.id).all()]
        assert not any("__MACOSX" in p for p in paths)
        assert "backend/routers/books.py" in paths

    sum_resp = client.get(f"/api/repos/{repo_id}/summary", params={"sha": sha, "lang": "vi"}, headers=headers)
    assert sum_resp.status_code == 200, sum_resp.text
    data = sum_resp.json()
    assert data["what_it_does"]
    assert "thư viện" in data["what_it_does"].lower() or "mượn" in data["what_it_does"].lower() or "sách" in data["what_it_does"].lower()
    roles = data["code_insights"]["directory_roles"]
    assert any("sub_dirs" in r for r in roles)

    payload = {
        "message": "open backend/routers/books.py",
        "project_id": repo_id,
        "commit_sha": sha,
        "stream": False,
    }
    navigation = client.post("/api/chat", headers=headers, json=payload)
    assert navigation.status_code == 200, navigation.text
    assert navigation.json()["navigation_action"] == {
        "kind": "source", "repository_id": repo_id, "path": "backend/routers/books.py",
        "commit_sha": sha, "line_start": 1, "line_end": 1,
    }
    other = _make_user("zip_domain_other_tenant@example.com")
    denied = client.post("/api/chat", headers=_auth_header(other["access_token"]), json=payload)
    assert denied.status_code == 403, denied.text


def test_offline_overview_uses_snapshot_and_labels_static(monkeypatch):
    from app import chat_router
    owner = _make_user(f"offline-{uuid4().hex[:8]}@example.com")
    headers = _auth_header(owner["access_token"])
    up = client.post("/api/repos/upload-zip", content=_build_fullstack_zip(), headers={
        **headers, "X-Filename": "reading.zip", "X-Source-Mode": "zip",
    })
    rid = up.json()["repository_id"]
    sha = client.get(f"/api/repos/{rid}", headers=headers).json()["snapshot"]["commit_sha"]

    class Offline:
        def chat(self, *args, **kwargs):
            raise ConnectionError("offline")

    monkeypatch.setattr(chat_router, "get_llm_client", Offline)
    for stream in (False, True):
        response = client.post("/api/chat", headers=headers, json={
            "message": "Dự án này làm gì?", "project_id": rid, "commit_sha": sha,
            "locale": "vi", "stream": stream,
        })
        assert response.status_code == 200
        body = (json.loads([line[5:] for line in response.text.splitlines()
                            if line.startswith("data:")][-1]) if stream else response.json())
        assert body["mode"] == "static" and not body["grounded"]
        assert "Đã nhận diện" in body["answer"] and "[E1]" in body["answer"]
        assert body["evidence"] and all(e["commit_sha"] == sha for e in body["evidence"])

def test_local_menu_commands():
    from app.website_agent import route_question
    for name, expected in (
        ("Tổng quan", "overview"), ("Phân tích chức năng", "features"),
        ("Kiến trúc hệ thống", "architecture"), ("Lộ trình đọc mã", "reading"),
        ("Trình đọc mã", "code"), ("Trình đọc mã nguồn", "code"),
        ("Bản đồ mã nguồn", "dependencies"), ("Sơ đồ phụ thuộc", "dependencies"),
        ("Cơ sở dữ liệu (ERD)", "erd"), ("Phân tích tác động", "discovery"),
        ("Chất lượng mã", "findings"), ("Ghi chú", "handoff"), ("Xuất báo cáo", "report"),
    ):
        action = route_question("Mở " + name, "auto", True, True)
        assert action and action["action"] == expected, name
        assert not route_question("Đừng mở " + name, "auto", True, True)
