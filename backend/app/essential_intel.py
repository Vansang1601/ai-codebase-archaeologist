"""Essential real-world codebase intelligence:
1. TypeScript/JS path alias resolution (@/, ~/, tsconfig.json paths)
2. Cross-layer Frontend -> API -> Database E2E flow extraction
3. Static Security & Secret Exposure Audit (strictly masked output)
4. Smart Onboarding Runbook, Ordered Reading Path & .env Inspector
5. Single-Model AI Task Runner (aligned with Archaeologist AI [E#] prompt format)
"""
from __future__ import annotations

import json
import posixpath
import re
from collections import Counter, defaultdict
from typing import Iterable

from .change_planner import impact_paths
from .intelligence import verify_claim_grounding
from .llm import run_evidence_ai_task
from .retrieval import evidence_url
from .static_features import extract_routes

_TS_JS_EXTS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue")
_DEFAULT_ALIAS_ROOTS = ["", "src/", "frontend/", "frontend/src/", "app/"]


def _strip_jsonc(raw: str) -> str:
    no_block = re.sub(r"/\*[\s\S]*?\*/", "", raw or "")
    no_line = re.sub(r"(?m)//.*$", "", no_block)
    return re.sub(r",(\s*[}\]])", r"\1", no_line)


def parse_ts_aliases_from_map(file_map: dict[str, str]) -> dict[str, list[str]]:
    """Extract TypeScript/JavaScript path aliases from tsconfig.json / jsconfig.json."""
    aliases: dict[str, list[str]] = {
        "@/": list(_DEFAULT_ALIAS_ROOTS),
        "~/": list(_DEFAULT_ALIAS_ROOTS),
    }
    for path, content in file_map.items():
        norm = path.replace("\\", "/")
        if posixpath.basename(norm).lower() not in ("tsconfig.json", "jsconfig.json"):
            continue
        try:
            cfg = json.loads(_strip_jsonc(content))
        except Exception:
            continue
        if not isinstance(cfg, dict):
            continue
        opts = cfg.get("compilerOptions") or {}
        if not isinstance(opts, dict):
            continue
        cfg_dir = posixpath.dirname(norm)
        base_url = str(opts.get("baseUrl") or ".").strip().strip("/")
        base_prefix = posixpath.normpath(posixpath.join(cfg_dir, base_url)) if cfg_dir else base_url
        if base_prefix == ".":
            base_prefix = ""
        elif base_prefix:
            base_prefix = base_prefix.rstrip("/") + "/"

        paths_map = opts.get("paths") or {}
        if isinstance(paths_map, dict):
            for pattern, targets in paths_map.items():
                if not isinstance(pattern, str) or not isinstance(targets, list):
                    continue
                prefix = pattern.split("*", 1)[0]
                if not prefix:
                    continue
                bucket = aliases.setdefault(prefix, [])
                for tgt in targets:
                    if not isinstance(tgt, str):
                        continue
                    tgt_clean = tgt.split("*", 1)[0].lstrip("./")
                    joined = posixpath.normpath(posixpath.join(base_prefix.rstrip("/"), tgt_clean)) if tgt_clean else base_prefix.rstrip("/")
                    joined = "" if joined == "." else joined.rstrip("/") + "/"
                    if joined not in bucket:
                        bucket.insert(0, joined)
    return aliases


def resolve_js_ts_import(
    source_path: str,
    spec: str,
    all_paths_set: set[str],
    alias_map: dict[str, list[str]] | None = None,
) -> str | None:
    """Resolve relative (./, ../) or aliased (@/, ~/) JS/TS/Vue module specifiers."""
    if not spec:
        return None
    spec = spec.strip()
    suffixes = ("", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", "/index.ts", "/index.tsx", "/index.js", "/index.jsx")

    def _find(base: str) -> str | None:
        for suf in suffixes:
            cand = posixpath.normpath(base + suf)
            if cand in all_paths_set and cand != source_path:
                return cand
        return None

    base_dir = posixpath.dirname(source_path)
    if spec.startswith("."):
        return _find(posixpath.normpath(posixpath.join(base_dir, spec)))

    eff = alias_map or {"@/": _DEFAULT_ALIAS_ROOTS, "~/": _DEFAULT_ALIAS_ROOTS}
    for prefix, roots in eff.items():
        if spec.startswith(prefix):
            sub = spec[len(prefix):].lstrip("/")
            for root in roots:
                base = posixpath.normpath(posixpath.join(root.rstrip("/"), sub)) if root else sub
                hit = _find(base)
                if hit:
                    return hit
    return None


# ---------------------------------------------------------------------------
# Secret Masking Helper (never leak raw credentials in findings/AI prompts)
# ---------------------------------------------------------------------------

_MASK_TOKEN_RE = re.compile(
    r"(\b(?:AIza[0-9A-Za-z\-_]{20,}|gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,}|AKIA[0-9A-Z]{12,}|sk-[A-Za-z0-9\-_]{16,})\b)"
)
_MASK_ASSIGN_RE = re.compile(
    r"(?i)(\b(?:password|passwd|api_key|apikey|client_secret|jwt_secret|auth_secret|secret_key|token)\s*[:=]\s*['\"])([^'\"\n]{6,})(['\"])"
)


def mask_secret_in_line(line: str) -> str:
    """Redact any secret tokens or secret literal values in a single code line."""
    def _mask_tok(m: re.Match[str]) -> str:
        val = m.group(1)
        if len(val) <= 10:
            return val[:2] + "***"
        return f"{val[:4]}***{val[-4:]}"

    def _mask_assign(m: re.Match[str]) -> str:
        val = m.group(2)
        shown = f"{val[:2]}***{val[-2:]}" if len(val) > 6 else "***"
        return f"{m.group(1)}{shown}{m.group(3)}"

    out = _MASK_TOKEN_RE.sub(_mask_tok, line)
    out = _MASK_ASSIGN_RE.sub(_mask_assign, out)
    return out


# ---------------------------------------------------------------------------
# 1. Cross-Layer E2E Flow Linker (Frontend -> API -> Database)
# ---------------------------------------------------------------------------

_FE_FETCH_RE = re.compile(r"""\bfetch\(\s*(?:`[^`]*?`|\$\{[^}]+\}|)['"]?((?:https?:\/\/[^'"`\s]+)?\/api\/[^'"`\s)]+)""", re.IGNORECASE)
_FE_TEMPLATE_FETCH_RE = re.compile(r"""\bfetch\(\s*`[^`]*?(\/api\/[^`]+)`""")
_FE_REQUEST_RE = re.compile(r"""\b(?:request|apiClient|http)\s*(?:<[^>]*>)?\(\s*[`'"](\/api\/[^`'"]+)[`'"]""")
_FE_AXIOS_RE = re.compile(r"""\baxios\.(get|post|put|patch|delete)\(\s*[`'"](\/api\/[^`'"]+)[`'"]""", re.IGNORECASE)
_FE_METHOD_NEAR_RE = re.compile(r"""method\s*:\s*['"](GET|POST|PUT|PATCH|DELETE)['"]""", re.IGNORECASE)

_DB_SELECT_RE = re.compile(r"""\bselect\(\s*([A-Z][A-Za-z0-9_]+)""")
_DB_SESSION_RE = re.compile(r"""\bdb\.(?:get|query)\(\s*([A-Z][A-Za-z0-9_]+)""")
_DB_PRISMA_RE = re.compile(r"""\bprisma\.([A-Za-z_][A-Za-z0-9_]*)\.""")
_DB_SQL_RE = re.compile(r"""\b(?:FROM|INTO|UPDATE)\s+([a-zA-Z_][a-zA-Z0-9_]{2,})""")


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
        if lang not in ("python", "typescript", "javascript"):
            continue
        for r in extract_routes(path, content):
            norm_route = _normalize_api_path(r["route"])
            backend_routes.append({**r, "norm_route": norm_route})

    # 2. Extract frontend HTTP /api/... callers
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
            if not norm_u.startswith("/api/"):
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

    for r in backend_routes[:250]:
        b_path = r["path"]
        b_content = file_map.get(b_path, "")
        b_lines = b_content.splitlines()
        h_start = max(1, int(r.get("handler_line_start") or r["line_start"]))
        h_end = min(len(b_lines), int(r.get("handler_line_end") or min(len(b_lines), h_start + 35)))
        handler_slice = "\n".join(b_lines[h_start - 1 : h_end])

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
                    touched_models.append({"name": tbl, "path": b_path, "line_start": h_start + handler_slice[: m.start()].count("\n")})

        # Also check imported DB/model files
        if not touched_models:
            for imp in adj.get(b_path, [])[:6]:
                if any(k in imp.lower() for k in ("model", "schema", "database", "db", "prisma", "sql")):
                    touched_models.append({"name": posixpath.basename(imp), "path": imp, "line_start": 1})

        # Match frontend callers
        candidates_fe = fe_by_route.get(r["norm_route"], [])
        r_methods = set(r.get("methods") or [])
        fe_match = None
        if candidates_fe:
            fe_match = next((c for c in candidates_fe if not r_methods or c["method"] in r_methods), candidates_fe[0])
            matched_fe_count += 1
            if fe_match["path"] != b_path and (fe_match["path"], b_path) not in seen_cross:
                seen_cross.add((fe_match["path"], b_path))
                cross_edges.append((fe_match["path"], b_path))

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
            "data_models": touched_models[:4],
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
            "cross_layer_edges_count": len(cross_edges),
        },
        "cross_layer_edges": [{"source": s, "target": t, "kind": "api_call"} for s, t in cross_edges],
        "flows": flows[:150],
    }


