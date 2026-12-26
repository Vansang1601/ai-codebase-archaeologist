"""Regression tests for P0 fixes: OAuth mismatch diagnostics, Overview role grouping, and 50+ offline Archie queries."""
from __future__ import annotations

import json
from io import BytesIO
from uuid import uuid4
from zipfile import ZipFile

from test_auth import _auth_header, _make_user, _setup_db, client

from app.analysis_view import analyze


def _register_user(prefix: str = "archie-p0") -> tuple[dict, dict[str, str]]:
    email = f"{prefix}-{uuid4().hex[:8]}@example.com"
    data = _make_user(email)
    return data, _auth_header(data["access_token"])


def _make_sample_zip() -> bytes:
    buf = BytesIO()
    files = {
        "README.md": (
            "# Hệ thống Quản lý Phòng khám Gia đình\n"
            "Đề tài: Hệ thống đặt lịch khám, theo dõi bệnh án và kê đơn thuốc cho phòng khám gia đình.\n"
            "Dành cho bác sĩ, điều dưỡng và bệnh nhân đặt lịch khám trực tuyến.\n"
        ),
        "requirements.txt": "fastapi>=0.115\nsqlalchemy>=2.0\n",
        "backend/database.py": "from sqlalchemy.orm import declarative_base\nBase = declarative_base()\n",
        "backend/models.py": (
            "CREATE TABLE users (\n"
            "  id INTEGER PRIMARY KEY,\n"
            "  email TEXT NOT NULL\n"
            ");\n"
            "CREATE TABLE appointments (\n"
            "  id INTEGER PRIMARY KEY,\n"
            "  patient_id INTEGER REFERENCES users(id),\n"
            "  status TEXT\n"
            ");\n"
        ),
        "backend/appointments.py": (
            "from backend.database import Base\n\n"
            "def book_appointment(patient_id: int, slot: str):\n"
            "    if patient_id <= 0:\n"
            "        raise ValueError('Invalid patient')\n"
            "    return {'patient_id': patient_id, 'slot': slot, 'status': 'booked'}\n\n"
            "def list_appointments(patient_id: int):\n"
            "    return []\n"
        ),
        "backend/main.py": (
            "from fastapi import FastAPI\n"
            "from backend.appointments import book_appointment, list_appointments\n"
            "app = FastAPI()\n\n"
            "@app.post('/api/appointments')\n"
            "def create_appointment(patient_id: int, slot: str):\n"
            "    return book_appointment(patient_id, slot)\n\n"
            "@app.get('/api/appointments')\n"
            "def get_appointments(patient_id: int):\n"
            "    return list_appointments(patient_id)\n\n"
            "@app.post('/api/auth/login')\n"
            "def login_user(email: str):\n"
            "    return {'email': email}\n"
        ),
        "frontend/appointments.tsx": (
            "export function AppointmentPage() {\n"
            "  return fetch('/api/appointments');\n"
            "}\n"
        ),
        "frontend/login.tsx": (
            "export function LoginPage() {\n"
            "  return fetch('/api/auth/login');\n"
            "}\n"
        ),
        "frontend/styles.css": "body { margin: 0; font-family: sans-serif; }\n",
    }
    with ZipFile(buf, "w") as zf:
        for path, content in files.items():
            zf.writestr(path, content)
    return buf.getvalue()


def test_oauth_origin_mismatch_diagnostics(monkeypatch):
    from app import config

    settings = config.get_settings()
    monkeypatch.setattr(settings, "auth_github_id", "gh-client-id-demo")
    monkeypatch.setattr(settings, "auth_github_secret", "gh-secret-demo")
    monkeypatch.setattr(settings, "auth_google_id", "google-client-id-demo.apps.googleusercontent.com")
    monkeypatch.setattr(settings, "auth_google_secret", "google-secret-demo")
    monkeypatch.setattr(settings, "oauth_registered_origins", "http://localhost:3000")
    monkeypatch.setattr(settings, "public_url", "http://127.0.0.1:3100")

    res = client.get("/api/auth/status", headers={"Host": "127.0.0.1:3100"})
    assert res.status_code == 200
    body = res.json()
    assert body["public_origin"] == "http://127.0.0.1:3100"
    assert body["callback_urls"]["github"] == "http://127.0.0.1:3100/api/auth/oauth/github/callback"
    assert body["callback_urls"]["google"] == "http://127.0.0.1:3100/api/auth/oauth/google/callback"
    diag = body["oauth_diagnostics"]
    assert diag["origin_mismatch"] is True
    assert "http://localhost:3000" in diag["registered_origins"]
    # Never leak secrets
    raw = json.dumps(body)
    assert "gh-secret-demo" not in raw and "google-secret-demo" not in raw


