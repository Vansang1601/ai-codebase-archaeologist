"""Pure source analysis shared by the archive endpoint and the indexing worker."""
from __future__ import annotations
import re
import posixpath
from collections import defaultdict
from .static_features import extract_routes, build_view_inventory
import ast

_FE_FETCH_RE = re.compile(r"""\bfetch\(\s*(?:`[^`]*?`|\$\{[^}]+\}|)['"]?((?:https?:\/\/[^'"`\s]+)?\/[A-Za-z0-9_.\-/:${}?=&%]+)""", re.IGNORECASE)
_FE_TEMPLATE_FETCH_RE = re.compile(r"""\bfetch\(\s*`[^`]*?(\/[A-Za-z0-9_.\-/:${}?=&%]+)`""")
_FE_REQUEST_RE = re.compile(r"""\b(?:request|apiClient|http)\s*(?:<[^>]*>)?\(\s*[`'"](\/[A-Za-z0-9_.\-/:${}?=&%]+)[`'"]""")
_FE_AXIOS_RE = re.compile(r"""\baxios\.(get|post|put|patch|delete)\(\s*[`'"](\/[A-Za-z0-9_.\-/:${}?=&%]+)[`'"]""", re.IGNORECASE)
_FE_METHOD_NEAR_RE = re.compile(r"""method\s*:\s*['"](GET|POST|PUT|PATCH|DELETE)['"]""", re.IGNORECASE)
_HTML_TITLE_RE = re.compile(r"<(?:h1|h2|title)\b[^>]*>(.*?)</(?:h1|h2|title)>", re.I | re.S)
_TEMPLATE_OUT_RE = re.compile(r"(\{\{|[%<]=\s*|\{%\s*for\b|\bv-for\b|\.map\s*\()")


def _extract_view_title(content: str) -> str:
    for tag in ("h1", "h2", "title"):
        m = re.search(rf"<{tag}\b[^>]*>(.*?)</{tag}>", content or "", re.I | re.S)
        if not m:
            continue
        cleaned = re.sub(r"<[^>]+>|\{\{[^}]*\}\}|\{%[^%]*%\}", " ", m.group(1))
        cleaned = " ".join(cleaned.split()).strip()
        if 2 <= len(cleaned) <= 90:
            return cleaned
    return ""

_DB_SELECT_RE = re.compile(r"""\bselect\(\s*([A-Z][A-Za-z0-9_]+)""")
_DB_SESSION_RE = re.compile(r"""\bdb\.(?:get|query)\(\s*([A-Z][A-Za-z0-9_]+)""")
_DB_PRISMA_RE = re.compile(r"""\bprisma\.([A-Za-z_][A-Za-z0-9_]*)\.""")
_DB_SQL_RE = re.compile(r"""\b(?:FROM|JOIN|INTO|UPDATE)\s+([a-zA-Z_][a-zA-Z0-9_]*)""", re.I)


def _normalize_api_path(raw: str) -> str:
    p = (raw or "").strip()
    if "://" in p:
        idx = p.find("/api/")
        p = p[idx:] if idx >= 0 else p
    p = p.split("?", 1)[0].split("#", 1)[0]
    # Normalize template interpolations ${...}, FastAPI {id}, Flask <id>, Express :id, Next [id]
    p = re.sub(r"\$\{[^}]+\}", "{param}", p)
    p = re.sub(r"\{[^}]+\}", "{param}", p)
    p = re.sub(r"<[^>:]+(?::[^>]+)?>", "{param}", p)
    p = re.sub(r"/:[A-Za-z_][A-Za-z0-9_]*", "/{param}", p)
    p = re.sub(r"/\[[^\]]+\]", "/{param}", p)
    return "/" + p.strip("/")