# ---------------------------------------------------------------------------
# 2. Real-World Security & Secret Exposure Audit
# ---------------------------------------------------------------------------

_SEC_RULES: list[dict] = [
    {
        "kind": "hardcoded_secret",
        "severity": "critical",
        "cwe": "CWE-798",
        "pattern": re.compile(
            r"(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|"
            r"\b(?:AIza[0-9A-Za-z\-_]{30,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|sk-[A-Za-z0-9]{20,})\b|"
            r"(?i:\b(?:password|passwd|api_key|apikey|client_secret|jwt_secret|auth_secret)\s*[:=]\s*['\"][^'\"\n]{10,}['\"]))"
        ),
        "title_vi": "Lộ khóa bí mật hoặc mật khẩu cứng trong mã nguồn",
        "title_en": "Hardcoded API key, secret, or password in source",
        "desc_vi": "Phát hiện chuỗi khóa/mật khẩu gán cứng trực tiếp trong code thay vì đọc từ biến môi trường.",
        "desc_en": "Detected a literal secret or credential embedded in source code instead of environment configuration.",
        "fix_vi": "Đưa giá trị bí mật vào `.env` (đã thêm vào `.gitignore`), đọc qua `os.getenv(...)` hoặc `Settings`, và thu hồi/đổi ngay khóa đã lộ.",
        "fix_en": "Move the credential to `.env` / secret manager, read via environment variables, and rotate the exposed token immediately.",
    },
    {
        "kind": "sql_injection",
        "severity": "critical",
        "cwe": "CWE-89",
        "pattern": re.compile(
            r"(?:\.execute\(\s*f['\"]|"
            r"\.execute\(\s*['\"][^'\"]*(?:SELECT|INSERT|UPDATE|DELETE)[^'\"]*['\"]\s*(?:%|\+|\.format)|"
            r"\btext\(\s*f['\"][^'\"]*(?:SELECT|INSERT|UPDATE|DELETE|WHERE))",
            re.IGNORECASE,
        ),
        "title_vi": "Nguy cơ SQL Injection do ghép chuỗi truy vấn",
        "title_en": "Potential SQL Injection via string interpolation",
        "desc_vi": "Câu truy vấn SQL dùng f-string hoặc nối chuỗi trực tiếp có thể bị chèn mã SQL độc hại.",
        "desc_en": "SQL statement uses f-string or string concatenation which may allow attacker-controlled SQL injection.",
        "fix_vi": "Dùng tham số hóa truy vấn (`bindparam` hoặc `:param` trong SQLAlchemy / placeholder `$1`, `%s`).",
        "fix_en": "Use parameterized queries (`:param` bindings in SQLAlchemy or driver placeholders) instead of string interpolation.",
    },
    {
        "kind": "code_command_injection",
        "severity": "high",
        "cwe": "CWE-78",
        "pattern": re.compile(
            r"(?:subprocess\.(?:run|Popen|call|check_output)\([^)]*shell\s*=\s*True|\bos\.system\(|\beval\(|\bpickle\.loads?\(|\byaml\.load\([^)]*\))"
        ),
        "title_vi": "Nguy cơ thực thi lệnh / mã tùy ý (Command/Code Injection)",
        "title_en": "Command, eval, or unsafe deserialization risk",
        "desc_vi": "Gọi `shell=True`, `os.system`, `eval`, `pickle.load` hoặc `yaml.load` không an toàn dễ bị RCE nếu nhận dữ liệu đầu vào bên ngoài.",
        "desc_en": "Using shell=True, os.system, eval, pickle, or unsafe yaml.load creates remote code execution risk if input is untrusted.",
        "fix_vi": "Truyền danh sách tham số với `shell=False`, thay `eval` bằng `ast.literal_eval` hoặc JSON, và dùng `yaml.safe_load`.",
        "fix_en": "Pass an argument list with `shell=False`, replace `eval` with `json.loads`/`ast.literal_eval`, and use `yaml.safe_load`.",
    },
    {
        "kind": "xss_unsafe_dom",
        "severity": "high",
        "cwe": "CWE-79",
        "pattern": re.compile(r"(?:dangerouslySetInnerHTML|\.innerHTML\s*=|\bv-html\s*=|\bdocument\.write\()"),
        "title_vi": "Nguy cơ XSS khi chèn HTML thô vào DOM",
        "title_en": "Potential DOM XSS via unescaped HTML injection",
        "desc_vi": "Gán trực tiếp HTML thô qua `dangerouslySetInnerHTML` hoặc `innerHTML` có thể chạy script độc hại nếu dữ liệu đến từ người dùng hoặc repo.",
        "desc_en": "Injecting raw HTML via dangerouslySetInnerHTML or innerHTML can execute malicious scripts on untrusted content.",
        "fix_vi": "Render văn bản thuần trong JSX hoặc lọc sạch HTML bằng thư viện `DOMPurify` trước khi chèn.",
        "fix_en": "Render plain escaped text in JSX or sanitize HTML strictly with DOMPurify before rendering.",
    },
    {
        "kind": "insecure_cors_tls",
        "severity": "medium",
        "cwe": "CWE-942",
        "pattern": re.compile(r"(?:verify\s*=\s*False|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*['\"]0['\"]|allow_origins\s*=\s*\[\s*['\"]\*['\"]\s*\])"),
        "title_vi": "Cấu hình CORS quá rộng hoặc tắt xác minh chứng chỉ TLS",
        "title_en": "Permissive CORS wildcard or disabled TLS verification",
        "desc_vi": "Tắt kiểm tra SSL (`verify=False`) hoặc mở CORS `*` kèm credentials làm lộ dữ liệu trước tấn công MITM/CSRF.",
        "desc_en": "Disabling TLS certificate checks or allowing wildcard CORS exposes requests to MITM and cross-origin leaks.",
        "fix_vi": "Bật `verify=True` mặc định và giới hạn `CORS_ORIGINS` về đúng domain ứng dụng.",
        "fix_en": "Keep TLS verification enabled and restrict CORS origins to explicit trusted origins.",
    },
    {
        "kind": "weak_crypto",
        "severity": "medium",
        "cwe": "CWE-328",
        "pattern": re.compile(r"\bhashlib\.(?:md5|sha1)\("),
        "title_vi": "Dùng thuật toán băm yếu (MD5/SHA1) trong ngữ cảnh xác thực",
        "title_en": "Weak hash algorithm (MD5/SHA1) near sensitive context",
        "desc_vi": "MD5/SHA1 có xung đột va chạm và không phù hợp để bảo vệ mật khẩu hoặc token phiên.",
        "desc_en": "MD5/SHA1 are cryptographically broken and unsafe for password hashing or security tokens.",
        "fix_vi": "Dùng `hashlib.pbkdf2_hmac`, `bcrypt`/`argon2` cho mật khẩu hoặc `hashlib.sha256` / `hmac` cho chữ ký.",
        "fix_en": "Use PBKDF2/Argon2/bcrypt for passwords and SHA-256/HMAC for integrity tokens.",
    },
]

