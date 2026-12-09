"""Conservative Python & JS/TS route extraction; never executes analyzed code."""
from __future__ import annotations
import ast
import re

HTTP = {"get", "post", "put", "patch", "delete", "head", "options", "trace", "websocket"}
_JS_ROUTE_RE = re.compile(
    r"\b(?:app|router|fastify)\.(get|post|put|patch|delete)\(\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)


def extract_routes(path: str, content: str) -> list[dict]:
    if path.endswith(".py"):
        return _extract_python_routes(path, content)
    if path.endswith((".ts", ".tsx", ".js", ".jsx")):
        return _extract_js_routes(path, content)
    return []


def _extract_python_routes(path: str, content: str) -> list[dict]:
    try:
        tree = ast.parse(content)
    except (SyntaxError, ValueError, RecursionError):
        return []

    # Detect router = APIRouter(prefix="/api/auth") or bp = Blueprint(..., url_prefix="/api")
    prefixes: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            val = node.value
            if isinstance(val, ast.Call):
                fn_name = val.func.id if isinstance(val.func, ast.Name) else (val.func.attr if isinstance(val.func, ast.Attribute) else "")
                if fn_name in ("APIRouter", "Blueprint"):
                    for kw in val.keywords:
                        if kw.arg in ("prefix", "url_prefix") and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                            prefixes[node.targets[0].id] = kw.value.value

    routes = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                continue
            action = dec.func.attr.lower()
            owner = dec.func.value
            if not isinstance(owner, ast.Name):
                continue
            if owner.id.lower() not in {"app", "router", "bp", "blueprint", "api", "application"} and owner.id not in prefixes:
                continue
            if action not in HTTP | {"route", "api_route"} or not dec.args:
                continue
            arg = dec.args[0]
            if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str) or not arg.value.startswith("/"):
                continue
            prefix = prefixes.get(owner.id, "").rstrip("/")
            sub_route = arg.value
            full_route = f"{prefix}{sub_route}" if prefix else sub_route
            methods = [action.upper()] if action in HTTP else []
            for kw in dec.keywords:
                if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                    methods = [
                        e.value.upper()
                        for e in kw.value.elts
                        if isinstance(e, ast.Constant) and isinstance(e.value, str) and e.value.lower() in HTTP
                    ]
            routes.append(
                {
                    "path": path,
                    "route": full_route,
                    "raw_route": sub_route,
                    "methods": methods,
                    "handler": node.name,
                    "line_start": dec.lineno,
                    "line_end": max(dec.lineno, node.lineno),
                    "handler_line_start": node.lineno,
                    "handler_line_end": node.end_lineno or node.lineno,
                    "evidence_type": "static_decorator_candidate",
                }
            )
    return sorted(routes, key=lambda r: (r["line_start"], r["route"]))


def _extract_js_routes(path: str, content: str) -> list[dict]:
    routes = []
    norm = path.replace("\\", "/")
    # Next.js App Router API route.ts
    if norm.endswith(("route.ts", "route.js")) and "/app/" in ("/" + norm):
        route_path = "/" + re.sub(r"^(?:frontend/)?(?:src/)?app/", "", norm)
        route_path = re.sub(r"/?route\.(ts|js)$", "", route_path) or "/"
        methods = [m.group(1) for m in re.finditer(r"export\s+(?:async\s+)?function\s+(GET|POST|PUT|PATCH|DELETE)\b", content)]
        if methods:
            routes.append(
                {
                    "path": path,
                    "route": route_path,
                    "methods": methods,
                    "handler": f"NextRoute({','.join(methods)})",
                    "line_start": 1,
                    "line_end": min(20, max(1, len(content.splitlines()))),
                    "handler_line_start": 1,
                    "handler_line_end": min(20, max(1, len(content.splitlines()))),
                    "evidence_type": "static_nextjs_route",
                }
            )
    for m in _JS_ROUTE_RE.finditer(content):
        line_no = content[: m.start()].count("\n") + 1
        routes.append(
            {
                "path": path,
                "route": m.group(2),
                "methods": [m.group(1).upper()],
                "handler": f"{m.group(1).lower()}_handler",
                "line_start": line_no,
                "line_end": line_no,
                "handler_line_start": line_no,
                "handler_line_end": line_no,
                "evidence_type": "static_express_candidate",
            }
        )
    return sorted(routes, key=lambda r: (r["line_start"], r["route"]))
