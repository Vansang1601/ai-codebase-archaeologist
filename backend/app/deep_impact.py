"""Deep static change-impact analyzer across multi-language repositories.

Combines indexed dependency edges with live static symbol/include/route/SQL table analysis
so editing any file or line range immediately reveals:
- Direct & indirect dependent files (with edge reasons)
- Symbols defined in the edited range & exact callers across other files
- Affected routes / controllers / UI pages
- Affected SQL / ORM tables & write operations
- Concrete risk rating and regression test checklist
"""
from __future__ import annotations

import posixpath
import re
from collections import defaultdict

from .change_planner import impact_paths
from .flow_graph import extract_e2e_flows
from .static_features import extract_routes

_PHP_INC_RE = re.compile(
    r"\b(?:require_once|require|include_once|include)\s*\(?\s*"
    r"(?:__DIR__\s*\.\s*|dirname\([^)]*\)\s*\.\s*|[A-Z_]+_PATH\s*\.\s*|BASE_PATH\s*\.\s*|ROOT_PATH\s*\.\s*)?"
    r"['\"]([^'\"]+\.php)['\"]",
    re.I,
)
_PHP_USE_RE = re.compile(r"(?m)^\s*use\s+([A-Za-z_][A-Za-z0-9_\\]+)")
_GENERIC_SYM_RE = re.compile(
    r"(?m)^[ \t]*(?:export\s+)?(?:default\s+)?(?:public\s+|private\s+|protected\s+|static\s+|async\s+|final\s+|abstract\s+)*"
    r"(?:(class|interface|trait|struct|enum)\s+([A-Za-z_][A-Za-z0-9_]{2,60})|"
    r"(?:function|def|func|fn)\s+([A-Za-z_][A-Za-z0-9_]{2,60})\s*\()"
)
_SQL_OP_RE = re.compile(
    r"\b(SELECT\b[^;]{0,240}\bFROM|JOIN|INSERT\s+INTO|UPDATE|DELETE\s+FROM|CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?|ALTER\s+TABLE)\s+"
    r"[`\"\[\]]?([A-Za-z_][A-Za-z0-9_]{1,50})[`\"\[\]]?",
    re.I | re.S,
)
_SQL_IGNORE = {
    "select", "from", "where", "set", "values", "into", "table", "index", "dual",
    "null", "true", "false", "and", "or", "not", "as", "on", "in", "by", "order",
    "group", "limit", "inner", "left", "right", "outer", "join", "union", "case",
}
_GENERIC_SYMS_IGNORE = {
    "index", "init", "main", "render", "setup", "close", "open", "get", "set", "run",
    "create", "update", "delete", "store", "show", "edit", "save", "load", "handle",
    "__init__", "__construct", "__destruct", "constructor", "toString", "valueOf",
}
_FORM_LINK_RE = re.compile(r"""(?:action|href|url)\s*[:=]\s*['"]([^'"?#]+(?:\.php|/[^'"?#]*))['"]""", re.I)


def _extract_symbols_fallback(content: str) -> list[dict]:
    out: list[dict] = []
    seen: set[tuple[str, int]] = set()
    lines = content.splitlines()
    for m in _GENERIC_SYM_RE.finditer(content or ""):
        ln = content.count("\n", 0, m.start()) + 1
        kind = (m.group(1) or "function").lower()
        name = m.group(2) or m.group(3)
        if not name or (name, ln) in seen:
            continue
        seen.add((name, ln))
        # Estimate end line conservatively (next blank/dedent or +20 lines max)
        end_ln = min(len(lines), ln + 18)
        out.append({"name": name, "kind": kind, "line_start": ln, "line_end": end_ln})
    return out


