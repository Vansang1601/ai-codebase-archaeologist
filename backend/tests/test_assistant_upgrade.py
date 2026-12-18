from app.database import Base, engine
from app.website_agent import route_question
from app.intent_model import predict
import pytest
import json
import zipfile
import io
from test_auth import client, _make_user, _auth_header


@pytest.mark.parametrize("text,target", [
    ("dẫn tôi tới trang hướng dẫn", "guide"),
    ("tôi không thấy đoạn mã nguồn ở đâu", "code"),
    ("cho mình xem mã nguồn", "code"), ("mở mã nguồn", "code"),
    ("tui kh thấy mã nguồn", "code"), ("go to user guide", "guide"),
    ("mở mục xuất báo cáo", "report"), ("mở sơ đồ dữ liệu", "erd"),
    ("mở tổng quan dự án", "overview"), ("mở hướng dẫn sử dụng", "guide"),
    ("show me source code", "code"), ("mã nguồn ở đâu?", "code")
])
def test_direct_command(text, target):
    nav = route_question(text, "auto", True, True)
    assert nav and nav["auto_navigate"] and nav["action"] == target


@pytest.mark.parametrize("text", [
    "Đừng mở mã nguồn", "Mở hướng dẫn và mã nguồn", "giải thích mã nguồn",
    "mã nguồn hàm login ở đâu", "Hướng dẫn viết code", "Giải thích lệnh mở trang hướng dẫn",
    "mở https://abc.invalid", "Mở mã nguồn rồi xóa nó", "Mở thư viện hoặc hướng dẫn",
    "mở hướng dẫn sử dụng API", "where is my login function", "Đừng dẫn tôi tới trang hướng dẫn",
    "tại sao không thấy mã nguồn", "ví dụ mở hướng dẫn", "Open source code or user guide"
])
def test_non_commands(text):
    nav = route_question(text, "auto", True, True)
    assert not nav or not nav["auto_navigate"]


def test_restrictions():
    assert route_question("Mở mã nguồn", "repo", True, True) is None
    assert not route_question("Mở thư viện", "auto", False, False)["auto_navigate"]
    for signed in (True, False):
        nav = route_question("Mở mã nguồn", "auto", False, signed)
        assert not nav["auto_navigate"] and nav["action"] == ("library" if signed else "home")
    assert predict("tối ưu đoạn code này")[0] == "optimize"


def test_assistant_end_to_end(monkeypatch):
    Base.metadata.create_all(bind=engine)
    headers = _auth_header(_make_user("archie@example.com")["access_token"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("app/total.py", "# outside\ndef total(qty, price):\n    return qty * price\n# excluded\n")
        for path in ("app/a.py", "demo/a.py"):
            z.writestr(path, 'print(1)\n')
        z.writestr("app/long.py", "a = '" + "a"*1400 + "'\nprint(a)\n")
    upload = client.post("/api/repos/upload-zip", headers=headers,
                         files={"file": ("demo.zip", buf.getvalue(), "application/zip")},data={"name":"demo"})
    assert upload.status_code == 200, upload.text
    repo_id = upload.json()["repository_id"]

    def ask(message, stream=False, **opt):
        return client.post("/api/chat", headers=headers,
            json=dict(project_id=repo_id, message=message, stream=stream, **opt))

    selection = dict(path="app/total.py", line_start=2, line_end=3)
    events = ask("dẫn tôi tới trang hướng dẫn", True, selection=selection)
    assert events.status_code == 200
    result = json.loads(events.text.split("event: done")[-1].split("data: ")[1])
    assert result["navigation_action"]["target"] == "guide" and result["auto_navigate"]
    assert ask("tôi không thấy đoạn mã nguồn ở đâu").json()["navigation_action"]["target"] == "code"
    assert ask("Mở a.py").json()["navigation_action"] is None
    assert ask("Mở total.py:99").json()["navigation_action"] is None
    result = ask("Mở total.py:2-3").json()
    assert result["navigation_action"]["path"] == "app/total.py" and result["auto_navigate"]
    assert result["navigation_action"]["line_start"] == 2
    assert ask("giải thích", selection={**selection, "line_end": 1}).status_code == 422
    captured = []
    class Capture:
        def chat(self, messages, **kwargs):
            captured.append(messages[-1]["content"])
            return "Hàm total trả về tích qty * price [E1]."
    monkeypatch.setattr("app.chat_router.get_llm_client", Capture)
    piece = ask("Giải thích đoạn mã này", selection=selection).json()
    assert piece["intent"] == "project" and piece["evidence"][0]["line_start"] == 2
    assert not piece["partial_selection"]
    assert "return qty * price" in captured[-1] and "outside" not in captured[-1] and "excluded" not in captured[-1]
    piece = ask("Giải thích", selection=dict(path="app/long.py", line_start=1, line_end=2)).json()
    assert piece["partial_selection"] and piece["evidence"][0]["line_end"] == 1
    piece = ask("Giải thích đoạn code sau\n\x60\x60\x60py\nprint('mở hướng dẫn')\n\x60\x60\x60").json()
    assert not piece.get("navigation_action") and "mở hướng dẫn" in captured[-1]