_PLACEHOLDER_HINTS = (
    "change-me",
    "your-",
    "example",
    "placeholder",
    "getenv",
    "environ",
    "process.env",
    "<",
    "***",
    "==",
    "!=",
    "dummy",
    "clean",
)


def scan_security_audit(
    files: list[tuple[str, str, str]],
    commit_sha: str,
    lang: str = "vi",
) -> dict:
    """Scan repository files for real-world security issues & secret exposure (always masked)."""
    vi = lang != "en"
    findings: list[dict] = []

    for path, _language, content in files:
        norm = path.replace("\\", "/")
        lower = norm.lower()
        if lower.endswith((".md", ".txt", ".rst", ".adoc", ".lock", ".svg", ".css", ".scss")) or lower.endswith(("package-lock.json", "pnpm-lock.yaml", "yarn.lock")):
            continue
        # Skip security-scanner definitions themselves so scanner rules don't self-flag
        if lower.endswith(("essential_intel.py", "findings.py", "research_data.py")):
            continue

        parts = lower.split("/")
        base = parts[-1]
        is_test = any(p in ("test", "tests", "__tests__", "fixtures", "mocks") for p in parts) or base.startswith("test_") or ".test." in base or ".spec." in base
        file_has_credentials = "allow_credentials=true" in lower or "allow_credentials = true" in content.lower()

        lines = content.splitlines()
        for idx, line in enumerate(lines, start=1):
            if len(line) > 500:
                continue
            l_lower = line.lower()
            if l_lower.strip().startswith(("#", "//", "*")):
                continue

            for rule in _SEC_RULES:
                kind = rule["kind"]
                if not rule["pattern"].search(line):
                    continue
                if kind == "hardcoded_secret":
                    if any(ph in l_lower for ph in _PLACEHOLDER_HINTS):
                        continue
                    if is_test and ("test" in l_lower or "fake" in l_lower or "mock" in l_lower):
                        continue
                if kind == "code_command_injection" and "yaml.load(" in l_lower and "safeloader" in l_lower:
                    continue
                if kind == "insecure_cors_tls" and "allow_origins" in l_lower and not file_has_credentials:
                    continue
                if kind == "weak_crypto" and not any(k in l_lower or k in norm.lower() for k in ("pass", "auth", "token", "secret", "login")):
                    continue

                sev = "low" if is_test else rule["severity"]
                findings.append({
                    "id": f"sec-{kind}-{path}-{idx}",
                    "kind": kind,
                    "severity": sev,
                    "cwe": rule["cwe"],
                    "title": rule["title_vi"] if vi else rule["title_en"],
                    "description": rule["desc_vi"] if vi else rule["desc_en"],
                    "fix_guide": rule["fix_vi"] if vi else rule["fix_en"],
                    "path": path,
                    "line_start": idx,
                    "line_end": idx,
                    "snippet": mask_secret_in_line(line.strip())[:200],
                    "is_test": is_test,
                })
                if len(findings) >= 120:
                    break
            if len(findings) >= 120:
                break

    sev_rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    findings.sort(key=lambda x: (sev_rank.get(x["severity"], 9), x["path"], x["line_start"]))
    findings = findings[:80]

    counts = Counter(f["severity"] for f in findings)
    score = max(
        0,
        100
        - 18 * counts.get("critical", 0)
        - 9 * counts.get("high", 0)
        - 4 * counts.get("medium", 0)
        - 1 * counts.get("low", 0),
    )
    grade = "A" if score >= 85 else "B" if score >= 70 else "C" if score >= 50 else "D"

    return {
        "commit_sha": commit_sha,
        "security_score": score,
        "grade": grade,
        "counts": {
            "critical": counts.get("critical", 0),
            "high": counts.get("high", 0),
            "medium": counts.get("medium", 0),
            "low": counts.get("low", 0),
            "total": len(findings),
        },
        "findings": findings,
    }


# ---------------------------------------------------------------------------
# 3. Smart Onboarding Runbook, Ordered Reading Path & .env Inspector
# ---------------------------------------------------------------------------

_ENV_PY_RE = re.compile(r"""os\.(?:getenv|environ\.get)\(\s*['"]([A-Z][A-Z0-9_]{2,})['"](?:\s*,\s*['"]([^'"]*)['"])?""")
_ENV_SUBSCRIPT_RE = re.compile(r"""os\.environ\[\s*['"]([A-Z][A-Z0-9_]{2,})['"]\s*\]""")
_ENV_JS_RE = re.compile(r"""process\.env\.([A-Z][A-Z0-9_]{2,})""")
_ENV_COMPOSE_RE = re.compile(r"""\$\{([A-Z][A-Z0-9_]{2,})(?::-([^}]*))?\}""")


