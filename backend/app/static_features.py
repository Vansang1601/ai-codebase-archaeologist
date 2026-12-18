"""Conservative Python & JS/TS route extraction; never executes analyzed code."""
from __future__ import annotations
import ast
import re
from pathlib import PurePosixPath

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
    if path.lower().endswith(".php"):
        return _extract_php_routes(path, content)
    if path.lower().endswith(".java"):
        return _extract_java_routes(path, content)
    if path.lower().endswith(".cs"):
        return _extract_csharp_routes(path, content)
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

    helpers = {node.name: node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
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
                    "template_references": _template_references(node, helpers),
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


_PHP_LARAVEL_ROUTE_RE = re.compile(
    r"Route::(get|post|put|patch|delete|any)\(\s*['\"]([^'\"]+)['\"]",
    re.IGNORECASE,
)
_PHP_METHOD_RE = re.compile(r"(?m)^\s*public\s+function\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_PHP_VIEW_REF_RE = re.compile(r"\b(?:require_once|require|include_once|include|view)\s*\(?\s*['\"]([^'\"]+\.(?:php|html|blade\.php))['\"]", re.I)


def _extract_php_routes(path: str, content: str) -> list[dict]:
    routes: list[dict] = []
    norm = path.replace("\\", "/")
    low = norm.lower()
    base = low.rsplit("/", 1)[-1]
    lines = content.splitlines()
    total_lines = max(1, len(lines))

    # 1. Laravel-style Route::get/post(...)
    for m in _PHP_LARAVEL_ROUTE_RE.finditer(content):
        ln = content[: m.start()].count("\n") + 1
        verb = m.group(1).upper()
        routes.append({
            "path": path,
            "route": m.group(2) if m.group(2).startswith("/") else "/" + m.group(2),
            "methods": ["GET", "POST"] if verb == "ANY" else [verb],
            "handler": f"laravel_{m.group(1).lower()}",
            "line_start": ln,
            "line_end": ln,
            "handler_line_start": ln,
            "handler_line_end": min(total_lines, ln + 2),
            "evidence_type": "static_php_route",
        })
    if routes:
        return routes

    # 2. PHP MVC Controller public actions (*Controller.php)
    if "controller" in low and not base.startswith("_"):
        stem = re.sub(r"controller\.php$", "", norm.rsplit("/", 1)[-1], flags=re.I) or "main"
        slug = re.sub(r"(?<!^)(?=[A-Z])", "-", stem).lower()
        t_refs = [
            {"name": m.group(1), "line": content[: m.start()].count("\n") + 1, "kind": "include"}
            for m in _PHP_VIEW_REF_RE.finditer(content)
        ]
        for m in _PHP_METHOD_RE.finditer(content):
            fn = m.group(1)
            if fn.startswith("__") or fn.lower() in {"construct", "destruct", "middleware", "authorize"}:
                continue
            ln = content[: m.start()].count("\n") + 1
            fn_low = fn.lower()
            body_slice = "\n".join(lines[ln - 1:min(total_lines, ln + 20)]).lower()
            is_write = (
                any(fn_low.startswith(p) for p in ("store", "create", "save", "add", "update", "delete", "remove", "destroy", "submit", "checkout", "login", "register", "post", "place", "pay", "buy", "book", "cancel", "enroll", "send"))
                or any(sig in body_slice for sig in ("insert into", "update ", "delete from", "$_post"))
            )
            method = "POST" if is_write else "GET"
            routes.append({
                "path": path,
                "route": f"/{slug}/{fn}" if fn_low != "index" else f"/{slug}",
                "methods": [method],
                "handler": fn,
                "line_start": ln,
                "line_end": min(total_lines, ln + 15),
                "handler_line_start": ln,
                "handler_line_end": min(total_lines, ln + 15),
                "evidence_type": "static_php_controller",
                "template_references": t_refs[:4],
            })
        return routes[:12]

    # 3. Direct PHP web entrypoints (e.g., admin/login.php, auth/login.php, checkout.php, api/*.php)
    if (
        not base.startswith("_")
        and not any(seg in low.split("/") for seg in ("models", "model", "config", "configs", "database", "migrations", "vendor", "includes", "partials", "components", "helpers", "utils", "libs"))
        and ("$_post" in content.lower() or "$_get" in content.lower() or "$_request" in content.lower() or "/api/" in f"/{low}" or "/admin/" in f"/{low}" or "/auth/" in f"/{low}")
    ):
        methods = []
        if "$_post" in content.lower():
            methods.append("POST")
        if "$_get" in content.lower() or not methods:
            methods.append("GET")
        t_refs = [
            {"name": m.group(1), "line": content[: m.start()].count("\n") + 1, "kind": "include"}
            for m in _PHP_VIEW_REF_RE.finditer(content)
        ]
        routes.append({
            "path": path,
            "route": "/" + norm,
            "methods": methods,
            "handler": norm.rsplit("/", 1)[-1],
            "line_start": 1,
            "line_end": min(total_lines, 30),
            "handler_line_start": 1,
            "handler_line_end": min(total_lines, 30),
            "evidence_type": "static_php_page",
            "template_references": t_refs[:4],
        })
    return routes


_JAVA_WEBSERVLET_RE = re.compile(r"@WebServlet\s*\(([^)]*)\)", re.S)
_JAVA_SPRING_MAP_RE = re.compile(r"@(GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping)\s*\(([^)]*)\)", re.S)
_JAVA_CLASS_RE = re.compile(r"\bclass\s+([A-Za-z_][A-Za-z0-9_]*)")
_JAVA_JSP_REF_RE = re.compile(r"""(?:getRequestDispatcher|sendRedirect|forward)\s*\(\s*(?:[^)"']*\+\s*)?["']([^"']+\.(?:jsp|html))["']""", re.I)
_JAVA_METHOD_DEF_RE = re.compile(r"(?m)^\s*(?:public|protected)\s+[\w<>\[\], ?]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(")


def _extract_java_routes(path: str, content: str) -> list[dict]:
    routes: list[dict] = []
    low = path.replace("\\", "/").lower()
    if any(seg in low.split("/") for seg in ("config", "security", "filter", "model", "entity", "dto", "dao", "test", "tests")):
        return []
    lines = content.splitlines()
    total_lines = max(1, len(lines))
    cls_m = _JAVA_CLASS_RE.search(content)
    cls_name = cls_m.group(1) if cls_m else PurePosixPath(path).stem

    t_refs = [
        {"name": m.group(1).lstrip("/"), "line": content[: m.start()].count("\n") + 1, "kind": "jsp_forward"}
        for m in _JAVA_JSP_REF_RE.finditer(content)
    ]

    # 1. @WebServlet(...)
    ws = _JAVA_WEBSERVLET_RE.search(content)
    if ws:
        ln = content[: ws.start()].count("\n") + 1
        urls = re.findall(r'"(/[^"]*)"', ws.group(1))
        methods = []
        if re.search(r"\bvoid\s+doGet\s*\(", content):
            methods.append("GET")
        if re.search(r"\bvoid\s+doPost\s*\(", content):
            methods.append("POST")
        if re.search(r"\bvoid\s+doPut\s*\(", content):
            methods.append("PUT")
        if re.search(r"\bvoid\s+doDelete\s*\(", content):
            methods.append("DELETE")
        if not methods:
            methods = ["GET"]
        for u in dict.fromkeys(urls[:4]):
            routes.append({
                "path": path,
                "route": u,
                "methods": methods,
                "handler": cls_name,
                "line_start": ln,
                "line_end": min(total_lines, ln + 25),
                "handler_line_start": ln,
                "handler_line_end": min(total_lines, ln + 25),
                "evidence_type": "static_java_servlet",
                "template_references": t_refs[:4],
            })
        if routes:
            return routes

    # 2. Spring @GetMapping / @PostMapping / @RequestMapping
    class_prefix = ""
    if cls_m:
        before_cls = content[: cls_m.start()]
        cm = re.search(r'@RequestMapping\s*\([^)]*"(/[^"]*)"', before_cls, re.S)
        if cm:
            class_prefix = cm.group(1).rstrip("/")
    for m in _JAVA_SPRING_MAP_RE.finditer(content):
        if cls_m and m.start() < cls_m.start():
            continue
        ann = m.group(1)
        args = m.group(2)
        ln = content[: m.start()].count("\n") + 1
        sub_m = re.search(r'"([^"]*)"', args)
        sub = sub_m.group(1) if sub_m else ""
        full = (class_prefix + ("/" + sub.lstrip("/") if sub else "")) or "/"
        verb = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "DeleteMapping": "DELETE", "PatchMapping": "PATCH"}.get(ann, "GET")
        if ann == "RequestMapping" and "POST" in args.upper():
            verb = "POST"
        after = content[m.end(): m.end() + 260]
        fn_m = _JAVA_METHOD_DEF_RE.search(after)
        handler = fn_m.group(1) if fn_m else cls_name
        routes.append({
            "path": path,
            "route": full,
            "methods": [verb],
            "handler": handler,
            "line_start": ln,
            "line_end": min(total_lines, ln + 15),
            "handler_line_start": ln,
            "handler_line_end": min(total_lines, ln + 15),
            "evidence_type": "static_spring_route",
            "template_references": t_refs[:4],
        })
    if routes:
        return routes[:12]

    # 3. Servlet subclass mapped via web.xml (extends HttpServlet without @WebServlet)
    if re.search(r"\bextends\s+HttpServlet\b", content):
        slug = re.sub(r"servlet$", "", cls_name, flags=re.I)
        slug = "/" + re.sub(r"(?<!^)(?=[A-Z])", "-", slug).lower().strip("-")
        methods = []
        if re.search(r"\bvoid\s+doGet\s*\(", content):
            methods.append("GET")
        if re.search(r"\bvoid\s+doPost\s*\(", content):
            methods.append("POST")
        if not methods:
            methods = ["GET"]
        ln = content[: cls_m.start()].count("\n") + 1 if cls_m else 1
        routes.append({
            "path": path,
            "route": slug,
            "methods": methods,
            "handler": cls_name,
            "line_start": ln,
            "line_end": min(total_lines, ln + 25),
            "handler_line_start": ln,
            "handler_line_end": min(total_lines, ln + 25),
            "evidence_type": "static_java_servlet",
            "template_references": t_refs[:4],
        })
    return routes


_CS_ATTR_ROUTE_RE = re.compile(r'\[(HttpGet|HttpPost|HttpPut|HttpDelete|HttpPatch|Route)\(\s*"([^"]+)"\s*\)\]')


def _extract_csharp_routes(path: str, content: str) -> list[dict]:
    routes: list[dict] = []
    lines = content.splitlines()
    total_lines = max(1, len(lines))
    for m in _CS_ATTR_ROUTE_RE.finditer(content):
        ln = content[: m.start()].count("\n") + 1
        verb = "GET" if m.group(1) == "Route" else m.group(1).replace("Http", "").upper()
        route_val = m.group(2) if m.group(2).startswith("/") else "/" + m.group(2)
        fn_m = re.search(r"(?:public|private)\s+(?:async\s+)?[\w<>\[\], ?]+\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", content[m.end(): m.end() + 260])
        routes.append({
            "path": path,
            "route": route_val,
            "methods": [verb],
            "handler": fn_m.group(1) if fn_m else PurePosixPath(path).stem,
            "line_start": ln,
            "line_end": min(total_lines, ln + 15),
            "handler_line_start": ln,
            "handler_line_end": min(total_lines, ln + 15),
            "evidence_type": "static_aspnet_route",
        })
    return routes[:12]


_VIEW_SUFFIXES = (".html", ".htm", ".jinja", ".jinja2", ".j2", ".cshtml", ".razor", ".jsp", ".blade.php", ".vue", ".svelte")
_RENDERERS = {"render", "render_template", "TemplateResponse"}


def _template_references(node, helpers) -> list[dict]:
    references = []
    for call in ast.walk(node):
        if not isinstance(call, ast.Call):
            continue
        name = call.func.id if isinstance(call.func, ast.Name) else getattr(call.func, "attr", "")
        helper = helpers.get(name) if isinstance(call.func, ast.Name) else None
        if name not in _RENDERERS and helper is None:
            continue
        values = [*call.args, *(keyword.value for keyword in call.keywords)]
        for value in values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str) and value.value.lower().endswith(_VIEW_SUFFIXES):
                references.append({"name": value.value, "line": call.lineno,
                                   "kind": "render_call" if name in _RENDERERS else "local_call"})
    return references


def build_view_inventory(paths, routes) -> list[dict]:
    """Keep one row per physical file and link only unambiguous template references."""
    views = {
        path: {"path": path, "handlers": []}
        for path in sorted(paths)
        if path.lower().endswith(_VIEW_SUFFIXES)
        or (PurePosixPath(path).name in {"page.tsx", "page.jsx", "page.ts", "page.js"}
            and "app" in PurePosixPath(path).parts[:-1])
    }
    for route in routes:
        directory = PurePosixPath(route["path"]).parent
        linked = set()
        for ref in route.get("template_references", []):
            name = PurePosixPath(ref["name"])
            if name.is_absolute() or ".." in name.parts:
                continue
            candidates = {name.as_posix(), (directory / name).as_posix(), (directory / "templates" / name).as_posix(),
                          (PurePosixPath("templates") / name).as_posix()}
            matches = candidates.intersection(views)
            if not matches:
                tail = "/" + name.as_posix().lstrip("/").lower()
                suffix_hits = [vp for vp in views if ("/" + vp.lower()).endswith(tail)]
                if len(suffix_hits) == 1:
                    matches = {suffix_hits[0]}
            if len(matches) != 1:
                continue
            path = matches.pop()
            if path in linked:
                continue
            linked.add(path)
            views[path]["handlers"].append({
                "path": route["path"], "route": route["route"], "methods": route["methods"],
                "symbol": route["handler"], "line_start": route["handler_line_start"],
                "line_end": route["handler_line_end"], "reference_line": ref["line"], "kind": ref["kind"],
            })
    return list(views.values())


def summarize_read_routes(file_rows, *, vi: bool):
    """Summarize what the indexed routes expose when only read methods are present."""
    rows = dict(file_rows)
    routes = [route for path, content in rows.items() for route in extract_routes(path, content)]
    if not routes or any(not route["methods"] or set(route["methods"]) - {"GET", "HEAD", "OPTIONS"} for route in routes):
        return None
    views = build_view_inventory(rows, routes)
    linked = [view for view in views if view["handlers"]]
    entries = []
    for view in linked:
        content = rows[view["path"]]
        heading = re.search(r"<(?:h1|title)\b[^>]*>(.*?)</(?:h1|title)>", content, re.I | re.S)
        text = re.sub(r"<[^>]+>", "", heading.group(1)).strip()[:100] if heading else ""
        handler = view["handlers"][0]
        entries.append({
            "id": view["path"], "title": text or handler["route"], "count": 2,
            "desc": "Đọc dữ liệu qua tuyến " + handler["route"] if vi else "Read through route " + handler["route"],
            "files": [view["path"], handler["path"]], "evidence": "static_route"
        })
    route_names = ", ".join(dict.fromkeys(route["route"] for route in routes[:8]))
    title_names = ", ".join(entry["title"] for entry in entries[:5])
    if linked:
        purpose = f"Ứng dụng web cung cấp các màn hình tra cứu qua {len(routes)} tuyến đọc đã phát hiện" if vi else f"The web application exposes lookup screens through {len(routes)} detected read routes"
        if title_names:
            purpose += (f", gồm {title_names}" if vi else f", including {title_names}")
    else:
        purpose = f"Dịch vụ cung cấp các tuyến đọc {route_names}" if vi else f"The service exposes read routes {route_names}"
    scope = "Phạm vi xác minh là khai báo tuyến trong mã đã đọc." if vi else "The evidence covers route declarations in the indexed source."
    return purpose + ". " + scope, entries, routes[0]["path"]
