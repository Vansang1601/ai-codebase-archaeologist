from types import SimpleNamespace

from app.project_overview import inspect_features, readme_intro


def test_localized_features_use_handler_line_and_deduplicate_login_page():
    files = [
        SimpleNamespace(path="frontend/app/login/page.tsx", content="", id="ui"),
        SimpleNamespace(path="api.py", id="api", content=(
            '# @router.get("/example")\n\n@router.post("/auth/login")\n'
            'def login(): pass\n\n@api.get("/search")\ndef search(): pass\n'
        )),
    ]
    for vi, titles in [(True, ["Đăng nhập", "Tìm kiếm"]), (False, ["Sign in", "Search"])]:
        pages, endpoints, features = inspect_features(files, [], vi)
        assert [page["route"] for page in pages] == ["/login"]
        assert [(ep["label"], ep["line"]) for ep in endpoints] == [("POST /auth/login", 3), ("GET /search", 6)]
        assert [card["title"] for card in features] == titles
        assert [(card["path"], card["line"]) for card in features] == [("api.py", 3), ("api.py", 6)]


def test_library_without_routes_links_its_own_symbol():
    file = SimpleNamespace(path="src/cli.py", content="def render(): pass", id="lib")
    symbol = SimpleNamespace(file_id="lib", name="render", line_start=1)
    assert inspect_features([file], [symbol], False)[2] == [
        {"title": "render", "desc": "Source component", "path": "src/cli.py", "line": 1}
    ]


def test_readme_intro_skips_badges_and_stops_before_installation():
    assert readme_intro("# Library\n\n[![CI](badge)](ci)\n\nSearch **local files** by name.\n\n## Install\n pip install thing") == "Search local files by name."

