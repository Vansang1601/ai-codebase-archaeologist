"""Extract user-facing features and their source locations from indexed files."""
import ast
import re
from pathlib import PurePosixPath
import tomllib

# Prefer named actions to raw routes. Match complete actions, never path substrings.
ACTIONS = (
    ({"register", "signup", "sign-up", "sign_up"}, "Đăng ký tài khoản", "Create an account"),
    ({"login", "signin", "sign-in", "sign_in"}, "Đăng nhập", "Sign in"),
    ({"logout", "signout", "sign-out", "sign_out"}, "Đăng xuất", "Sign out"),
    ({"search", "find"}, "Tìm kiếm", "Search"),
    ({"create", "add", "new"}, "Thêm mới", "Create"),
    ({"edit", "update"}, "Cập nhật", "Update"),
    ({"delete", "remove"}, "Xóa", "Delete"),
    ({"upload", "import"}, "Nhập dữ liệu", "Import data"),
    ({"export", "download"}, "Xuất dữ liệu", "Export data"),
)
JS_ROUTE = re.compile(r"""^\s*(?:app|router|server)\.(get|post|put|patch|delete)\(\s*["'](/[^"']*)["']""", re.M)
NEXT_PAGE = re.compile(r"(?:^|/)app/(.*?)(?:/)?page\.(?:tsx?|jsx?)$")
PY_METHODS = {"get", "post", "put", "patch", "delete", "route"}


def python_routes(content):
    try:
        tree = ast.parse(content)
    except (ValueError, SyntaxError, RecursionError):
        return
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call) or not isinstance(dec.func, ast.Attribute):
                continue
            method = dec.func.attr
            if method not in PY_METHODS or not dec.args:
                continue
            route = dec.args[0]
            if not isinstance(route, ast.Constant) or not isinstance(route.value, str) or not route.value.startswith("/"):
                continue
            methods = [method.upper()]
            if method == "route":
                methods = ["GET"]
                for kw in dec.keywords:
                    if kw.arg == "methods" and isinstance(kw.value, (ast.List, ast.Tuple)):
                        methods = [m.value.upper() for m in kw.value.elts if isinstance(m, ast.Constant) and isinstance(m.value, str)]
            for verb in methods:
                yield verb, route.value, dec.lineno, node.name


def inspect_features(files, symbols, vi):
    pages, endpoints, cards = [], {}, {}
    for f in files:
        path = PurePosixPath(f.path)
        if set(path.parts) & {"tests", "__tests__", "node_modules", "fixtures"} or path.name.startswith("test_"):
            continue
        content = f.content or ""
        page = NEXT_PAGE.search(f.path) if path.stem == "page" else None
        if page:
            segments = [s for s in page[1].split("/") if s and not s.startswith(("(", "@"))]
            route = "/" + "/".join(segments)
        elif path.suffix == ".html":
            route = "/" + f.path
        else:
            route = None
        candidates = []
        if route is not None:
            pages.append({"route": route, "file_path": f.path})
            candidates.append(("", route, 1, ""))
        if path.suffix == ".py" and "@" in content:
            candidates.extend(python_routes(content))
        elif path.suffix in {".js", ".ts", ".mjs", ".cjs"}:
            for match in JS_ROUTE.finditer(content):
                candidates.append((match[1].upper(), match[2], content.count("\n", 0, match.start(1)) + 1, ""))

        for method, route, line, handler in candidates:
            detail = f"{method} {route}" if method else ("Trang " if vi else "Page ") + route
            if method:
                endpoints.setdefault((detail, f.path), {"label": detail, "path": f.path, "line": line})
            segments = [s.lower() for s in route.strip("/").split("/") if s and not s.startswith(("{", ":", "["))]
            action = segments[-1].removesuffix(".html") if segments else ""
            handler_action = handler.lower().split("_")[0]
            rank, title = len(ACTIONS), detail
            for idx, (names, vn, en) in enumerate(ACTIONS):
                handler_match = handler.lower() in names if idx < 3 else handler_action in names
                if action in names or handler_match:
                    rank, title = idx, vn if vi else en
                    break
            # Separate resources that implement the same edit/search operation.
            resource = tuple(segments[:-1] if rank < len(ACTIONS) and action in ACTIONS[rank][0] else segments)
            if rank < 3:
                key = (rank, "account")
            elif rank < len(ACTIONS):
                key = (rank, resource)
            else:
                key = (rank, detail)
            card = {"title": title, "desc": detail if title != detail else "", "path": f.path, "line": line}
            # An actual handler is a better citation than the page entry for the same action.
            if key not in cards or method and not cards[key][1]:
                cards[key] = (card, bool(method))

    results = [v[0] for k, v in sorted(cards.items(), key=lambda pair: (pair[0][0], pair[1][0]["desc"], pair[1][0]["path"]))]
    if not results:
        paths = {f.id: f.path for f in files}
        for sym in symbols:
            if sym.file_id in paths and not sym.name.startswith("_"):
                results.append({"title": sym.name, "desc": "Thành phần mã nguồn" if vi else "Source component",
                                "path": paths[sym.file_id], "line": sym.line_start})
            if len(results) == 6:
                break
    return pages, list(endpoints.values()), results[:8]


def manifest_intro(by_path):
    for name, table in [("pyproject.toml", "project"), ("cargo.toml", "package")]:
        file = by_path.get(name)
        if file:
            try:
                meta = tomllib.loads(file.content)
            except ValueError:
                continue
            section = meta.get(table)
            description = section.get("description") if isinstance(section, dict) else None
            if isinstance(description, str) and description.strip():
                return description.strip()[:360], file.path
    return "", None


def readme_intro(content):
    """Return the first prose paragraph, skipping badges, headings and code."""
    paragraph = []
    fence = None
    for line in content.splitlines():
        line = line.strip()
        if line.startswith(("\x60\x60\x60", "~~~")):
            if paragraph:
                break
            fence = None if fence == line[:3] else line[:3]
            continue
        if fence:
            continue
        if not line or line.startswith(("#", "!", "[!", "[![", "|", ">", ".. ", "===", "---", "<img", "<a ")):
            if paragraph:
                break
            continue
        line = re.sub(r"<[^>]*>", "", line).replace("**", "").replace("__", "")
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line).replace("\x60", "").strip("* ")
        if not line or not paragraph and len(line.split()) < 4:
            continue
        paragraph.append(line)
    text = " ".join(paragraph)
    return text if len(text) <= 360 else text[:357].rsplit(" ", 1)[0] + "…"

