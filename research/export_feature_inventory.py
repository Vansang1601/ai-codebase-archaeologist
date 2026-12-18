"""Inventory declared Next.js routes and FastAPI endpoints without importing the app."""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def inventory():
    web = ROOT / "frontend/app"
    routes = []
    for path in sorted(web.rglob("*.tsx")):
        if path.name == "page.tsx":
            parts = path.parent.relative_to(web).parts
            routes.append({"route": "/" + "/".join(p for p in parts if not p.startswith("(")),
                           "path": path.relative_to(ROOT).as_posix()})
    endpoints = []
    for path in sorted((ROOT / "backend/app").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for dec in node.decorator_list:
                if (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute)
                        and dec.func.attr in {"get", "post", "put", "patch", "delete", "websocket", "head", "options"}
                        and dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str)):
                    endpoints.append({"method": dec.func.attr.upper(), "declared_path": dec.args[0].value,
                                      "handler": node.name, "path": path.relative_to(ROOT).as_posix(),
                                      "line": dec.lineno})
    components = [path.relative_to(ROOT).as_posix() for path in sorted((web / "components").rglob("*.tsx"))]
    migrations = [path.relative_to(ROOT).as_posix()
                  for path in sorted((ROOT / "backend/migrations").glob("*.sql"))]
    worker = []
    for path in sorted((ROOT / "parser-worker/worker").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and not node.name.startswith("_"):
                worker.append({"symbol": node.name, "path": path.relative_to(ROOT).as_posix(), "line": node.lineno})
    return {"next_pages": routes, "fastapi_declarations": endpoints, "components": components,
            "database_migrations": migrations, "worker_public_functions": worker}


if __name__ == "__main__":
    report = inventory()
    (ROOT / "research/FEATURE_INVENTORY_FINAL.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print({key: len(rows) for key, rows in report.items()})