def java_imports(sources):
    """Resolve declared classes only, including actually referenced wildcard imports."""
    classes = defaultdict(list)
    java = {}
    for path, text in sources.items():
        if not path.endswith(".java"):
            continue
        clean = re.sub(r"""//[^\n]*|/\*[\s\S]*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'""",
                       lambda m: "\n"*m[0].count("\n"), text)
        java[path] = clean
        package = re.search(r"\bpackage\s+([\w.]+)\s*;", clean)
        declared = re.search(r"\b(?:class|enum|record|interface)\s+(\w+)", clean)
        if package and declared:
            classes[package[1]+"."+declared[1]].append(path)
    for path, clean in java.items():
        declarations = list(re.finditer(r"\bimport\s+([\w.]+)\.(\*|\w+)\s*;",clean))
        used = set(re.findall(r"\b[A-Z]\w*\b",clean[declarations[-1].end():])) if declarations else set()
        explicit = {m[2] for m in declarations if m[2]!="*"}
        candidates = defaultdict(list)
        for m in declarations:
            for name in sorted(used-explicit) if m[2]=="*" else [m[2]]:
                for target in classes.get(m[1]+"."+name,()):
                    if target!=path:
                        candidates[name].append((target,clean.count("\n",0,m.start())+1))
        for hits in candidates.values():
            if len(hits)==1:
                yield path, *hits[0]