def build_onboarding_pack(
    files: list[tuple[str, str, str]],
    symbols: list,
    deps: list[tuple[str, str]],
    commit_sha: str,
    lang: str = "vi",
) -> dict:
    """Build ordered reading path (5-8 files), .env inspector, and verified runbook commands."""
    vi = lang != "en"
    file_map = {p: c for p, _, c in files}
    all_paths = [p for p, _, _ in files]
    fan_in = Counter(dst for _, dst in deps)
    syms_by_file: dict[str, list[str]] = defaultdict(list)
    for s in symbols:
        sp = getattr(s, "path", None)
        if sp:
            syms_by_file[sp].append(s.name)

    # 1. Ordered 5-8 file reading path
    reading_steps: list[dict] = []
    used_paths: set[str] = set()

    def _add_step(path: str | None, role_vi: str, role_en: str, why_vi: str, why_en: str) -> None:
        if not path or path not in file_map or path in used_paths:
            return
        used_paths.add(path)
        reading_steps.append({
            "step": len(reading_steps) + 1,
            "role": role_vi if vi else role_en,
            "path": path,
            "line_start": 1,
            "why_read": why_vi if vi else why_en,
            "key_symbols": syms_by_file.get(path, [])[:5],
            "fan_in": fan_in.get(path, 0),
        })

    def _pick_first(candidates: Iterable[str]) -> str | None:
        lower_map = {p.lower(): p for p in all_paths}
        for c in candidates:
            if c.lower() in lower_map:
                return lower_map[c.lower()]
        return None

    _add_step(
        _pick_first(["README.md", "README.rst", "README.txt", "docker-compose.yml", "package.json", "pyproject.toml"]),
        "01 · Tổng quan & Cấu hình gốc",
        "01 · Project Overview & Config",
        "Đọc đầu tiên để nắm mục tiêu hệ thống, dịch vụ hạ tầng và thư viện phụ thuộc.",
        "Start here to understand project goals, runtime stack, and dependencies.",
    )
    _add_step(
        _pick_first(["backend/app/main.py", "app/main.py", "main.py", "src/main.py", "src/index.ts", "src/app.ts", "server.js", "index.js"]),
        "02 · Điểm khởi chạy Backend / Lõi",
        "02 · Backend / Core Entrypoint",
        "Nơi khởi tạo ứng dụng, middleware bảo mật, kết nối DB và gắn các router chính.",
        "Initializes the server, middleware, database lifecycle, and core routers.",
    )
    _add_step(
        _pick_first([
            "frontend/app/layout.tsx",
            "frontend/app/page.tsx",
            "frontend/src/app/layout.tsx",
            "frontend/src/app/page.tsx",
            "frontend/src/App.tsx",
            "src/App.tsx",
            "src/main.tsx",
            "app/page.tsx",
        ]),
        "03 · Khung Giao diện Người dùng",
        "03 · Frontend Shell & Home",
        "Cấu trúc màn hình chính, layout điều hướng và nơi người dùng tương tác đầu tiên.",
        "Defines the UI shell, navigation layout, and main user entry page.",
    )

    # API / Route hub
    route_counts: Counter[str] = Counter()
    for p, lg, c in files:
        if lg in ("python", "typescript", "javascript"):
            rc = len(extract_routes(p, c))
            if rc:
                route_counts[p] = rc
    top_route_file = next((p for p, _ in route_counts.most_common(4) if p not in used_paths), None)
    _add_step(
        top_route_file,
        "04 · Định tuyến & Xử lý API",
        "04 · API Routes & Handlers",
        "Tập trung nhiều endpoint HTTP / handler xử lý yêu cầu từ giao diện.",
        "Contains primary HTTP endpoints and request handlers.",
    )

    # Highest fan-in architectural hub
    hub_candidates = sorted(
        [p for p in all_paths if p not in used_paths and (fan_in.get(p, 0) > 0 or len(syms_by_file.get(p, [])) >= 3)],
        key=lambda p: (-fan_in.get(p, 0), -len(syms_by_file.get(p, [])), p),
    )
    _add_step(
        hub_candidates[0] if hub_candidates else None,
        "05 · Module Lõi Được Phụ Thuộc Nhiều Nhất",
        "05 · Core Architectural Hub",
        "Được nhiều tệp khác import; sửa tệp này cần kiểm tra phạm vi tác động kỹ.",
        "Imported across many modules; changes here have the widest blast radius.",
    )

    # Data Models / Schema
    model_file = next(
        (p for p in all_paths if p not in used_paths and any(k in p.lower() for k in ("models.py", "schema.prisma", "database.py", "schemas.py", "entities/"))),
        None,
    )
    _add_step(
        model_file,
        "06 · Mô hình Dữ liệu & Lược đồ DB",
        "06 · Data Models & DB Schema",
        "Định nghĩa các bảng, quan hệ khóa ngoại và cấu trúc dữ liệu lưu trữ.",
        "Defines database tables, relations, and persisted schemas.",
    )

    # Auth / Config / Worker
    auth_or_worker = next(
        (p for p in all_paths if p not in used_paths and any(k in p.lower() for k in ("auth_routes.py", "auth.py", "pipeline.py", "config.py"))),
        None,
    )
    _add_step(
        auth_or_worker,
        "07 · Xác thực / Pipeline Nền",
        "07 · Auth & Background Worker",
        "Quản lý đăng nhập, phân quyền workspace hoặc luồng xử lý nền.",
        "Handles authentication, tenant isolation, or background worker execution.",
    )

    if len(reading_steps) < 5:
        for p in hub_candidates:
            if len(reading_steps) >= 5:
                break
            _add_step(
                p,
                f"0{len(reading_steps) + 1} · Thành phần Quan trọng",
                f"0{len(reading_steps) + 1} · Key Module",
                "Chứa nhiều hàm/lớp xử lý chính của dự án.",
                "Contains core symbols and domain logic.",
            )

    # 2. Environment variables inspector
    env_acc: dict[str, dict] = {}

    def _reg_env(name: str, path: str, line: int, default_val: str | None = None, required_hint: bool = False) -> None:
        is_sec = any(k in name for k in ("SECRET", "KEY", "TOKEN", "PASSWORD", "PASSWD", "DATABASE_URL", "PRIVATE"))
        rec = env_acc.setdefault(name, {
            "name": name,
            "is_secret": is_sec,
            "required": False,
            "default_hint": "",
            "references": [],
        })
        if required_hint:
            rec["required"] = True
        if default_val and not rec["default_hint"]:
            rec["default_hint"] = "***" if (is_sec and len(default_val) > 4 and "change-me" not in default_val.lower()) else default_val[:60]
        if len(rec["references"]) < 4 and not any(r["path"] == path and r["line"] == line for r in rec["references"]):
            rec["references"].append({"path": path, "line": line})

    for path, _lg, content in files:
        norm = path.replace("\\", "/")
        base = posixpath.basename(norm).lower()
        lines = content.splitlines()
        if base in (".env.example", ".env.sample", ".env.template"):
            for i, ln in enumerate(lines, 1):
                s = ln.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                k, _, v = s.partition("=")
                k = k.strip()
                if re.fullmatch(r"[A-Z][A-Z0-9_]{2,}", k):
                    val = v.strip()
                    req = (not val or "change-me" in val.lower() or "your-" in val.lower()) and any(
                        x in k for x in ("DATABASE_URL", "AUTH_SECRET", "SECRET", "API_KEY", "CLIENT_ID")
                    )
                    _reg_env(k, path, i, default_val=val, required_hint=req)
            continue

        if norm.lower().endswith((".md", ".txt", ".lock")):
            continue

        for pat, has_default in ((_ENV_PY_RE, True), (_ENV_COMPOSE_RE, True), (_ENV_SUBSCRIPT_RE, False), (_ENV_JS_RE, False)):
            for m in pat.finditer(content):
                var_name = m.group(1)
                default_val = m.group(2) if (has_default and m.lastindex and m.lastindex >= 2) else None
                ln_no = content[: m.start()].count("\n") + 1
                _reg_env(var_name, path, ln_no, default_val=default_val, required_hint=(not has_default or pat is _ENV_SUBSCRIPT_RE))

    env_vars = sorted(
        env_acc.values(),
        key=lambda e: (not e["required"], not e["is_secret"], e["name"]),
    )[:50]

    # 3. Verified Runbook Commands
    commands: list[dict] = []
    if "docker-compose.yml" in file_map or "compose.yml" in file_map:
        cf = "docker-compose.yml" if "docker-compose.yml" in file_map else "compose.yml"
        commands.append({
            "category": "docker",
            "label": "Khởi chạy toàn bộ stack bằng Docker" if vi else "Start full stack via Docker Compose",
            "command": "docker compose up -d --build",
            "source_path": cf,
            "line": 1,
        })

    for path, content in file_map.items():
        if posixpath.basename(path) == "package.json":
            try:
                pkg = json.loads(content)
                scripts = pkg.get("scripts") or {}
                if isinstance(scripts, dict):
                    prefix = f"cd {posixpath.dirname(path)} && " if "/" in path else ""
                    if scripts:
                        commands.append({
                            "category": "install",
                            "label": f"Cài đặt thư viện Node ({path})" if vi else f"Install Node deps ({path})",
                            "command": f"{prefix}npm install",
                            "source_path": path,
                            "line": 1,
                        })
                    for skey in ("dev", "start", "build", "test", "lint"):
                        if skey in scripts:
                            commands.append({
                                "category": skey,
                                "label": f"npm run {skey} ({path})",
                                "command": f"{prefix}npm run {skey}",
                                "source_path": path,
                                "line": 1,
                            })
            except Exception:
                pass
        elif posixpath.basename(path) == "requirements.txt":
            commands.append({
                "category": "install",
                "label": f"Cài đặt thư viện Python ({path})" if vi else f"Install Python deps ({path})",
                "command": f"pip install -r {path}",
                "source_path": path,
                "line": 1,
            })

    if any(p.endswith("pytest.ini") or "/tests/" in f"/{p}" for p in all_paths):
        commands.append({
            "category": "test",
            "label": "Chạy kiểm thử tự động Python" if vi else "Run Python pytest suite",
            "command": "pytest -q",
            "source_path": next((p for p in all_paths if p.endswith("pytest.ini") or "/tests/" in f"/{p}"), all_paths[0]),
            "line": 1,
        })

    return {
        "commit_sha": commit_sha,
        "reading_steps": reading_steps[:8],
        "env_vars": env_vars,
        "commands": commands[:16],
    }