def test_overview_tech_groups_separate_css_and_jsp():
    files = [
        ("src/main/webapp/admin/admin_catalog.jsp", "jsp", "<title>Haneul Admin</title>"),
        ("src/main/webapp/index.jsp", "jsp", "<h1>Haneul Korean - Học tiếng Hàn</h1>"),
        ("src/main/webapp/courses.jsp", "jsp", "<h2>Haneul Korean Courses</h2>"),
        ("src/main/webapp/assets/app.css", "css", "body { color: #111; }"),
        ("src/main/java/com/app/CourseServlet.java", "java", "@WebServlet(\"/courses\")\npublic class CourseServlet {}"),
        ("pom.xml", "xml", "<project><artifactId>haneul-korean</artifactId></project>"),
    ]
    res = analyze(files, [], "DoAn_Upload.zip")
    ov = res["overview"]
    assert "Admin" not in (ov.get("suggested_name") or "")
    groups = {g["id"]: g["items"] for g in ov["tech_groups"]}
    assert "framework" not in groups or "CSS" not in groups["framework"]
    assert "JSP" in groups.get("frontend", [])
    assert all(g["items"] for g in ov["tech_groups"])


def test_archie_offline_60plus_questions_and_multiturn(monkeypatch):
    from app import chat_router
    from app.llm.mock import MockLLMClient

    _, headers = _register_user("archie-suite")
    up = client.post(
        "/api/repos/upload-zip",
        files={"file": ("clinic-demo.zip", _make_sample_zip(), "application/zip")},
        data={"name": "clinic-demo"},
        headers=headers,
    )
    assert up.status_code == 200, up.text
    rid = up.json()["repository_id"]
    repo_meta = client.get(f"/api/repos/{rid}", headers=headers).json()
    sha = repo_meta["snapshot"]["commit_sha"]

    monkeypatch.setattr(chat_router, "get_llm_client", lambda: MockLLMClient())
    monkeypatch.setattr(chat_router, "get_chat_client", lambda: MockLLMClient())

    def ask(msg: str, **extra) -> dict:
        payload = {
            "message": msg,
            "project_id": rid,
            "commit_sha": sha,
            "locale": "vi",
            "stream": False,
            **extra,
        }
        r = client.post("/api/chat", headers=headers, json=payload)
        assert r.status_code == 200, f"Failed for {msg!r}: {r.text}"
        return r.json()

    # Category A: Website help
    for q in (
        "Xin chào",
        "Bạn là ai?",
        "Bạn giúp được gì?",
        "Web này dùng để làm gì?",
        "Cách sử dụng website?",
        "Làm sao tải dự án lên?",
        "Làm sao nhập GitHub?",
        "Làm sao xem mã nguồn?",
        "Làm sao xem ERD?",
        "Làm sao xuất báo cáo?",
        "Cách lưu ghi chú?",
        "Làm sao tìm một hàm?",
        "Làm sao xem hai tệp cùng lúc?",
    ):
        ans = ask(q)
        assert ans["answer"].strip(), q

    # Category B: Project summary
    for q in (
        "Dự án này làm gì?",
        "Đây là đề tài gì?",
        "Dự án dành cho ai?",
        "Có bao nhiêu chức năng?",
        "Chức năng chính là gì?",
        "Dùng công nghệ gì?",
        "Frontend sử dụng gì?",
        "Backend sử dụng gì?",
        "Dữ liệu lưu ở đâu?",
        "Có bao nhiêu bảng?",
        "Có những API nào?",
        "Kiến trúc dự án là gì?",
        "Tệp nào quan trọng nhất?",
        "Nên đọc tệp nào trước?",
        "Có bao nhiêu dòng mã?",
        "Dự án có database không?",
    ):
        ans = ask(q)
        assert ans["answer"].strip() and "Dịch vụ AI chưa khả dụng" not in ans["answer"], q

    # Category D: Selected snippet analysis
    snippet = "def book_appointment(patient_id: int, slot: str):\n    if patient_id <= 0:\n        raise ValueError('Invalid patient')\n    return {'patient_id': patient_id, 'slot': slot, 'status': 'booked'}"
    for q in (
        "Đoạn này làm gì?",
        "Hàm này có tác dụng gì?",
        "Đầu vào và đầu ra là gì?",
        "Hàm này được gọi ở đâu?",
        "Nếu sửa đoạn này thì sao?",
        "Có dấu hiệu phức tạp không?",
        "Cần kiểm thử lại gì?",
    ):
        ans = ask(
            q,
            selection={
                "path": "backend/appointments.py",
                "line_start": 3,
                "line_end": 6,
                "start_column": 0,
                "end_column": len(snippet.splitlines()[-1]),
                "selected_text": snippet,
            },
        )
        assert "book_appointment" in ans["answer"] or "patient_id" in ans["answer"], (q, ans["answer"])

    # Category E: UI Navigation commands
    nav_checks = [
        ("Mở tổng quan", "page", "overview"),
        ("Mở phân tích chức năng", "page", "features"),
        ("Mở kiến trúc", "page", "architecture"),
        ("Mở lộ trình đọc mã", "page", "reading"),
        ("Mở trình đọc mã", "page", "code"),
        ("Mở bản đồ mã nguồn", "page", "dependencies"),
        ("Mở sơ đồ ERD", "page", "erd"),
        ("Mở phân tích tác động", "page", "discovery"),
        ("Mở chất lượng mã", "page", "findings"),
        ("Mở ghi chú", "page", "handoff"),
        ("Mở xuất báo cáo", "page", "report"),
        ("Quay lại tệp trước", "page", "history_back"),
        ("Chỉ hiện backend", "page", "architecture"),
    ]
    for q, kind, target in nav_checks:
        ans = ask(q)
        act = ans.get("navigation_action") or {}
        assert act.get("kind") == kind and act.get("target") == target, (q, act)
        assert ans.get("auto_navigate") is True, q

    file_nav = ask("Mở backend/appointments.py")
    assert file_nav["navigation_action"]["kind"] == "source"
    assert file_nav["navigation_action"]["path"] == "backend/appointments.py"
    assert file_nav["auto_navigate"] is True

    # Category F: Vietnamese shorthand
    for q in (
        "web lm j",
        "du an nay la gi",
        "co bn chuc nang",
        "code dau",
        "mo sc",
        "db dau",
        "fe dau",
        "be dau",
        "sua thi s",
        "mo so do",
        "file nao qtrong",
        "xuat bc",
        "co loi j kh",
    ):
        ans = ask(q)
        assert ans["answer"].strip(), q

    # Category G: Multi-turn follow-up
    h = []
    t1 = ask("Dự án có chức năng gì?")
    assert t1["answer"].strip()
    h.extend([{"role": "user", "content": "Dự án có chức năng gì?"}, {"role": "assistant", "content": t1["answer"]}])

    t2 = ask("Mở cái thứ hai", history=h)
    assert t2["answer"].strip()
    h.extend([{"role": "user", "content": "Mở cái thứ hai"}, {"role": "assistant", "content": t2["answer"]}])

    t3 = ask("Backend của nó đâu?", history=h)
    assert t3["answer"].strip()
    h.extend([{"role": "user", "content": "Backend của nó đâu?"}, {"role": "assistant", "content": t3["answer"]}])

    t4 = ask("Cho xem cả hai", history=h)
    assert t4["navigation_action"]["kind"] == "source"
    assert t4["navigation_action"].get("compare_path")
    assert t4.get("auto_navigate") is True

    t5 = ask("Nếu sửa thì sao?", source_path=t4["navigation_action"]["path"], history=h)
    assert "tác động" in t5["answer"].lower() or "phụ thuộc" in t5["answer"].lower()