def _extract_tables(content: str) -> dict[str, set[str]]:
    tables: dict[str, set[str]] = defaultdict(set)
    for m in _SQL_OP_RE.finditer(content or ""):
        raw_op = m.group(1).upper()
        tbl = m.group(2).lower()
        if tbl in _SQL_IGNORE or len(tbl) < 2:
            continue
        if "INSERT" in raw_op:
            op = "INSERT"
        elif "UPDATE" in raw_op:
            op = "UPDATE"
        elif "DELETE" in raw_op:
            op = "DELETE"
        elif "CREATE" in raw_op or "ALTER" in raw_op:
            op = "SCHEMA"
        else:
            op = "SELECT"
        tables[tbl].add(op)
    return tables


def _target_matches_ref(source_path: str, raw_ref: str, target_path: str) -> bool:
    if not raw_ref:
        return False
    cleaned = raw_ref.replace("\\", "/").strip()
    t_low = target_path.lower()
    src_dir = posixpath.dirname(source_path)
    rel = posixpath.normpath(posixpath.join(src_dir, cleaned.lstrip("/"))).lower()
    if rel == t_low or cleaned.lstrip("/").lower() == t_low:
        return True
    parts = [p for p in cleaned.lower().split("/") if p]
    if not parts:
        return False
    tail = "/" + parts[-1]
    if not tail.endswith(".php") and t_low.endswith(".php"):
        tail += ".php"
    if ("/" + t_low).endswith(tail):
        if len(parts) >= 2:
            two_tail = "/" + "/".join(parts[-2:])
            if not two_tail.endswith(".php") and t_low.endswith(".php"):
                two_tail += ".php"
            return ("/" + t_low).endswith(two_tail)
        return True
    return False