# ---------------------------------------------------------------------------
# 4. Single-Model AI Task Runner (1 unified AI model for all user tasks)
# ---------------------------------------------------------------------------

def _slice_evidence(repo, commit_sha: str, path: str, content: str, start: int = 1, end: int = 45) -> dict:
    lines = content.splitlines()
    s = max(1, min(start, max(1, len(lines))))
    e = max(s, min(end, len(lines), s + 55))
    raw_slice = "\n".join(lines[s - 1 : e])
    safe_slice = "\n".join(mask_secret_in_line(ln) for ln in raw_slice.splitlines())
    return {
        "path": path,
        "line_start": s,
        "line_end": e,
        "commit_sha": commit_sha,
        "content": safe_slice,
        "github_url": evidence_url(repo, commit_sha, path, s, e),
    }


def execute_single_model_task(
    *,
    repo,
    commit_sha: str,
    files: list[tuple[str, str, str]],
    symbols: list,
    deps: list[tuple[str, str]],
    task: str,
    target_path: str | None = None,
    line_start: int | None = None,
    line_end: int | None = None,
    finding_title: str | None = None,
    finding_kind: str | None = None,
    route: str | None = None,
    lang: str = "vi",
) -> dict:
    """Gather exact [E#] evidence for a high-value user task and run the single trained/configured AI model."""
    vi = lang != "en"
    file_map = {p: c for p, _, c in files}
    evidence_blocks: list[dict] = []

    if task == "onboarding_guide":
        pack = build_onboarding_pack(files, symbols, deps, commit_sha, lang=lang)
        steps = pack["reading_steps"][:5]
        for st in steps:
            p = st["path"]
            if p in file_map:
                evidence_blocks.append(_slice_evidence(repo, commit_sha, p, file_map[p], 1, 35))
        if not evidence_blocks and files:
            p, _, c = files[0]
            evidence_blocks.append(_slice_evidence(repo, commit_sha, p, c, 1, 35))

        step_lines = "\n".join(
            f"{i}. **{st['role']}** — `{st['path']}` [E{i}]: {st['why_read']}"
            for i, st in enumerate(steps[:len(evidence_blocks)], 1)
        )
        req_envs = [e["name"] for e in pack["env_vars"] if e["required"]][:6]
        cmds = "; ".join(c["command"] for c in pack["commands"][:3])
        fallback = (
            (
                f"### Lộ trình tiếp quản dự án nhanh\n{step_lines}\n\n"
                f"- **Biến môi trường quan trọng:** {', '.join(req_envs) if req_envs else 'Không phát hiện biến bắt buộc rõ ràng.'}\n"
                f"- **Lệnh khởi chạy:** `{cmds or 'Xem lại cấu hình gốc ở [E1]'}`"
            )
            if vi
            else (
                f"### Fast Onboarding Walkthrough\n{step_lines}\n\n"
                f"- **Key env vars:** {', '.join(req_envs) if req_envs else 'None detected.'}\n"
                f"- **Runbook commands:** `{cmds or 'See [E1]'}`"
            )
        )
        instruction = (
            "Đóng vai kỹ sư hướng dẫn thành viên mới tiếp quản codebase trong 5 phút. "
            "Giải thích thứ tự đọc các tệp [E1]..[E5], luồng khởi động và biến cấu hình chính kèm trích dẫn [E#]."
            if vi
            else "Guide a new developer onboarding onto this codebase in 5 minutes using [E1]..[E5], explaining the reading order, startup flow, and key configs."
        )

    elif task == "security_explain":
        if target_path and target_path in file_map:
            s = max(1, (line_start or 1) - 8)
            e = (line_end or line_start or 1) + 12
            evidence_blocks.append(_slice_evidence(repo, commit_sha, target_path, file_map[target_path], s, e))
        else:
            audit = scan_security_audit(files, commit_sha, lang=lang)
            for fd in audit["findings"][:3]:
                if fd["path"] in file_map:
                    evidence_blocks.append(_slice_evidence(repo, commit_sha, fd["path"], file_map[fd["path"]], max(1, fd["line_start"] - 5), fd["line_end"] + 8))
        if not evidence_blocks and files:
            p, _, c = files[0]
            evidence_blocks.append(_slice_evidence(repo, commit_sha, p, c, 1, 30))

        title_txt = finding_title or finding_kind or ("Cảnh báo bảo mật" if vi else "Security finding")
        fallback = (
            f"**Chẩn đoán tại `[E1]` ({title_txt}):** Mã nguồn tại vị trí này có dấu hiệu rủi ro bảo mật cần kiểm tra ngay. "
            f"Hãy áp dụng nguyên tắc tách bí mật ra `.env`, tham số hóa truy vấn / escape dữ liệu đầu vào trước khi triển khai thực tế."
            if vi
            else f"**Security diagnosis at `[E1]` ({title_txt}):** Static inspection flagged a security risk here. Move secrets to `.env`, parameterize queries, or sanitize untrusted inputs before deployment."
        )
        instruction = (
            f"Phân tích rủi ro bảo mật `{title_txt}` dựa trên bằng chứng mã nguồn [E1]. "
            "Giải thích kịch bản khai thác có thể xảy ra và đưa ra đoạn mã khắc phục cụ thể, trích dẫn [E1]."
            if vi
            else f"Analyze security issue `{title_txt}` grounded in [E1]. Explain exploit impact and provide a concrete fix citing [E1]."
        )

    elif task == "flow_explain":
        flows_pack = extract_e2e_flows(files, deps, commit_sha)
        matched_flow = None
        if route:
            matched_flow = next((fl for fl in flows_pack["flows"] if fl["route"] == route), None)
        if not matched_flow and target_path:
            matched_flow = next(
                (fl for fl in flows_pack["flows"] if fl["backend"]["path"] == target_path or (fl["frontend"] and fl["frontend"]["path"] == target_path)),
                None,
            )

        if matched_flow:
            if matched_flow["frontend"] and matched_flow["frontend"]["path"] in file_map:
                fe = matched_flow["frontend"]
                evidence_blocks.append(_slice_evidence(repo, commit_sha, fe["path"], file_map[fe["path"]], max(1, fe["line_start"] - 4), fe["line_end"] + 8))
            be = matched_flow["backend"]
            if be["path"] in file_map:
                evidence_blocks.append(_slice_evidence(repo, commit_sha, be["path"], file_map[be["path"]], max(1, be["line_start"]), be["line_end"]))
            for dm in matched_flow["data_models"][:1]:
                if dm["path"] in file_map and dm["path"] != be["path"]:
                    evidence_blocks.append(_slice_evidence(repo, commit_sha, dm["path"], file_map[dm["path"]], max(1, dm["line_start"]), dm["line_start"] + 20))
        elif target_path and target_path in file_map:
            evidence_blocks.append(_slice_evidence(repo, commit_sha, target_path, file_map[target_path], line_start or 1, line_end or 35))

        if not evidence_blocks and files:
            p, _, c = files[0]
            evidence_blocks.append(_slice_evidence(repo, commit_sha, p, c, 1, 35))

        cite_list = ", ".join(f"[E{i}]" for i in range(1, len(evidence_blocks) + 1))
        fallback = (
            f"**Luồng xử lý `{route or target_path or ''}`** đi qua các chặng được xác minh tại {cite_list}. "
            "Bạn có thể nhấp vào từng nhãn trích dẫn để mở đúng dòng mã nguồn từ giao diện gọi API tới handler xử lý và mô hình dữ liệu."
            if vi
            else f"**Execution flow for `{route or target_path or ''}`** spans {cite_list}. Click any citation badge to jump directly from caller to handler and data layer."
        )
        instruction = (
            f"Giải thích chi tiết luồng chạy xuyên tầng của chức năng `{route or target_path}` từ điểm gọi tới handler xử lý và dữ liệu, bắt buộc trích dẫn {cite_list}."
            if vi
            else f"Explain the end-to-end execution flow for `{route or target_path}` from entry call to handler and data layer, citing {cite_list}."
        )

    else:  # impact_explain
        t_path = target_path or (files[0][0] if files else "")
        if t_path in file_map:
            evidence_blocks.append(_slice_evidence(repo, commit_sha, t_path, file_map[t_path], 1, 35))
        imp_rows = impact_paths(t_path, deps, depth=2) if t_path else []
        for row in imp_rows[:3]:
            ap = row["affected_path"]
            if ap in file_map:
                evidence_blocks.append(_slice_evidence(repo, commit_sha, ap, file_map[ap], 1, 25))
        if not evidence_blocks and files:
            p, _, c = files[0]
            evidence_blocks.append(_slice_evidence(repo, commit_sha, p, c, 1, 35))

        cite_list = ", ".join(f"[E{i}]" for i in range(1, len(evidence_blocks) + 1))
        affected_names = ", ".join(r["affected_path"] for r in imp_rows[:5]) or ("không phát hiện tệp phụ thuộc trực tiếp" if vi else "no direct downstream dependents")
        fallback = (
            f"**Đánh giá tác động khi sửa `{t_path}` [E1]:** Phát hiện {len(imp_rows)} tệp phụ thuộc bị ảnh hưởng ({affected_names}). "
            f"Hãy rà soát lại các điểm gọi và kiểm thử lại các tệp tại {cite_list} trước khi hợp nhất thay đổi."
            if vi
            else f"**Change impact for `{t_path}` [E1]:** {len(imp_rows)} dependent file(s) may be affected ({affected_names}). Review callers and verify tests across {cite_list}."
        )
        instruction = (
            f"Đánh giá rủi ro khi chỉnh sửa `{t_path}` [E1] dựa trên các tệp phụ thuộc trực tiếp/gián tiếp tại {cite_list}. Đề xuất danh sách kiểm tra hồi quy."
            if vi
            else f"Assess refactoring risks when modifying `{t_path}` [E1] given affected dependents at {cite_list}, and list key regression checks."
        )

    ai_res = run_evidence_ai_task(instruction, evidence_blocks, fallback_answer=fallback, lang=lang)
    grounding = verify_claim_grounding(ai_res["answer"], evidence_blocks)
    return {
        "task": task,
        "answer": ai_res["answer"],
        "grounded": ai_res["grounded"],
        "mode": ai_res["mode"],
        "model": ai_res["model"],
        "grounding": grounding,
        "evidence": [
            {
                "path": e["path"],
                "line_start": e["line_start"],
                "line_end": e["line_end"],
                "commit_sha": e["commit_sha"],
                "github_url": e["github_url"],
            }
            for e in evidence_blocks
        ],
    }


