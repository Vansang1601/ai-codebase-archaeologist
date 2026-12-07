from app.intelligence import detect_query_intent, rank_candidates, Candidate
from app.static_features import extract_routes
from app.website_agent import validate_action
from test_auth import client, _make_user, _auth_header


def test_intent_detection_and_reranking():
    assert detect_query_intent("Who changed app.py in the last commit?") == "history"
    assert detect_query_intent("What files are impacted if I edit auth.py?") == "impact"
    assert detect_query_intent("Where is the /api/login route handler?") == "feature"
    assert detect_query_intent("How does hash_vector normalize scores?") == "technical"

    docs = [
        Candidate("1", "a.py", "helper", "def helper(): return 1", 0.1),
        Candidate("2", "routes.py", "login_route", "@app.post('/api/login')\ndef login_route(): pass", 0.1),
    ]
    ranked = rank_candidates("Where is the /api/login route?", docs, top_k=2, mode="hybrid")
    assert ranked and ranked[0].id == "2"


def test_static_features_python_and_js():
    py_code = "@router.get('/items')\nasync def list_items():\n    return []\n"
    py_routes = extract_routes("app/main.py", py_code)
    assert len(py_routes) == 1 and py_routes[0]["route"] == "/items"

    ts_code = "export async function GET(req: Request) { return Response.json({}); }\n"
    ts_routes = extract_routes("frontend/app/api/health/route.ts", ts_code)
    assert len(ts_routes) == 1 and ts_routes[0]["methods"] == ["GET"]


def test_website_agent_allowlist():
    assert validate_action("https://evil.com", True, True) is None
    assert validate_action("research", False, False) == "login"
    assert validate_action("report", False, True) == "home"
    assert validate_action("report", True, True) == "report"


def test_research_split_preview_endpoint():
    u = _make_user("res@example.com")
    rows = []
    for repo in ("https://github.com/pallets/flask.git", "https://github.com/pallets/click.git"):
        for i in range(3):
            code = {"path": f"src/f{i}.py", "line_start": 1, "line_end": 2, "content": f"def fn_{repo[-6:-4]}_{i}():\n    return {i}"}
            doc = {"path": "README.md", "line_start": 1, "line_end": 1, "content": "Project docs"}
            rows.append({
                "id": f"{repo[-6:-4]}-{i}",
                "repository": repo,
                "project_name": repo,
                "commit_sha": "a" * 40,
                "group": code["path"],
                "input": {"source_code": code, "description": doc},
                "evidence": [code, doc],
                "license": "BSD-3-Clause",
                "reviewed": True,
                "answer": "Explained using [E1].",
            })
    resp = client.post("/api/research/split-preview", json={"rows": rows}, headers=_auth_header(u["access_token"]))
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["splits"]["train"]) + len(body["splits"]["validation"]) + len(body["splits"]["test"]) == 6