def extract_e2e_flows(
    files: list[tuple[str, str, str]],
    deps: list[tuple[str, str]],
    commit_sha: str,
) -> dict:
    """Link Frontend API calls -> Backend route handlers -> Database models/tables."""
    file_map = {p: c for p, _, c in files}
    adj: dict[str, list[str]] = defaultdict(list)
    for src, dst in deps:
        adj[src].append(dst)

    # 1. Extract all backend HTTP routes
    backend_routes: list[dict] = []
    for path, lang, content in files:
        if lang not in ("python", "typescript", "javascript", "php", "java", "csharp"):
            continue
        for r in extract_routes(path, content):
            norm_route = _normalize_api_path(r["route"])
            backend_routes.append({**r, "norm_route": norm_route})
    backend_norm_routes = {r["norm_route"] for r in backend_routes}

    # 2. Extract frontend HTTP callers (/api/* or any path matching a detected backend route)
    frontend_calls: list[dict] = []
    for path, lang, content in files:
        norm_p = path.replace("\\", "/").lower()
        if not norm_p.endswith((".ts", ".tsx", ".js", ".jsx", ".vue")):
            continue
        if norm_p.endswith("route.ts") or norm_p.endswith("route.js"):
            continue
        if any(seg in norm_p.split("/") for seg in ("test", "tests", "__tests__")):
            continue

        seen_call: set[tuple[int, str]] = set()
        lines = content.splitlines()

        def _add_fe_call(line_no: int, raw_url: str, method: str) -> None:
            norm_u = _normalize_api_path(raw_url)
            if not (norm_u.startswith("/api/") or norm_u in backend_norm_routes):
                return
            key = (line_no, norm_u)
            if key in seen_call:
                return
            seen_call.add(key)
            snippet = lines[line_no - 1].strip()[:180] if 1 <= line_no <= len(lines) else ""
            frontend_calls.append({
                "path": path,
                "line_start": line_no,
                "line_end": min(len(lines), line_no + 2),
                "norm_route": norm_u,
                "raw_route": raw_url.split("?", 1)[0],
                "method": method.upper() if method else "",
                "snippet": snippet,
            })

        for pat, explicit_method in (
            (_FE_AXIOS_RE, True),
            (_FE_REQUEST_RE, False),
            (_FE_TEMPLATE_FETCH_RE, False),
            (_FE_FETCH_RE, False),
        ):
            for m in pat.finditer(content):
                line_no = content[: m.start()].count("\n") + 1
                if explicit_method:
                    method = m.group(1).upper()
                    raw_url = m.group(2)
                else:
                    raw_url = m.group(1)
                    window = content[m.start(): m.start() + 220]
                    mm = _FE_METHOD_NEAR_RE.search(window)
                    method = mm.group(1).upper() if mm else "GET"
                _add_fe_call(line_no, raw_url, method)

    # Index DB model definitions across repo so we can locate model path + line
    model_defs: dict[str, tuple[str, int]] = {}
    model_def_re = re.compile(r"^\s*(?:class|model|interface)\s+([A-Z][A-Za-z0-9_]+)", re.M)
    for path, lang, content in files:
        pl = path.lower()
        if any(k in pl for k in ("model", "schema", "entity", "prisma", "database", "db")):
            for m in model_def_re.finditer(content):
                name = m.group(1)
                if name not in model_defs:
                    ln = content[: m.start()].count("\n") + 1
                    model_defs[name] = (path, ln)

    # Group frontend calls by normalized route
    fe_by_route: dict[str, list[dict]] = defaultdict(list)
    for fc in frontend_calls:
        fe_by_route[fc["norm_route"]].append(fc)

    flows: list[dict] = []
    cross_edges: list[tuple[str, str]] = []
    seen_cross: set[tuple[str, str]] = set()
    matched_fe_count = 0
    db_linked_count = 0

    templates = {(h["path"], h["line_start"]): v["path"]
                 for v in build_view_inventory(file_map, backend_routes) for h in v["handlers"]}
    sql_tables = defaultdict(list)
    helpers = {}
    for path, content in file_map.items():
        if path.lower().endswith(".sql"):
            for m in re.finditer(r'(?i)\bCREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?["\x60\[]?(\w+)', content):
                sql_tables[m[1].lower()].append((path, content.count("\n", 0, m.start()) + 1))
        if path.endswith(".py") and any(k[0] == path for k in templates):
            try:
                for decl in ast.parse(content).body:
                    if isinstance(decl, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        helpers[path, decl.name] = (decl.lineno, decl.end_lineno)
            except (SyntaxError, ValueError, RecursionError):
                continue
    known=set(deps)
    resource_edges = {(p,q,"import") for p,q,_ in java_imports(file_map) if (p,q) not in known}
    for r in backend_routes:
        b_path = r["path"]
        b_content = file_map.get(b_path, "")
        b_lines = b_content.splitlines()
        h_start = max(1, int(r.get("handler_line_start") or r["line_start"]))
        h_end = min(len(b_lines), int(r.get("handler_line_end") or min(len(b_lines), h_start + 35)))
        handler_slice = "\n".join(b_lines[h_start - 1 : h_end])

        services = []
        for called in sorted(set(re.findall(r"\b(\w+)\s*\(", handler_slice))):
            if called != r["handler"] and (b_path, called) in helpers:
                start, end = helpers[b_path, called]
                services.append({"path": b_path, "handler": called, "line_start": start, "line_end": end})
        for imported in adj.get(b_path, []):
            if imported not in file_map:
                continue
            for decl in re.finditer(r"(?m)^\s*(?:export\s+)?(?:async\s+)?(?:def|function|const)\s+(\w+)", file_map[imported]):
                if re.search(r"\b" + re.escape(decl[1]) + r"\s*\(", handler_slice):
                    services.append({"path": imported, "handler": decl[1],
                                     "line_start": file_map[imported].count("\n", 0, decl.start()) + 1})
        # Find touched DB models in handler slice or imported DB modules
        touched_models: list[dict] = []
        seen_models: set[str] = set()
        for pat in (_DB_SELECT_RE, _DB_SESSION_RE, _DB_PRISMA_RE):
            for m in pat.finditer(handler_slice):
                m_name = m.group(1)
                if m_name in ("HTTPException", "Session", "Request", "Response", "Query", "Depends"):
                    continue
                if m_name not in seen_models:
                    seen_models.add(m_name)
                    m_path, m_line = model_defs.get(m_name, (b_path, h_start + handler_slice[: m.start()].count("\n")))
                    touched_models.append({"name": m_name, "path": m_path, "line_start": m_line})

        if not touched_models:
            for m in _DB_SQL_RE.finditer(handler_slice):
                tbl = m.group(1)
                if tbl.lower() not in ("select", "where", "values", "table") and tbl not in seen_models:
                    seen_models.add(tbl)
                    candidates = sql_tables[tbl.lower()]
                    source, start = candidates[0] if len(candidates) == 1 else (b_path, h_start + handler_slice[:m.start()].count("\n"))
                    touched_models.append({"name": tbl, "path": source, "line_start": start})
                    if source != b_path:
                        resource_edges.add((b_path, source, "query"))

        # Also check imported DB/model files
        if not touched_models:
            for imp in adj.get(b_path, [])[:6]:
                if any(k in imp.lower() for k in ("model", "schema", "database", "db", "prisma", "sql")):
                    touched_models.append({"name": posixpath.basename(imp), "path": imp, "line_start": 1})

        # Match frontend callers
        candidates_fe = fe_by_route.get(r["norm_route"], [])
        r_methods = set(r.get("methods") or [])
        fe_match = None
        view_title = ""
        template = templates.get((b_path, h_start))
        if template:
            tmpl_text = file_map[template]
            view_title = _extract_view_title(tmpl_text)
            view = tmpl_text.splitlines()
            start = next((i for i, line in enumerate(view, 1) if _TEMPLATE_OUT_RE.search(line)), 1)
            out_start = max(1, start - 1) if start > 1 else 1
            out_end = min(len(view), start + 1) if start > 1 else min(len(view), 3)
            fe_match = {
                "path": template,
                "line_start": out_start,
                "line_end": out_end,
                "snippet": "\n".join(view[out_start - 1 : out_end]),
            }
            resource_edges.add((b_path, template, "render"))
        for caller in candidates_fe:
            if caller["method"] and r_methods and caller["method"] not in r_methods:
                continue
            fe_match = fe_match or caller
            if not view_title and caller["path"] in file_map:
                view_title = _extract_view_title(file_map[caller["path"]])
            matched_fe_count += 1
            pair = (caller["path"], b_path)
            if pair[0] != pair[1] and pair not in seen_cross:
                seen_cross.add(pair)
                cross_edges.append(pair)

        if touched_models:
            db_linked_count += 1

        verified = (
            "full_stack" if (fe_match and touched_models)
            else "frontend_api" if fe_match
            else "backend_db" if touched_models
            else "api_only"
        )
        flows.append({
            "id": f"{','.join(r_methods) or 'API'}:{r['route']}:{b_path}:{r['line_start']}",
            "title": view_title,
            "methods": list(r_methods) or ["API"],
            "route": r["route"],
            "norm_route": r["norm_route"],
            "verified": verified,
            "frontend": {
                "path": fe_match["path"],
                "line_start": fe_match["line_start"],
                "line_end": fe_match["line_end"],
                "snippet": fe_match["snippet"],
            } if fe_match else None,
            "backend": {
                "path": b_path,
                "handler": r["handler"],
                "line_start": r["line_start"],
                "line_end": r["handler_line_end"],
            },
            "services": services, "data_models": touched_models,
        })

    # Put richest full_stack flows first
    rank = {"full_stack": 0, "frontend_api": 1, "backend_db": 2, "api_only": 3}
    flows.sort(key=lambda fl: (rank.get(fl["verified"], 9), fl["route"]))

    return {
        "commit_sha": commit_sha,
        "summary": {
            "total_routes": len(backend_routes),
            "matched_frontend_calls": matched_fe_count,
            "db_linked_routes": db_linked_count,
            "cross_layer_edges_count": len(cross_edges)+len(resource_edges),
        },
        "cross_layer_edges": [{"source": s, "target": t, "kind": "api_call"} for s, t in cross_edges] + [
            {"source":s,"target":t,"kind":k} for s,t,k in sorted(resource_edges)],
        "paths": sorted(file_map),
        "flows": flows,
    }