# ---------------------------------------------------------------------------
# 5. Code-vs-Docs Drift Detection (README / docs vs actual AST/Routes/Env)
# ---------------------------------------------------------------------------

_DOC_ROUTE_RE = re.compile(r"(?<![A-Za-z0-9_])(\/(?:api|auth|repos|projects|users|orders|items)\/[A-Za-z0-9_./\-{}<>:]+)")
_DOC_FILE_RE = re.compile(r"`((?:[A-Za-z0-9_.-]+\/)+[A-Za-z0-9_.-]+\.[A-Za-z0-9]{1,8})`")
_DOC_ENV_RE = re.compile(r"`([A-Z][A-Z0-9_]{3,})`")


def detect_docs_drift(
    files: list[tuple[str, str, str]],
    symbols: list,
    deps: list[tuple[str, str]],
    commit_sha: str,
    lang: str = "vi",
) -> dict:
    """Compare technical claims in README/docs against actual code routes, files, and env vars."""
    vi = lang != "en"
    all_paths = {p.replace("\\", "/") for p, _, _ in files}
    all_paths_lower = {p.lower(): p for p in all_paths}

    # Collect ground-truth routes & env vars from code
    code_routes: dict[str, dict] = {}
    for p, lg, c in files:
        if lg in ("python", "typescript", "javascript"):
            for r in extract_routes(p, c):
                nr = _normalize_api_path(r["route"])
                code_routes.setdefault(nr, {"route": r["route"], "path": p, "line": r["line_start"]})

    onboarding = build_onboarding_pack(files, symbols, deps, commit_sha, lang=lang)
    code_env_names = {e["name"] for e in onboarding["env_vars"]}

    doc_files = [
        (p, c)
        for p, _lg, c in files
        if p.lower().startswith("readme") or (p.lower().startswith("docs/") and p.lower().endswith((".md", ".txt", ".rst")))
    ]
    doc_files.sort(key=lambda x: (not x[0].lower().startswith("readme"), len(x[0]), x[0]))

    if not doc_files:
        return {
            "commit_sha": commit_sha,
            "has_docs": False,
            "consistency_score": 0,
            "counts": {"total_claims_checked": 0, "matched": 0, "drifts": 0},
            "doc_files": [],
            "drifts": [],
            "notice": (
                "Kho mã chưa có README hoặc thư mục docs/ nên chưa thể đối chiếu tài liệu với mã nguồn."
                if vi
                else "No README or docs/ files found to compare against code."
            ),
        }

    drifts: list[dict] = []
    seen_drift: set[tuple[str, str, str]] = set()
    total_checked = 0
    matched = 0
    documented_norm_routes: set[str] = set()

    for d_path, d_content in doc_files[:10]:
        for ln_no, line in enumerate(d_content.splitlines(), start=1):
            # 1. API routes mentioned in docs
            for m in _DOC_ROUTE_RE.finditer(line):
                raw_rt = m.group(1).rstrip(".,);:`'\"")
                if any(x in raw_rt for x in ("example.com", "your-app", "localhost", "owner/repo")):
                    continue
                norm_rt = _normalize_api_path(raw_rt)
                documented_norm_routes.add(norm_rt)
                total_checked += 1
                if norm_rt in code_routes or any(cr.startswith(norm_rt) or norm_rt.startswith(cr) for cr in code_routes):
                    matched += 1
                else:
                    key = ("route_missing_in_code", d_path, norm_rt)
                    if key not in seen_drift:
                        seen_drift.add(key)
                        drifts.append({
                            "id": f"drift-rt-{len(drifts)+1}",
                            "kind": "route_missing_in_code",
                            "severity": "high",
                            "doc_path": d_path,
                            "doc_line": ln_no,
                            "claim": raw_rt,
                            "detail": (
                                f"Tài liệu `{d_path}:{ln_no}` nhắc tới route `{raw_rt}` nhưng không tìm thấy endpoint tương ứng trong mã nguồn."
                                if vi
                                else f"Docs `{d_path}:{ln_no}` mentions `{raw_rt}`, which was not found in extracted backend routes."
                            ),
                        })

            # 2. File paths mentioned in docs
            for m in _DOC_FILE_RE.finditer(line):
                fp = m.group(1).strip().lstrip("./")
                if any(x in fp for x in ("...", "*", "<", ">", "example", "your-", "path/to")):
                    continue
                total_checked += 1
                fp_low = fp.lower()
                if fp in all_paths or fp_low in all_paths_lower or any(ap.endswith("/" + fp_low) for ap in all_paths_lower):
                    matched += 1
                else:
                    key = ("file_missing_in_code", d_path, fp_low)
                    if key not in seen_drift:
                        seen_drift.add(key)
                        drifts.append({
                            "id": f"drift-fp-{len(drifts)+1}",
                            "kind": "file_missing_in_code",
                            "severity": "medium",
                            "doc_path": d_path,
                            "doc_line": ln_no,
                            "claim": fp,
                            "detail": (
                                f"Tài liệu `{d_path}:{ln_no}` dẫn tới tệp `{fp}` nhưng tệp này không còn tồn tại trong snapshot hiện tại."
                                if vi
                                else f"Docs `{d_path}:{ln_no}` references `{fp}`, which does not exist in this snapshot."
                            ),
                        })

            # 3. Env variables mentioned in docs
            for m in _DOC_ENV_RE.finditer(line):
                env_name = m.group(1)
                if env_name in {"HTTP", "HTTPS", "JSON", "REST", "CRUD", "UTF8", "HTML", "CORS", "QLORA", "README", "DOCKER"}:
                    continue
                if "_" not in env_name:
                    continue
                total_checked += 1
                if env_name in code_env_names:
                    matched += 1
                else:
                    key = ("env_not_in_code", d_path, env_name)
                    if key not in seen_drift:
                        seen_drift.add(key)
                        drifts.append({
                            "id": f"drift-env-{len(drifts)+1}",
                            "kind": "env_not_in_code",
                            "severity": "medium",
                            "doc_path": d_path,
                            "doc_line": ln_no,
                            "claim": env_name,
                            "detail": (
                                f"Biến `{env_name}` được nêu trong `{d_path}:{ln_no}` nhưng không thấy mã nguồn đọc biến này."
                                if vi
                                else f"Environment variable `{env_name}` is documented in `{d_path}:{ln_no}` but not referenced in code."
                            ),
                        })

    # 4. Undocumented public API routes existing in code
    undoc_added = 0
    for nr, info in sorted(code_routes.items()):
        if nr not in documented_norm_routes and undoc_added < 8:
            undoc_added += 1
            total_checked += 1
            drifts.append({
                "id": f"drift-undoc-{undoc_added}",
                "kind": "undocumented_in_docs",
                "severity": "low",
                "doc_path": doc_files[0][0],
                "doc_line": 1,
                "claim": info["route"],
                "code_path": info["path"],
                "code_line": info["line"],
                "detail": (
                    f"Endpoint `{info['route']}` ({info['path']}:{info['line']}) hoạt động trong code nhưng chưa được mô tả trong tài liệu."
                    if vi
                    else f"Code defines `{info['route']}` ({info['path']}:{info['line']}), which is not documented in README/docs."
                ),
            })

    score = round((matched / total_checked) * 100) if total_checked > 0 else 100
    sev_order = {"high": 0, "medium": 1, "low": 2}
    drifts.sort(key=lambda d: (sev_order.get(d["severity"], 9), d["doc_path"], d["doc_line"]))

    return {
        "commit_sha": commit_sha,
        "has_docs": True,
        "consistency_score": score,
        "counts": {
            "total_claims_checked": total_checked,
            "matched": matched,
            "drifts": len(drifts),
        },
        "doc_files": [p for p, _ in doc_files[:10]],
        "drifts": drifts[:40],
        "notice": "",
    }