def analyze_deep_impact(
    target_path: str,
    depth: int,
    files: list[tuple[str, str, str]],
    stored_deps: list[tuple[str, str, str]],
    stored_symbols: list[dict],
    commit_sha: str,
    line_start: int | None = None,
    line_end: int | None = None,
) -> dict:
    file_map = {p: c for p, _, c in files}
    lang_map = {p: lg for p, lg, _ in files}
    target_content = file_map.get(target_path, "")
    target_lines = target_content.splitlines()
    total_target_lines = max(1, len(target_lines))

    eff_start = max(1, line_start) if line_start else None
    eff_end = max(eff_start, min(total_target_lines, line_end or eff_start)) if eff_start else None

    # 1. Symbols defined in target_path (using indexed AST/Tree-sitter symbols + fallback)
    file_symbols = [
        {
            "name": s["name"],
            "kind": s["kind"],
            "line_start": int(s["line_start"] or 1),
            "line_end": int(s["line_end"] or s["line_start"] or 1),
        }
        for s in stored_symbols
        if s.get("path") == target_path
    ]
    if not file_symbols:
        file_symbols = _extract_symbols_fallback(target_content)
    file_symbols.sort(key=lambda x: (x["line_start"], x["name"]))

    if eff_start is not None and eff_end is not None:
        touched_symbols = [
            s for s in file_symbols
            if s["line_start"] <= eff_end and s["line_end"] >= eff_start
        ]
        # If line range sits inside a class or top-level block with no exact match, keep nearest containing/all file symbols
        if not touched_symbols:
            touched_symbols = file_symbols[:8]
    else:
        touched_symbols = file_symbols[:20]

    # 2. Extract routes and E2E flows across snapshot
    e2e_pack = extract_e2e_flows(files, [(s, t) for s, t, _ in stored_deps], commit_sha)
    all_routes: list[dict] = []
    for p, lg, content in files:
        if lg in ("python", "typescript", "javascript", "php"):
            all_routes.extend(extract_routes(p, content))

    target_routes = [r for r in all_routes if r["path"] == target_path]
    target_route_norms = {r["route"].lower() for r in target_routes}
    target_base = posixpath.basename(target_path).lower()
    target_stem = target_base.rsplit(".", 1)[0]

    # 3. Augment dependency edges with live multi-language static evidence (PHP include/use, forms, symbol references)
    edge_reasons: dict[tuple[str, str], str] = {}
    all_edges: list[tuple[str, str]] = []
    seen_edges: set[tuple[str, str]] = set()
    for src, dst, kind in stored_deps:
        if src == dst:
            continue
        if (src, dst) not in seen_edges:
            seen_edges.add((src, dst))
            all_edges.append((src, dst))
            edge_reasons[(src, dst)] = kind or "import"

    # Build regex for significant symbol names defined in target_path
    sig_symbols = [
        s for s in touched_symbols
        if len(s["name"]) >= 4 and s["name"].lower() not in _GENERIC_SYMS_IGNORE
    ]
    sym_patterns = [
        (s["name"], s["kind"], re.compile(rf"\b{re.escape(s['name'])}\b"))
        for s in sig_symbols[:16]
    ]
    # Include file stem class name if CamelCase (e.g. AdminProductController, ProductModel)
    if len(target_stem) >= 5 and any(c.isupper() for c in posixpath.basename(target_path)):
        raw_stem = posixpath.basename(target_path).rsplit(".", 1)[0]
        if not any(n == raw_stem for n, _, _ in sym_patterns):
            sym_patterns.append((raw_stem, "class", re.compile(rf"\b{re.escape(raw_stem)}\b")))

    symbol_callers: list[dict] = []
    target_tables = _extract_tables(
        "\n".join(target_lines[eff_start - 1:eff_end]) if eff_start and eff_end else target_content
    )
    if not target_tables and eff_start:
        target_tables = _extract_tables(target_content)
    table_peers: dict[str, list[dict]] = defaultdict(list)

    for src_path, src_lang, src_content in files:
        if src_path == target_path or not src_content:
            continue
        src_lines = src_content.splitlines()

        # 3a. PHP include / require / use edges (live fallback for already-indexed repos)
        if src_lang == "php" and target_path.lower().endswith(".php"):
            for m in _PHP_INC_RE.finditer(src_content):
                if _target_matches_ref(src_path, m.group(1), target_path):
                    if (src_path, target_path) not in seen_edges:
                        seen_edges.add((src_path, target_path))
                        all_edges.append((src_path, target_path))
                        edge_reasons[(src_path, target_path)] = "php_include"
                    break
            for m in _PHP_USE_RE.finditer(src_content):
                if _target_matches_ref(src_path, m.group(1), target_path):
                    if (src_path, target_path) not in seen_edges:
                        seen_edges.add((src_path, target_path))
                        all_edges.append((src_path, target_path))
                        edge_reasons[(src_path, target_path)] = "php_use"
                    break

        # 3b. HTML/PHP form actions & links pointing to target page/route
        if src_lang in ("php", "html", "razor", "jsp", "typescript", "javascript"):
            for m in _FORM_LINK_RE.finditer(src_content):
                href = m.group(1).strip()
                href_low = href.lower()
                if (
                    (target_base.endswith(".php") and href_low.endswith(target_base))
                    or href_low in target_route_norms
                    or ("/" + href_low.lstrip("/")) in target_route_norms
                ):
                    if (src_path, target_path) not in seen_edges:
                        seen_edges.add((src_path, target_path))
                        all_edges.append((src_path, target_path))
                        edge_reasons[(src_path, target_path)] = "ui_action_link"
                    ln = src_content.count("\n", 0, m.start()) + 1
                    symbol_callers.append({
                        "symbol": href,
                        "path": src_path,
                        "line": ln,
                        "snippet": src_lines[ln - 1].strip()[:140] if ln <= len(src_lines) else href,
                        "kind": "ui_link",
                    })
                    break

        # 3c. Cross-file symbol/class call sites
        matched_here = 0
        for sym_name, sym_kind, pat in sym_patterns:
            if matched_here >= 2 or len(symbol_callers) >= 40:
                break
            m = pat.search(src_content)
            if not m:
                continue
            ln = src_content.count("\n", 0, m.start()) + 1
            snippet = src_lines[ln - 1].strip()[:140] if ln <= len(src_lines) else sym_name
            # Skip comments-only lines
            if snippet.startswith(("//", "#", "/*", "*", "<!--")):
                continue
            symbol_callers.append({
                "symbol": sym_name,
                "path": src_path,
                "line": ln,
                "snippet": snippet,
                "kind": f"{sym_kind}_ref",
            })
            matched_here += 1
            if (src_path, target_path) not in seen_edges:
                seen_edges.add((src_path, target_path))
                all_edges.append((src_path, target_path))
                edge_reasons[(src_path, target_path)] = f"symbol_ref:{sym_name}"

        # 3d. Shared SQL/DB table coupling
        if target_tables:
            other_tables = _extract_tables(src_content)
            for tbl in target_tables:
                if tbl in other_tables:
                    table_peers[tbl].append({
                        "path": src_path,
                        "operations": sorted(other_tables[tbl]),
                    })

    # 4. Run cycle-safe reverse BFS on the complete edge set
    paths = impact_paths(target_path, all_edges, depth)
    for item in paths:
        chain = item["path"]
        reasons = []
        for a, b in zip(chain, chain[1:]):
            reasons.append(edge_reasons.get((a, b), "import"))
        item["reasons"] = reasons
        item["edge_kind"] = reasons[0] if reasons else "import"

    affected_set = {p["affected_path"] for p in paths}
    impacted_files = {target_path} | affected_set

    # 5. Affected routes & E2E flows
    affected_routes: list[dict] = []
    seen_routes: set[tuple[str, str]] = set()
    for flow in e2e_pack.get("flows", []):
        flow_files = {flow["backend"]["path"]}
        if flow.get("frontend"):
            flow_files.add(flow["frontend"]["path"])
        for svc in flow.get("services") or []:
            flow_files.add(svc["path"])
        for dm in flow.get("data_models") or []:
            flow_files.add(dm["path"])
        if flow_files & impacted_files:
            key = (flow["route"], flow["backend"]["path"])
            if key not in seen_routes:
                seen_routes.add(key)
                relation = "direct" if flow["backend"]["path"] == target_path else "downstream"
                affected_routes.append({
                    "route": flow["route"],
                    "title": flow.get("title") or "",
                    "methods": flow.get("methods") or ["GET"],
                    "handler": flow["backend"]["handler"],
                    "path": flow["backend"]["path"],
                    "line_start": flow["backend"]["line_start"],
                    "frontend_path": flow["frontend"]["path"] if flow.get("frontend") else None,
                    "relation": relation,
                })
    for r in all_routes:
        if r["path"] in impacted_files:
            key = (r["route"], r["path"])
            if key not in seen_routes:
                seen_routes.add(key)
                affected_routes.append({
                    "route": r["route"],
                    "title": "",
                    "methods": r.get("methods") or ["GET"],
                    "handler": r.get("handler") or "",
                    "path": r["path"],
                    "line_start": r.get("line_start") or 1,
                    "frontend_path": None,
                    "relation": "direct" if r["path"] == target_path else "downstream",
                })

    # 6. Affected tables summary
    affected_tables = [
        {
            "table": tbl,
            "target_operations": sorted(ops),
            "writes_data": bool(ops & {"INSERT", "UPDATE", "DELETE", "SCHEMA"}),
            "related_files": table_peers.get(tbl, [])[:8],
        }
        for tbl, ops in sorted(target_tables.items())
    ]

    # 7. Risk level & concrete actionable Vietnamese checklist
    direct_count = sum(1 for p in paths if p["depth"] == 1)
    indirect_count = sum(1 for p in paths if p["depth"] > 1)
    writes_db = any(t["writes_data"] for t in affected_tables)
    is_auth_or_core = any(
        kw in target_path.lower()
        for kw in ("auth", "login", "checkout", "payment", "order", "database", "config", "model", "middleware", "security")
    )

    risk_score = direct_count * 2 + indirect_count + len(affected_routes) * 2 + (4 if writes_db else 0) + (3 if is_auth_or_core else 0)
    if risk_score >= 10 or (writes_db and direct_count >= 2) or direct_count >= 5:
        risk_level = "high"
    elif risk_score >= 4 or direct_count >= 1 or affected_routes or affected_tables:
        risk_level = "medium"
    else:
        risk_level = "low"

    risk_reasons: list[str] = []
    if direct_count:
        risk_reasons.append(f"Có {direct_count} tệp phụ thuộc trực tiếp và {indirect_count} tệp bị lan truyền gián tiếp.")
    if symbol_callers:
        uniq_caller_files = len({c["path"] for c in symbol_callers})
        risk_reasons.append(f"Phát hiện {len(symbol_callers)} vị trí gọi/tham chiếu hàm & lớp của tệp này tại {uniq_caller_files} tệp khác.")
    if affected_routes:
        risk_reasons.append(f"Tác động tới {len(affected_routes)} tuyến xử lý/chức năng ({', '.join(r['route'] for r in affected_routes[:4])}).")
    if affected_tables:
        tbl_names = ", ".join(t["table"] for t in affected_tables[:5])
        if writes_db:
            risk_reasons.append(f"Tệp có thao tác GHI/SỬA/XÓA hoặc cấu trúc dữ liệu trên bảng: {tbl_names}.")
        else:
            risk_reasons.append(f"Tệp truy vấn dữ liệu từ các bảng: {tbl_names}.")
    if is_auth_or_core:
        risk_reasons.append("Tệp nằm trong phân hệ nhạy cảm (xác thực, thanh toán, cấu hình hoặc lõi dữ liệu).")
    if not risk_reasons:
        risk_reasons.append("Chưa phát hiện tệp khác gọi trực tiếp tệp này trong phạm vi phân tích tĩnh; vẫn cần kiểm tra gọi động hoặc cấu hình ngoài.")

    checklist: list[str] = []
    if touched_symbols:
        sym_preview = ", ".join(s["name"] for s in touched_symbols[:4])
        checklist.append(f"Kiểm tra giữ nguyên chữ ký (tham số & kiểu trả về) của: {sym_preview}.")
    if symbol_callers:
        top_callers = ", ".join(f"{c['path']}:{c['line']}" for c in symbol_callers[:3])
        checklist.append(f"Rà soát lại các điểm gọi trực tiếp tại {top_callers}.")
    if affected_routes:
        route_preview = ", ".join(f"{'/'.join(r['methods'])} {r['route']}" for r in affected_routes[:3])
        checklist.append(f"Chạy kiểm thử đầu cuối (trường hợp rỗng, hợp lệ và biên lỗi) trên tuyến: {route_preview}.")
    if affected_tables:
        for t in affected_tables[:2]:
            if t["related_files"]:
                peers = ", ".join(rf["path"] for rf in t["related_files"][:2])
                checklist.append(f"Kiểm tra đồng bộ dữ liệu bảng `{t['table']}` với các tệp dùng chung bảng: {peers}.")
            else:
                checklist.append(f"Kiểm tra toàn vẹn dữ liệu và ràng buộc bảng `{t['table']}` sau khi sửa.")
    if not checklist:
        checklist.append(f"Chạy kiểm thử đơn vị cho chính tệp `{target_path}` và kiểm tra đường dẫn/router trỏ tới tệp này.")

    return {
        "target_path": target_path,
        "language": lang_map.get(target_path, "text"),
        "line_start": eff_start,
        "line_end": eff_end,
        "max_depth": depth,
        "affected": sorted(p["affected_path"] for p in paths),
        "paths": paths,
        "risk_level": risk_level,
        "risk_reasons": risk_reasons,
        "touched_symbols": touched_symbols[:16],
        "symbol_callers": symbol_callers[:25],
        "affected_routes": affected_routes[:20],
        "affected_tables": affected_tables[:12],
        "test_checklist": checklist,
    }