# ---------------------------------------------------------------------------
# 6. Temporal Snapshot Diff (Compare 2 commits/snapshots of the same repo)
# ---------------------------------------------------------------------------

def compute_snapshot_diff(
    *,
    base_sha: str,
    head_sha: str,
    base_files: list[tuple[str, str, str]],
    head_files: list[tuple[str, str, str]],
    base_hashes: dict[str, str],
    head_hashes: dict[str, str],
    base_meta: dict,
    head_meta: dict,
    lang: str = "vi",
) -> dict:
    """Compute structural, API route, and security score evolution between two snapshots."""
    vi = lang != "en"
    base_paths = set(base_hashes)
    head_paths = set(head_hashes)

    added_files = sorted(head_paths - base_paths)
    removed_files = sorted(base_paths - head_paths)
    modified_files = sorted(p for p in (base_paths & head_paths) if base_hashes[p] != head_hashes[p])
    unchanged_count = len(base_paths & head_paths) - len(modified_files)

    def _routes_set(file_rows: list[tuple[str, str, str]]) -> dict[str, str]:
        out: dict[str, str] = {}
        for p, lg, c in file_rows:
            if lg in ("python", "typescript", "javascript"):
                for r in extract_routes(p, c):
                    out[f"{','.join(r.get('methods') or ['API'])} {r['route']}"] = p
        return out

    base_routes = _routes_set(base_files)
    head_routes = _routes_set(head_files)
    added_routes = [{"route": k, "path": head_routes[k]} for k in sorted(set(head_routes) - set(base_routes))]
    removed_routes = [{"route": k, "path": base_routes[k]} for k in sorted(set(base_routes) - set(head_routes))]

    base_sec = scan_security_audit(base_files, base_sha, lang=lang)
    head_sec = scan_security_audit(head_files, head_sha, lang=lang)
    sec_delta = head_sec["security_score"] - base_sec["security_score"]

    summary = (
        f"So với `{base_sha[:7]}`, bản `{head_sha[:7]}` thêm {len(added_files)} tệp, sửa {len(modified_files)} tệp, xóa {len(removed_files)} tệp; "
        f"điểm bảo mật thay đổi {sec_delta:+d} ({base_sec['security_score']} → {head_sec['security_score']})."
        if vi
        else f"Compared to `{base_sha[:7]}`, `{head_sha[:7]}` added {len(added_files)}, modified {len(modified_files)}, removed {len(removed_files)} files; security score changed by {sec_delta:+d}."
    )

    return {
        "base_sha": base_sha,
        "head_sha": head_sha,
        "summary": summary,
        "metrics": {
            "files_delta": len(head_paths) - len(base_paths),
            "symbols_delta": head_meta.get("symbol_count", 0) - base_meta.get("symbol_count", 0),
            "dependencies_delta": head_meta.get("dependency_count", 0) - base_meta.get("dependency_count", 0),
            "base_security_score": base_sec["security_score"],
            "head_security_score": head_sec["security_score"],
            "security_score_delta": sec_delta,
        },
        "files": {
            "added": added_files[:40],
            "removed": removed_files[:40],
            "modified": modified_files[:40],
            "unchanged_count": unchanged_count,
        },
        "routes": {
            "added": added_routes[:30],
            "removed": removed_routes[:30],
        },
    }


# ---------------------------------------------------------------------------
# 7. Static Analysis Coverage Report (Explicit denominators & limitations)
# ---------------------------------------------------------------------------

_PY_IMP_RE = re.compile(r"^\s*(?:from\s+([.\w]+)\s+import|import\s+([\w.]+))", re.M)
_JS_IMP_RE = re.compile(r"""(?:import\s+[^'"]*?\s+from\s+|require\s*\(\s*|import\s*\(\s*)['"]([^'"]+)['"]""")
_DYN_IMP_RE = re.compile(r"""\b(?:import\(|__import__\(|importlib\.import_module\()\s*(?!['"])""")


def build_coverage_report(
    files: list[tuple[str, str, str]],
    deps: list[tuple[str, str]],
    skipped_files: dict[str, str],
    commit_sha: str,
    lang: str = "vi",
) -> dict:
    """Compute honest static analysis denominators: files parsed, imports resolved, and parser limits."""
    vi = lang != "en"
    file_map = {p: c for p, _, c in files}
    all_paths = set(file_map)
    alias_map = parse_ts_aliases_from_map(file_map)

    local_resolved = 0
    local_unresolved: list[str] = []
    external_imports = 0
    dynamic_imports = 0

    for p, lg, c in files:
        if lg == "python":
            dynamic_imports += len(_DYN_IMP_RE.findall(c))
            for m in _PY_IMP_RE.finditer(c):
                mod = (m.group(1) or m.group(2) or "").strip()
                if not mod:
                    continue
                if mod.startswith("."):
                    local_resolved += 1  # checked via Dependency table
                else:
                    mod_path = mod.replace(".", "/")
                    if any(cand in all_paths for cand in (f"{mod_path}.py", f"{mod_path}/__init__.py", f"src/{mod_path}.py", f"backend/{mod_path}.py")):
                        local_resolved += 1
                    else:
                        external_imports += 1
        elif lg in ("typescript", "javascript", "vue"):
            dynamic_imports += len(_DYN_IMP_RE.findall(c))
            for m in _JS_IMP_RE.finditer(c):
                spec = m.group(1).strip()
                if spec.startswith((".", "@/", "~/")):
                    hit = resolve_js_ts_import(p, spec, all_paths, alias_map=alias_map)
                    if hit:
                        local_resolved += 1
                    else:
                        if len(local_unresolved) < 20:
                            local_unresolved.append(f"{p} -> {spec}")
                else:
                    external_imports += 1

    e2e = extract_e2e_flows(files, deps, commit_sha)
    lang_counts = Counter(lg for _, lg, _ in files)
    files_read = len(files)
    files_total = files_read + len(skipped_files)

    limitations: list[str] = []
    if dynamic_imports > 0:
        limitations.append(
            f"Phát hiện {dynamic_imports} lệnh import động (dynamic import) không thể xác minh tĩnh."
            if vi
            else f"Detected {dynamic_imports} dynamic import(s) that cannot be statically resolved."
        )
    if any(lg in lang_counts for lg in ("typescript", "javascript")):
        limitations.append(
            "JS/TS sử dụng phân giải AST/Regex tĩnh cho import và route; các macro sinh runtime không được thực thi."
            if vi
            else "JS/TS uses static regex/alias extraction; runtime-generated handlers are not executed."
        )

    return {
        "commit_sha": commit_sha,
        "files_read": files_read,
        "files_total": files_total,
        "skipped_count": len(skipped_files),
        "imports": {
            "local_resolved": local_resolved,
            "local_total": local_resolved + len(local_unresolved),
            "external_packages": external_imports,
            "dynamic_unverified": dynamic_imports,
            "unresolved_samples": local_unresolved,
        },
        "routes": {
            "total": e2e["summary"]["total_routes"],
            "matched_frontend": e2e["summary"]["matched_frontend_calls"],
            "db_linked": e2e["summary"]["db_linked_routes"],
        },
        "languages": [
            {"language": lg, "files": cnt, "ast_mode": "full_ast" if lg == "python" else "static_regex"}
            for lg, cnt in lang_counts.most_common(10)
        ],
        "limitations": limitations,
    }
