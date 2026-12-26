"""Snapshot facts shared by project views and exports. No execution of uploaded code."""
import re
from collections import Counter, defaultdict
from hashlib import blake2s
from pathlib import PurePosixPath as Path
from types import SimpleNamespace

from .architecture_layers import classify_architecture_layers, display_language, infer_file_language
from .flow_graph import java_imports
from .erd_extractor import extract_erd_from_files

ROUTE = re.compile(
    r"""@(?:WebServlet|(?:Get|Post|Delete|Put|Patch|Request)Mapping)\s*\(\s*(?:(?:urlPatterns?|value|path)\s*=\s*\{?)?\s*["']([^"']+)"""
    r"""|(?:@\w+|app|router|server|api)\.(get|post|put|patch|delete|route)\s*\(\s*["']([^"']+)"""
    r"""|\[(HttpGet|HttpPost|HttpPut|HttpDelete|HttpPatch|Route)\s*\(\s*["']([^"']+)["']\s*\)\]""", re.I)
PHP_ROUTER = re.compile(
    r"""(?:\$router->(?:add|get|post|put|patch|delete)|Route::(?:get|post|put|patch|delete|any))\s*\(\s*['"]([^'"]+)['"]\s*,\s*(?:\[\s*([A-Za-z_\\][A-Za-z0-9_\\]*)::class\s*,\s*['"]([A-Za-z_]\w*)['"]\s*\]|['"]([A-Za-z_\\][A-Za-z0-9_\\]*)['"]\s*,\s*['"]([A-Za-z_]\w*)['"])""",
    re.I,
)
PHP_REQ = re.compile(r"""\b(?:require_once|require|include_once|include)\b[^;\n]*['"]([./\w-]+\.php)['"]""", re.I)
SQL = re.compile(r"\b(?:FROM|JOIN|UPDATE|INSERT\s+INTO|DELETE\s+FROM)\s+[\x60\"\[]?([\w.]+)", re.I)
VIEW = re.compile(r"""\b(?:render|render_template|getRequestDispatcher|TemplateResponse|view)\s*\(\s*["']/?([\w./-]+)["']""")
LANGS = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".ts": "typescript", ".tsx": "tsx",
    ".java": "java", ".go": "go", ".cs": "csharp", ".cpp": "cpp", ".cc": "cpp", ".c": "c",
    ".php": "php", ".phtml": "php", ".rs": "rust", ".rb": "ruby", ".kt": "kotlin",
    ".swift": "swift", ".dart": "dart", ".scala": "scala", ".lua": "lua",
}
FUN = {"function_definition","function_declaration","method_declaration","method_definition","function_item","arrow_function"}
BRANCH = {"if_statement","for_statement","while_statement","do_statement","enhanced_for_statement",
          "except_clause","catch_clause","conditional_expression","ternary_expression","elif_clause",
          "switch_case","case_clause","for_in_statement","if_expression","for_expression","while_expression"}
TECH = {
    "FastAPI": r"\bfrom fastapi\b",
    "Java Servlet": r"(?:javax|jakarta)\.servlet",
    "Spring Security": r"springframework\.security",
    "React": r"""from ['"]react['"]""",
    "Next.js": r"""from ['"]next/""",
    "Vue": r"""from ['"]vue['"]""",
    "SQLite": r"\b(?:import sqlite3|sqlite:)",
    "Express": r"""['"]express['"]""",
    "SQLAlchemy": r"\bsqlalchemy\b",
    "Flask": r"from flask ",
    "Django": r"\bfrom django\b",
    "Laravel": r"\bIlluminate\\",
    "PHP": r"<\?php\b",
    "Bootstrap": r"\bbootstrap(?:\.min)?\.(?:css|js)\b",
    "Tailwind CSS": r"\btailwindcss\b",
    "C# WinForms": r"\bSystem\.Windows\.Forms\b",
    "ASP.NET Core": r"\bMicrosoft\.AspNetCore\b",
    "SQL Server": r"\b(?:System\.Data\.SqlClient|SqlConnection|Microsoft\.Data\.SqlClient)\b",
    "PostgreSQL": r"\bpostgresql\b",
    "MySQL": r"\b(?:mysql|new\s+PDO\s*\(\s*['\"]mysql)",
    "Maven": r"maven.apache.org/POM",
}
TECH_EXTS = {
    "FastAPI": {".py"},
    "Java Servlet": {".java"},
    "Spring Security": {".java", ".kt", ".xml", ".properties", ".yml", ".yaml"},
    "React": {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".json"},
    "Vue": {".js", ".ts", ".vue", ".mjs", ".json"},
    "SQLite": {".py", ".js", ".ts", ".java", ".cs", ".php", ".go", ".sql", ".env", ".yml", ".yaml", ".ini"},
    "Express": {".js", ".ts", ".mjs", ".cjs", ".json"},
    "SQLAlchemy": {".py"},
    "Flask": {".py"},
    "Django": {".py"},
    "Laravel": {".php"},
    "PHP": {".php", ".phtml"},
    "Bootstrap": {".html", ".htm", ".css", ".scss", ".js", ".ts", ".jsx", ".tsx", ".php", ".jsp", ".cshtml", ".json"},
    "Tailwind CSS": {".css", ".scss", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".json"},
    "C# WinForms": {".cs", ".csproj", ".vb"},
    "ASP.NET Core": {".cs", ".csproj", ".cshtml", ".razor"},
    "SQL Server": {".cs", ".csproj", ".sql", ".json", ".config", ".xml"},
    "PostgreSQL": {".py", ".js", ".ts", ".java", ".cs", ".php", ".go", ".sql", ".yml", ".yaml", ".env", ".example", ".toml", ".ini", ".json"},
    "MySQL": {".py", ".js", ".ts", ".java", ".cs", ".php", ".go", ".sql", ".yml", ".yaml", ".env", ".example", ".ini", ".json"},
    "Maven": {".xml"},
}
AUX_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|specs?|fixtures?|benchmarks?|experiments?|research|docs?|samples?|examples?|[a-z0-9_.-]*-demo|demo)(?:/|$)"
    r"|(?:^|/)(?:test_[^/]+|[^/]+_test\.(?:py|go)|[^/]+\.(?:test|spec)\.[^/]+|upgrade_progress\.md)$",
    re.I,
)
REGEX_DEF_LINE_RE = re.compile(r"""^\s*(?:["'][^"']+["']\s*:\s*r?["']|r["']|\\b\(|(?:re\.search|re\.compile)\s*\()""")


def _is_aux_path(p: str) -> bool:
    norm = p.replace("\\", "/").lstrip("./")
    return bool(AUX_PATH_RE.search(norm)) or norm.lower().endswith(".ipynb")


def _looks_like_pattern_literal(line: str) -> bool:
    stripped = line.lstrip()
    return stripped.startswith(("#", "//", "*")) or bool(REGEX_DEF_LINE_RE.search(stripped))
ADVICE = {
    "Hàm dài":("Khó kiểm tra từng giai đoạn xử lý", "Tách khối kiểm tra điều kiện và thao tác dữ liệu thành hàm có tên."),
    "Tệp lớn":("Khó tìm nơi thay đổi", "Tách các nhóm hàm cùng trách nhiệm sang mô-đun riêng."),
    "Độ phức tạp":("Nhiều nhánh độc lập cần kiểm thử", "Tách nhánh theo nghiệp vụ và bổ sung kiểm thử từng đường đi."),
    "Lồng sâu":("Khó theo dõi điều kiện ngoài", "Đảo điều kiện từ chối để trả về sớm."),
    "Phụ thuộc":("Thay đổi nhiều nơi có thể ảnh hưởng cùng tệp", "Tách các nhóm phụ thuộc theo nhiệm vụ."),
    "Vòng phụ thuộc":("Thứ tự khởi tạo có thể thay đổi kết quả", "Tách phần dùng chung khỏi chu trình bên dưới."),
    "Trùng mã":("Dễ sửa thiếu một bản sao", "So sánh hai khối và trích hàm chung nếu cùng mục đích."),
}


VI_WORDS = {
    "home": "Trang chủ", "product": "Sản phẩm", "products": "Sản phẩm", "cart": "Giỏ hàng",
    "checkout": "Thanh toán", "payment": "Thanh toán", "auth": "Đăng nhập & tài khoản",
    "user": "Người dùng", "users": "Người dùng", "customer": "Khách hàng", "order": "Đơn hàng",
    "orders": "Đơn hàng", "category": "Danh mục", "categories": "Danh mục", "catalog": "Danh mục",
    "catalogs": "Danh mục", "review": "Đánh giá",
    "reviews": "Đánh giá", "banner": "Banner", "contact": "Liên hệ", "dashboard": "Bảng điều khiển",
    "page": "Trang tĩnh", "pages": "Trang tĩnh", "search": "Tìm kiếm", "profile": "Hồ sơ",
    "post": "Bài viết", "posts": "Bài viết", "comment": "Bình luận", "book": "Sách", "course": "Khóa học",
    "lesson": "Bài học", "report": "Báo cáo", "setting": "Cài đặt", "settings": "Cài đặt",
}

_GENERIC_TITLES = {
    "trang chu", "home", "index", "login", "dang nhap", "register", "dang ky",
    "admin", "dashboard", "bang dieu khien", "cart", "gio hang", "checkout",
    "thanh toan", "contact", "lien he", "profile", "ho so", "error", "404",
    "document", "untitled", "react app", "vite app", "vite react", "create next app",
    "next js", "nextjs", "welcome", "hello world", "loading", "readme", "introduction",
    "getting started", "installation", "overview", "about", "test", "app", "web",
}

_GENERIC_UPLOAD_NAMES = {
    "sourcecode", "source", "src", "code", "web", "website", "app", "webapp",
    "project", "duan", "doan", "baitap", "archive", "upload", "uploaded-project",
    "zip", "rar", "main", "master", "repo", "backend", "frontend", "server",
    "uploadedproject", "codesnippet", "client", "demo", "test", "code-snippet", "sample", "final",
}


def _norm_ascii_key(text: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", (text or "").replace("đ", "d").replace("Đ", "D"))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = re.sub(r"\.(?:zip|rar|tar|gz)$", "", s.strip(), flags=re.I)
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def is_generic_upload_name(text: str) -> bool:
    key = _norm_ascii_key(text).replace(" ", "")
    return not key or key in _GENERIC_UPLOAD_NAMES or bool(re.fullmatch(r"job\d+", key))


def _is_meaningful_title(text: str) -> bool:
    cleaned = " ".join((text or "").split()).strip()
    if len(cleaned) < 2 or len(cleaned) > 95:
        return False
    if cleaned.startswith(("<", "{", "$", "/", "http://", "https://")) or "{{" in cleaned or "${" in cleaned:
        return False
    key = _norm_ascii_key(cleaned)
    return bool(key) and not is_generic_upload_name(cleaned) and key not in _GENERIC_TITLES and key not in {"frontend", "backend", "client", "server"}


def _is_admin_or_utility_path(path: str) -> bool:
    low_p = "/" + (path or "").lower().lstrip("/")
    fname = Path(path).name.lower()
    if any(seg in low_p for seg in ("/admin/", "/cart/", "/checkout/", "/auth/", "/login/", "/vendor/", "/node_modules/")):
        return True
    return fname.startswith(("admin_", "admin-", "login", "register", "access_denied", "forgot_", "reset_", "error_"))


def _clean_topic_title(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", raw or "")
    txt = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[([^\]]+)\]\([^)]*\)|[`*_]", r"\1", txt)
    txt = " ".join(txt.split()).strip(" -–—·:•")
    txt = re.sub(r"^(?:xây\s+dựng|phát\s+triển|thiết\s+kế(?:\s+và\s+xây\s+dựng)?)\s+(?=(?:hệ\s+thống|ứng\s+dụng|website|web|phần\s+mềm|cổng|nền\s+tảng)\b)", "", txt, flags=re.I).strip()
    if txt and txt[0].islower():
        txt = txt[0].upper() + txt[1:]
    return txt


def _discover_project_name(
    src: dict[str, str],
    split: dict[str, list[str]],
    heads: list[dict],
    names: list[dict],
    titles: dict[str, dict],
) -> dict | None:
    """Discover a real human-readable project name from layout titles, README topics, manifests, or main forms."""
    candidates: list[tuple[int, int, int, str, dict]] = []

    def add(priority: int, path: str, line: int, label: str, *, weight: int = 1) -> None:
        cleaned = " ".join(re.sub(r"^['\"]|['\"]$", "", label or "").split()).strip()
        if not _is_meaningful_title(cleaned):
            return
        candidates.append((priority, -weight, path.count("/"), path, ref(path, line, cleaned)))

    # 1. Repeated site brand suffix / index prefix in non-admin <title> tags
    suffix_refs: dict[str, list[dict]] = defaultdict(list)
    for t_ref in titles.values():
        if _is_admin_or_utility_path(t_ref["path"]):
            continue
        lbl = t_ref["label"]
        for sep in (" | ", " - ", " — ", " · ", " :: "):
            if sep in lbl:
                left, right = [part.strip() for part in lbl.rsplit(sep, 1)]
                if _is_meaningful_title(right) and 2 <= len(left) <= 45:
                    suffix_refs[right].append(t_ref)
                break
    for t_ref in titles.values():
        if _is_admin_or_utility_path(t_ref["path"]):
            continue
        fname = Path(t_ref["path"]).stem.lower()
        if fname not in ("index", "home", "landing", "main"):
            continue
        lbl = t_ref["label"]
        for sep in (" | ", " - ", " — ", " · ", " :: "):
            if sep in lbl:
                left, _ = [part.strip() for part in lbl.split(sep, 1)]
                if _is_meaningful_title(left) and len(left.split()) <= 5 and left not in suffix_refs:
                    matched_right = [r for k, r in suffix_refs.items() if k.casefold() == left.casefold()]
                    if matched_right:
                        suffix_refs[left].append(t_ref)
                break

    for brand, refs_list in suffix_refs.items():
        if len(refs_list) >= 2:
            # Prefer non-admin majority brand (e.g. "Haneul Korean" across 20 pages over "Haneul Admin")
            add(1, refs_list[0]["path"], refs_list[0]["line_start"], brand, weight=len(refs_list))
        elif len(refs_list) == 1 and len(titles) <= 3:
            left_part = refs_list[0]["label"].rsplit(brand, 1)[0].strip(" |—·:-")
            if left_part and len(left_part.split()) <= 4:
                add(3, refs_list[0]["path"], refs_list[0]["line_start"], brand, weight=1)

    # 2. Layout / Global shell <title> (header.php, _layout.cshtml, index.html, layout.tsx)
    for p, text in src.items():
        if _is_admin_or_utility_path(p):
            continue
        low_p = "/" + p.lower()
        is_layout = any(k in low_p for k in ("/layouts/header", "/layouts/main", "/shared/_layout", "/app/layout.", "/index.html"))
        if is_layout and p in titles:
            add(1, titles[p]["path"], titles[p]["line_start"], titles[p]["label"], weight=5)

    # 3. Framework explicit titles (FastAPI(title=...), APP_NAME, spring.application.name, pom <name>, README topic/H1, WinForms Main)
    for item in names:
        lbl = item["label"]
        src_p = item["path"].lower()
        if src_p.endswith("package.json") and _norm_ascii_key(lbl).replace(" ", "") in _GENERIC_UPLOAD_NAMES:
            continue
        if "/" in lbl and src_p.endswith("composer.json"):
            lbl = lbl.split("/")[-1].replace("-", " ").replace("_", " ").title()
        prio = 1 if src_p.endswith((".py", ".php", ".properties")) else (2 if "pom.xml" in src_p else 4)
        add(prio, item["path"], item["line_start"], lbl, weight=3)

    for p, rows in split.items():
        low_p = p.lower()
        fname = Path(p).name.lower()
        if fname.startswith("readme."):
            topic_added = False
            h1_candidate: tuple[int, str] | None = None
            for ln_no, line in enumerate(rows[:35], 1):
                m_topic = re.match(
                    r"^\s*(?:#{1,4}\s*)?(?:\*\*|__)?(?:đề\s*tài|tên\s*đề\s*tài|tên\s*dự\s*án|dự\s*án|project\s*name|topic)\s*[:：]\s*(.+)$",
                    line.strip(),
                    re.I,
                )
                if m_topic:
                    topic_txt = _clean_topic_title(m_topic.group(1))
                    if _is_meaningful_title(topic_txt):
                        add(1, p, ln_no, topic_txt, weight=4)
                        topic_added = True
                        break
                if h1_candidate is None:
                    m_h1 = re.match(r"^\s*#\s+(.+)$", line)
                    if m_h1:
                        h1_candidate = (ln_no, _clean_topic_title(m_h1.group(1)))
            if h1_candidate and not topic_added:
                ln_no, h_txt = h1_candidate
                is_academic_header = bool(
                    re.search(r"\b(?:đồ\s*án|bài\s*tập|báo\s*cáo|môn\s*học|thực\s*tập|khóa\s*luận|mssv|svth)\b|\b\d{7,}\b", h_txt, re.I)
                )
                add(4 if is_academic_header else 2, p, ln_no, h_txt, weight=2)
        elif fname == "pom.xml":
            for ln_no, line in enumerate(rows[:40], 1):
                m_nm = re.search(r"<name>([^<${}]{2,80})</name>", line)
                if m_nm:
                    add(2, p, ln_no, m_nm.group(1), weight=3)
                    break
        elif fname in (".env.example", ".env.sample", "application.properties", "application.yml"):
            for ln_no, line in enumerate(rows[:60], 1):
                m_app = re.search(r"(?:APP_NAME|APP_TITLE|spring\.application\.name)\s*[:=]\s*['\"]?([^'\"\r\n#]{2,80})", line)
                if m_app:
                    add(2, p, ln_no, m_app.group(1), weight=3)
                    break
        elif low_p.endswith((".php", ".html", ".cshtml", ".jsp")) and any(k in f"/{low_p}" for k in ("/layouts/", "/partials/", "/shared/")) and not _is_admin_or_utility_path(p):
            for ln_no, line in enumerate(rows[:120], 1):
                m_og = re.search(r'<meta\b[^>]*property=["\']og:site_name["\'][^>]*content=["\']([^"\']{2,80})["\']', line, re.I)
                if m_og:
                    add(2, p, ln_no, m_og.group(1), weight=3)
                m_brand = re.search(r'(?:navbar-brand|brand-name|site-title)[^>]*>(?:\s*<[^>]+>)*\s*([^<{$]{2,60})', line, re.I)
                if m_brand:
                    add(3, p, ln_no, m_brand.group(1), weight=2)
        elif fname in ("frmmain.designer.cs", "formmain.designer.cs", "mainform.designer.cs", "frmmain.cs", "formmain.cs"):
            for ln_no, line in enumerate(rows[:180], 1):
                m_txt = re.search(r'\bthis\.Text\s*=\s*"([^"]{2,80})"', line)
                if m_txt and not re.match(r"^(?:frm|form)\w+$", m_txt.group(1), re.I):
                    add(2, p, ln_no, m_txt.group(1), weight=3)
                    break

    # 4. Fallback to homepage/index title (excluding admin & generic words)
    for h_ref in heads:
        if not _is_admin_or_utility_path(h_ref["path"]):
            lbl = h_ref["label"]
            for sep in (" | ", " - ", " — ", " · ", " :: "):
                if sep in lbl:
                    left, right = [part.strip() for part in lbl.split(sep, 1)]
                    if _is_meaningful_title(left) and len(left.split()) <= 4 and any(k.casefold() == left.casefold() for k in suffix_refs):
                        lbl = left
                    break
            add(4, h_ref["path"], h_ref["line_start"], lbl, weight=1)
            break

    # 5. Fallback to explicit DB_NAME / CREATE DATABASE if still generic
    for p, rows in split.items():
        if p.lower().endswith((".php", ".sql", ".py", ".cs", ".env.example")):
            for ln_no, line in enumerate(rows[:80], 1):
                m_db = re.search(r"""(?:define\(\s*['"]DB_NAME['"]\s*,\s*['"]|CREATE\s+DATABASE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`"']?)([A-Za-z][A-Za-z0-9_]{2,40})""", line, re.I)
                if m_db:
                    raw_db = re.sub(r"(?:_db|_database|db)$", "", m_db.group(1), flags=re.I)
                    if raw_db.lower() not in {"mysql", "postgres", "postgresql", "sqlite", "test", "main", "data", "master"} and len(raw_db) >= 3:
                        add(5, p, ln_no, raw_db.replace("_", " ").replace("-", " ").title())
                        break

    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    priority, _, _, _, evidence = candidates[0]
    return {**evidence, "strong_title": priority <= 1}


def controller_label(stem):
    """Readable Vietnamese feature name from a controller class name (ProductController -> Sản phẩm)."""
    base = re.sub(r"(?:Controller|Servlet)$", "", stem) or stem
    admin = base.startswith("Admin") and len(base) > 5
    if admin:
        base = base[5:]
    words = re.findall(r"[A-Z][a-z0-9]*|[a-z0-9]+", base) or [base]
    text = " ".join(VI_WORDS.get(w.lower(), w) for w in words)
    text = text[:1].upper() + text[1:]
    return ("Quản trị · " + text) if admin else text


def ref(path, line, label, end=None):
    return dict(path=path, line_start=line, line_end=end or line, label=label)


def functions(parser, text):
    root = parser.parse(text.encode()).root_node
    todo = [root]
    while todo:
        node = todo.pop()
        todo.extend(reversed(node.named_children))
        if node.type not in FUN or node.has_error:
            continue
        name = node.child_by_field_name("name")
        if name is None and node.parent:
            name = node.parent.child_by_field_name("name")
        if name is None:
            continue
        depth = 0
        decisions = 1
        stack = [(node, 0)]
        while stack:
            item, level = stack.pop()
            if item != node and item.type in FUN:
                continue
            if item.type in BRANCH:
                decisions += 1
                level += 1
            elif item.type in ("&&","||","and","or","case"):
                decisions += 1
            depth = max(depth, level)
            stack.extend((child, level) for child in item.children)
        yield name.text.decode(), node.start_point.row+1, node.end_point.row+1, decisions, depth


def strongly_connected(adj):
    """Iterative Tarjan, O(V + E), including vertices that only occur as targets."""
    index, low, pending, active = {}, {}, [], set()
    for root in adj:
        if root in index:
            continue
        frames = [(root, iter(adj[root]))]
        while frames:
            node, children = frames[-1]
            if node not in index:
                index[node] = low[node] = len(index)
                pending.append(node)
                active.add(node)
            child = next(children, None)
            if child is not None:
                if child not in index:
                    frames.append((child, iter(adj.get(child, ()))))
                elif child in active:
                    low[node] = min(low[node], index[child])
                continue
            frames.pop()
            if frames:
                parent = frames[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    member = pending.pop()
                    active.remove(member)
                    component.append(member)
                    if member == node:
                        break
                yield component


def cycles(adj):
    """One verifiable closed path per cyclic component, not every possible cycle."""
    for component in strongly_connected(adj):
        if len(component) == 1 and component[0] not in adj.get(component[0], ()):
            continue
        members = set(component)
        internal = {p: [q for q in adj.get(p, ()) if q in members] for p in component}
        yield next(_cycle_paths(internal))


def _cycle_paths(adj):
    """Iterative DFS. Emit actual back-edge paths, not reachability guesses."""
    done, active = set(), {}
    for start in adj:
        if start in done:
            continue
        stack = [(start,iter(adj[start]))]
        active[start] = 0
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                stack.pop()
                done.add(node)
                del active[node]
            elif child in active:
                yield [p for p,_ in stack[active[child]:]] + [child]
            elif child not in done:
                active[child] = len(stack)
                stack.append((child,iter(adj.get(child, ()))))


def analyze(files, dependencies, project, skipped=None):
    from tree_sitter_language_pack import get_parser
    src = {p: t for p, _, t in files}
    split = {p: t.splitlines() for p, t in src.items()}
    languages = {p: infer_file_language(p, lg) for p, lg, _ in files}
    has_primary_code = any(not _is_aux_path(p) and Path(p).suffix.lower() in LANGS for p, _, _ in files)
    def is_noise(p: str) -> bool:
        return has_primary_code and _is_aux_path(p)
    schema_files = [SimpleNamespace(path=p, content=t) for p, t in src.items() if not is_noise(p)] or [
        SimpleNamespace(path=p, content=t) for p, t in src.items()
    ]
    schema = extract_erd_from_files(schema_files)
    table_index = {row["name"].casefold(): row for row in schema["tables"]}
    roles = {}
    entry_points = []
    loc, folders = Counter(), Counter()
    edges, issues, routes, symbols, tools, commands = [], [], [], [], {}, []
    servlet_names = {}
    php_router_routes: list[tuple[str, int, str, str, str]] = []
    parsers, blocks, names, titles = {}, {}, [], {}
    unmeasured, seen, heads = [], set(), []
    imports = defaultdict(dict)
    defs = defaultdict(list)
    links = defaultdict(list)
    class_file_index: dict[str, list[str]] = defaultdict(list)
    for p in src:
        class_file_index[Path(p).stem.casefold()].append(p)

    def edge(p,q,kind,n,reason):
        key=(p,q,kind,n)
        if p!=q and p in src and q in src and key not in seen:
            seen.add(key)
            edges.append(dict(source=p,target=q,kind=kind,line=n,reason=reason))

    def warn(kind, where, value, limit, evidence=None):
        if value > limit:
            issues.append(dict(kind=kind, where=where, value=value, limit=limit,
                severity="Cao" if value>limit*2 else "Vừa", language=languages[where["path"]],
                risk=ADVICE[kind][0],fix=ADVICE[kind][1],evidence=evidence or []))

    for p, raw_lg, text in files:
        lg = languages[p]
        path = Path(p)
        ext = path.suffix.lower()
        rows = split[p]
        loc[display_language(lg) if lg != "text" else "Text"] += len(rows)
        folders[str(path.parent)] += 1
        if is_noise(p):
            continue
        warn("Tệp lớn", ref(p, 1, path.name, len(rows)), len(rows), 500)
        if ext in LANGS and len(text) < 600000:
            lang = LANGS[ext]
            if lang not in parsers:
                try:
                    parsers[lang] = get_parser(lang)
                except (ValueError, LookupError):
                    parsers[lang] = None
            if parsers[lang] is not None:
                for fn, first, last, cc, depth in functions(parsers[lang], text):
                    sym = ref(p, first, fn, last)
                    defs[p].append(sym)
                    symbols.append(sym)
                    warn("Hàm dài", sym, last - first + 1, 60)
                    warn("Độ phức tạp", sym, cc, 10)
                    warn("Lồng sâu", sym, depth, 4)
            if not defs[p]:
                unmeasured.append(p)
            previous=-9
            for i in range(len(rows)-7):
                if i <= previous+7:
                    continue
                chunk=[x.strip() for x in rows[i:i+8]]
                if sum(bool(x) and not x.startswith(("import ","//","#","*","from ")) for x in chunk)<6:
                    continue
                code="\n".join(chunk)
                if len(code)<150:
                    continue
                # Compare token sequences across whitespace changes while preserving literal text.
                tokens = re.findall(r"""'[^'\n]*'|"[^"\n]*"|\w+|[^\w\s]""", code)
                key=(lg, blake2s("\0".join(tokens).encode(),digest_size=16).digest())
                if key in blocks:
                    q,j=blocks[key]
                    if p!=q or i>=j+8:
                        warn("Trùng mã",ref(p,i+1,path.name,i+8),8,7,[ref(q,j+1,Path(q).name,j+8)])
                        previous=i
                elif len(blocks)<150000:
                    blocks[key]=(p,i)
        else:
            unmeasured.append(p)

        if path.name=="pom.xml" and "<packaging>war</packaging>" in text:
            entry_points.append(ref(p,text[:text.index("<packaging>war")].count("\n")+1,"mvn package · đóng gói WAR, triển khai bằng máy chủ Servlet tương thích"))
        if ext==".java":
            for annotation in re.finditer(r"@WebServlet\s*\(([^)]{1,1500})\)",text):
                urls=re.search(r"(?:urlPatterns|value)\s*=\s*(.*)",annotation[1],re.S)
                servlet_name=re.search(r"\bname\s*=\s*['\"]([^'\"]+)['\"]",annotation[1])
                annotation_line=text.count("\n",0,annotation.start())+1
                for url in re.findall(r'"(/[^"]*)"',urls[1] if urls else annotation[1]):
                    routes.append((p,annotation_line,url,"@WebServlet"))
                    if servlet_name:
                        servlet_names[(p,annotation_line,url)]=servlet_name[1]
        for n,line in enumerate(rows,1):
            if len(line)>8192 or line.lstrip().startswith(("//","*","# ")):
                continue
            if ext in LANGS:
                for role in re.findall(r"""(?:hasRole|hasAuthority|isUserInRole|RolesAllowed)\s*\(\s*["']([\w.-]+)["']""",line):
                    roles.setdefault(role,ref(p,n,role))
            if ext in (".html",".jsp",".vue",".tsx",".jsx",".php",".cshtml",".razor"):
                title=re.search(r"<(?:title|h1)[^>]*>([^<{$]{3,120})<",line,re.I)
                if not title and ext == ".php" and "<title>" in line.lower():
                    m_t = re.search(r"['\"]([^'\"]{4,120})['\"]\s*\?>\s*</title>", line, re.I)
                    if m_t:
                        title = m_t
                if title:
                    titles.setdefault(p,ref(p,n,title[1].strip()))
                    is_subpage = _is_admin_or_utility_path(p)
                    if path.stem in ("index","home","landing","page","header") and not is_subpage:
                        heads.append(titles[p])
            if ext == ".php":
                for pm in PHP_ROUTER.finditer(line):
                    r_url = pm.group(1)
                    r_ctrl = (pm.group(2) or pm.group(4) or "").strip()
                    r_meth = (pm.group(3) or pm.group(5) or "").strip()
                    if r_url.startswith("/") and r_ctrl and r_meth:
                        php_router_routes.append((p, n, r_url, r_ctrl, r_meth))
                for rm in PHP_REQ.finditer(line):
                    inc = rm.group(1).lstrip("./").lstrip("/")
                    hits = [q for q in src if q == inc or q.endswith("/" + inc)]
                    if len(hits) == 1 and hits[0] != p:
                        imports[p][hits[0]] = ref(p, n, Path(hits[0]).name)
                        edge(p, hits[0], "import", n, "require · " + Path(hits[0]).name)
            if path.name in ("pom.xml","package.json","composer.json") or ext in (".py", ".php"):
                match=re.search(r'<artifactId>([^<]+)</artifactId>|"name"\s*:\s*"([^"]+)"|FastAPI\(.*?title="([^"]+)"|define\(\s*[\'"](?:APP_NAME|SITE_NAME|APP_TITLE)[\'"]\s*,\s*[\'"]([^\'"]+)[\'"]',line)
                if match:
                    names.append(ref(p,n,next(x for x in match.groups() if x)))
            if not _looks_like_pattern_literal(line) and re.search(r"\b(?:uvicorn [\w.]+:\w+|npm (?:ci|install|run \w+)|python manage.py runserver|mvn (?:package|install)|php -S [\w.:]+)\b",line):
                cmd=re.search(r"\b(?:uvicorn [\w.]+:\w+|npm (?:ci|install|run \w+)|python manage.py runserver|mvn (?:package|install)|php -S [\w.:]+)\b",line)
                commands.append(ref(p,n,cmd[0]))
            if not _looks_like_pattern_literal(line):
                for name,regex in TECH.items():
                    allowed = TECH_EXTS.get(name)
                    if name not in tools and (not allowed or ext in allowed) and re.search(regex,line,re.I):
                        tools[name]=ref(p,n,name)
            if ext==".jsp":
                tools.setdefault("JSP",ref(p,n,"JSP"))
            if ext in LANGS:
                for match in ROUTE.finditer(line):
                    url=match[1] or match[3] or match[5]
                    verb_raw = match[2] or match[4] or match[0].split("(")[0]
                    if url and url.startswith("/") and not match[0].startswith("@WebServlet"):
                        routes.append((p,n,url,verb_raw))
            for link in re.finditer(r"""(?:action|href|url)\s*=\s*["'](?:\$\{[^}]+\})?(/[\w./-]+)|(?:fetch|axios\.\w+)\(\s*["'\x60](/[\w./-]+)""",line):
                links[link[1] or link[2]].append((p,n, bool(link[2])))

    for p,q,n in java_imports(src):
        imports[p][q]=ref(p,n,Path(q).name)
        edge(p,q,"import",n,"import · "+Path(q).name)
    for p,q,kind in dependencies:
        if kind=="import" and q in imports[p]:
            continue
        if p not in src or q not in src or p==q:
            continue
        stem=Path(q).stem
        token=re.compile(r"(?<![\w])"+re.escape(stem)+r"(?![\w])")
        for n,line in enumerate(split[p],1):
            if kind=="import" and re.search(r"\b(import|from|require|using|include)\b",line) and token.search(line):
                imports[p][q]=ref(p,n,Path(q).name)
                break
            if kind!="import" and Path(q).name in line:
                imports[p][q]=ref(p,n,Path(q).name)
                break
        evidence=imports[p].get(q)
        edge(p,q,kind,evidence["line_start"] if evidence else None,kind+" · "+Path(q).name)
    for p,targets in imports.items():
        found=list(targets.values())
        if found:
            warn("Phụ thuộc",found[0],len(found),7,found)
    graph=defaultdict(list)
    for e in edges:
        if e["kind"]=="import" and e["line"]:
            graph[e["source"]].append(e["target"])
    for cycle in cycles(graph):
        evidence=[imports[p][q] for p,q in zip(cycle,cycle[1:])]
        warn("Vòng phụ thuộc",evidence[0],len(evidence),1,evidence)

    # Resolve PHP router declarations ($router->add / Route::get) to real Controller files & AST methods
    php_route_entries: list[tuple[str, int, str, str, list[dict]]] = []
    for rp, rn, r_url, r_ctrl, r_meth in php_router_routes:
        ctrl_rel = r_ctrl.replace("\\", "/").lstrip("/")
        short_ctrl = ctrl_rel.rsplit("/", 1)[-1]
        cands = [q for q in src if q.lower().endswith("/" + ctrl_rel.lower() + ".php") or q.lower() == ctrl_rel.lower() + ".php"]
        if not cands:
            cands = [q for q in class_file_index.get(short_ctrl.casefold(), []) if q.lower().endswith(".php")]
        if len(cands) != 1:
            continue
        cp = cands[0]
        edge(rp, cp, "link", rn, r_url)
        matched_methods = [f for f in defs[cp] if f["label"] == r_meth]
        if matched_methods:
            php_route_entries.append((cp, rn, r_url, "PHP", matched_methods[:1]))
            routes.append((rp, rn, r_url, "PHP"))

    groups={}
    api=set()
    all_route_specs: list[tuple[str, int, str, str, list[dict] | None]] = [
        (p, n, url, verb, None) for p, n, url, verb in routes if verb != "PHP"
    ] + [(cp, rn, r_url, "PHP", mh) for cp, rn, r_url, _, mh in php_route_entries]
    for p, n, url, verb, explicit_handlers in all_route_specs:
        rows = split[p]
        servlet = verb == "@WebServlet"
        servlet_name=servlet_names.get((p,n,url)) if servlet else None
        if servlet_name:
            key=f"servlet:{p}:{servlet_name}"
        if explicit_handlers is not None:
            handlers = explicit_handlers
        else:
            handlers = [f for f in defs[p] if f["label"] in ("doGet","doPost","doPut","doDelete","service")] if servlet else [
                f for f in defs[p] if f["line_start"]<=n<=f["line_end"] or n<f["line_start"]<=n+6][:1]
            if not handlers and not re.search(r"=>|function\s*\(",rows[n-1]):
                continue
        # Keep independent domains separate, merge methods/subroutes on the same resource.
        clean_url = re.sub(r"/index\.php$|\.php$", "", url, flags=re.I) or "/"
        parts=[x for x in clean_url.split("/") if x and not re.fullmatch(r"api|v\d+|:[\w]+|\{.*\}|<.*>",x)]
        key="/".join(parts[:2] if parts and parts[0]=="admin" else parts[:1]) or "/"
        if explicit_handlers is not None:
            key="controller:"+Path(p).stem
        group=groups.setdefault(key,dict(name=key,routes=[],handlers=[],views=[],calls=[],tables=[],
                                         inputs=[],outputs=[],guards=[],errors=[],apis=[]))
        if servlet_name:
            group["_servlet_name"]=servlet_name
        if explicit_handlers is not None:
            group["_controller"]=Path(p).stem
        route_ref_path = p if explicit_handlers is None else next((rp for rp, rn2, u2, _, _ in php_router_routes if rn2 == n and u2 == url), p)
        route=ref(route_ref_path,n,verb+" "+url)
        group["routes"].append(route)
        group["handlers"].extend(handlers)
        browser_calls=links.get(url,[]) if url!="/" else []
        for q,j,is_api in browser_calls:
            if q!=p:
                edge(q,p,"api_call" if is_api else "link",j,url)
                group["views"].append(ref(q,j,"Gọi "+url if is_api else "Liên kết "+url))
        for handler in handlers or [route]:
            first,last=handler["line_start"],handler["line_end"]
            body="\n".join(rows[first-1:last])
            if (re.search(r"/api(?:/|$)|ajax",url,re.I) or any(v[2] for v in browser_calls)
                    or re.search(r"application/json|JSONResponse|@ResponseBody|json_encode\(|return\s+\{",body)
                    or "@RestController" in src[p]):
                method=handler["label"][2:] if servlet else verb
                api.add((method.upper(),url))
                group["apis"].append(ref(route_ref_path,n,method.upper()+" "+url))
            php_var_classes = {
                m.group(1): m.group(2)
                for m in re.finditer(r"\$(\w+)\s*=\s*new\s+([A-Za-z_]\w*)\s*\(", body)
            }
            def scan_sql(q,i,line):
                if re.search(r"\b(?:select|join|insert|update|delete|from)\b",line,re.I):
                    for table in SQL.findall(re.sub(r"(?i)ON\s+DUPLICATE\s+KEY\s+UPDATE","",line)):
                        if table.lower() not in ("import","set","where","the","a") and not line.strip().startswith("from "):
                            match=table_index.get(table.split(".")[-1].casefold())
                            if match:
                                group["tables"].append(ref(q,i,match["name"]))
                                edge(q,match["path"],"query",i,match["name"])
                            elif not table_index and re.search(r"(?i)SELECT\b|DELETE FROM|INSERT INTO|UPDATE .+ SET",line):
                                group["tables"].append(ref(q,i,table))
            for i in range(first,last+1):
                line=rows[i-1].strip()
                if line.startswith(("//","#","*")):
                    continue
                scan_sql(p,i,line)
                for param in re.findall(r"""(?:getParameter|getHeader|args\.get|query_params\.get)\(\s*["']([\w-]+)|\$_(?:GET|POST|REQUEST)\[\s*['"]([\w-]+)['"]\s*\]""",line):
                    pname = param[0] or param[1]
                    if pname:
                        group["inputs"].append(ref(p,i,pname))
                if re.match(r"(?:async )?def ",line) and "()" not in line:
                    group["inputs"].append(ref(p,i,line[:130]))
                for field,pattern in [("guards",r"\bif\s*[( ]"),("errors",r"\b(?:except|catch|raise|throw|sendError|HTTPException|http_response_code)\b"),
                                      ("outputs",r"\b(?:return |sendRedirect|getRequestDispatcher|setContentType|setAttribute|render_template|res\.json|this->render|this->json|echo json_encode|header\(['\"]Location)")]:
                    if re.search(pattern,line):
                        group[field].append(ref(p,i,line[:145]))
                for view in VIEW.findall(line):
                    matches=[q for q in src if q==view or q.endswith("/"+view) or q.endswith("/"+view+".php") or q==view+".php"]
                    if len(matches)==1:
                        q=matches[0]
                        pt = re.search(r"['\"]pageTitle['\"]\s*=>\s*['\"]([^'\"]{2,100})['\"]", "\n".join(rows[max(0, i-1):min(len(rows), i+4)]))
                        v_ref = ref(q, 1, pt.group(1).strip()) if pt else titles.get(q, ref(q, 1, view))
                        if pt:
                            titles.setdefault(q, v_ref)
                        group["views"].append(v_ref)
                        edge(p,q,"render",i,view)
                # PHP model method calls ($modelVar->method())
                for var_name, fn in re.findall(r"\$(\w+)->(\w+)\s*\(", line):
                    klass = php_var_classes.get(var_name)
                    if not klass:
                        continue
                    mcands = [q for q in imports[p] if Path(q).stem.casefold() == klass.casefold()] or [
                        q for q in class_file_index.get(klass.casefold(), []) if q.lower().endswith(".php")
                    ]
                    if len(mcands) != 1:
                        continue
                    mq = mcands[0]
                    cands = [f for f in defs[mq] if f["label"] == fn]
                    if len(cands) == 1:
                        target = cands[0]
                        group["calls"].extend([ref(p, i, f"{klass}->{fn}()"), target])
                        edge(p, mq, "call", i, f"{klass}->{fn}()")
                        for j in range(target["line_start"], target["line_end"] + 1):
                            scan_sql(mq, j, split[mq][j - 1])
                for q in imports[p]:
                    klass=Path(q).stem
                    if not re.search(r"(?:DAO|Dao|Service|Repository|Store|Client|Mapper)$",klass):
                        continue
                    instances=[klass]+re.findall(r"\b"+re.escape(klass)+r"\s+(\w+)\s*[;=,)]",src[p])
                    for owner,fn in re.findall(r"\b(\w+)\.(\w+)\s*\(",line):
                        if owner not in instances:
                            continue
                        candidates=[f for f in defs[q] if f["label"]==fn]
                        if len(candidates)!=1:
                            continue
                        target=candidates[0]
                        group["calls"].extend([ref(p,i,owner+"."+fn+"()"),target])
                        edge(p,q,"call",i,klass+"."+fn+"()")
                        for j in range(target["line_start"],target["line_end"]+1):
                            scan_sql(q,j,split[q][j-1])

    # Evidence-backed 3-layer Desktop / Service modules (e.g. C# WinForms GUI -> BLL -> DAL -> SQL) when no HTTP routes exist
    if not groups:
        bll_files = [
            p for p in sorted(src)
            if defs[p] and any(seg in Path(p).parts[:-1] for seg in ("BLL", "bll", "BUS", "bus", "Services", "services"))
        ]
        for bp in bll_files:
            bll_stem = Path(bp).stem
            entity_key = re.sub(r"[_-]?(?:BLL|BUS|Service)$", "", bll_stem, flags=re.I) or bll_stem
            group = groups.setdefault(
                entity_key,
                dict(name=entity_key, routes=[], handlers=[], views=[], calls=[], tables=[],
                     inputs=[], outputs=[], guards=[], errors=[], apis=[]),
            )
            group["handlers"].extend(defs[bp])
            b_rows = split[bp]
            # Find GUI / Form callers referencing this BLL class
            bll_ref_re = re.compile(r"\b" + re.escape(bll_stem) + r"\.(\w+)\s*\(")
            for qp, qtext in src.items():
                if qp == bp or bll_stem not in qtext:
                    continue
                for qi, qline in enumerate(split[qp], 1):
                    mcall = bll_ref_re.search(qline)
                    if mcall:
                        edge(qp, bp, "call", qi, f"{bll_stem}.{mcall.group(1)}()")
                        group["views"].append(ref(qp, qi, f"{Path(qp).stem} → {bll_stem}.{mcall.group(1)}()"))
                        break
            # Find DAL/DAO calls inside BLL methods & scan their SQL queries
            for handler in defs[bp]:
                for bi in range(handler["line_start"], handler["line_end"] + 1):
                    bline = b_rows[bi - 1].strip()
                    for owner, fn in re.findall(r"\b([A-Za-z_]\w*(?:_DAL|_DAO|DAL|DAO|Repository))\.(\w+)\s*\(", bline):
                        dcands = class_file_index.get(owner.casefold(), [])
                        if len(dcands) != 1:
                            continue
                        dq = dcands[0]
                        dc_methods = [f for f in defs[dq] if f["label"] == fn]
                        if len(dc_methods) != 1:
                            continue
                        target = dc_methods[0]
                        group["calls"].extend([ref(bp, bi, f"{owner}.{fn}()"), target])
                        edge(bp, dq, "call", bi, f"{owner}.{fn}()")
                        for dj in range(target["line_start"], target["line_end"] + 1):
                            dline = split[dq][dj - 1]
                            if re.search(r"\b(?:select|join|insert|update|delete|from)\b", dline, re.I):
                                for table in SQL.findall(dline):
                                    match = table_index.get(table.split(".")[-1].casefold())
                                    if match:
                                        group["tables"].append(ref(dq, dj, match["name"]))
                                        edge(dq, match["path"], "query", dj, match["name"])
                    if re.search(r"\bif\s*\(", bline):
                        group["guards"].append(ref(bp, bi, bline[:145]))
                    if re.search(r"\b(?:catch|throw)\b", bline):
                        group["errors"].append(ref(bp, bi, bline[:145]))
                    if re.search(r"\breturn\b", bline):
                        group["outputs"].append(ref(bp, bi, bline[:145]))

    frequency=Counter(v["path"] for group in groups.values() for v in group["views"] if titles.get(v["path"])==v)
    for group in groups.values():
        controller=group.pop("_controller",None)
        servlet_name=group.pop("_servlet_name",None)
        for k,items in group.items():
            if isinstance(items,list):
                group[k]=list({(r["path"],r["line_start"],r["label"]):r for r in items}.values())
        heading=min((v for v in group["views"] if titles.get(v["path"])==v),key=lambda v:frequency[v["path"]],default=None)
        if heading and frequency[heading["path"]]>1 and Path(heading["path"]).stem!=group["name"]:
            heading=None
        if controller:
            group["name"]=controller_label(controller)
        elif heading:
            group["name"]=re.split(r"\s+[·|–]\s+",heading["label"])[0]
        elif servlet_name:
            group["name"]=controller_label(servlet_name)
        elif group["name"]=="/":
            group["name"]=group["handlers"][0]["label"] if group["handlers"] else "/"
        group["name"]=group["name"].replace("-"," ").replace("_"," ").capitalize() if group["name"].islower() else group["name"]
        action_names = list(dict.fromkeys(v["label"] for v in group["calls"] if v["label"].endswith("()")))
        routes_text = ", ".join(r["label"].replace("@WebServlet ", "").replace("PHP ", "") for r in group["routes"])
        if routes_text:
            group["description"] = "Tiếp nhận " + routes_text
        else:
            h_names = ", ".join(dict.fromkeys(h["label"] + "()" for h in group["handlers"][:3]))
            group["description"] = f"Xử lý nghiệp vụ {group['name']}" + (f" · {h_names}" if h_names else "")
        if action_names:
            group["description"] += " · Gọi " + ", ".join(action_names[:2])
        if group["inputs"]:
            group["description"]+=" · Nhận "+", ".join(dict.fromkeys(r["label"] for r in group["inputs"][:4]))
        if group["tables"]:
            group["description"]+=" · Truy vấn "+", ".join(dict.fromkeys(r["label"] for r in group["tables"][:6]))
    discovered_ref = _discover_project_name(src, split, heads, names, titles)
    name = (
        discovered_ref["label"]
        if discovered_ref and (project.lower().endswith((".zip", ".rar")) or is_generic_upload_name(project) or re.fullmatch(r"(job\d+|zip|upload|paste|rar)(?:\.zip|\.rar)?", project, re.I))
        else project
    )
    non_text_loc = {k: v for k, v in loc.most_common() if k != "Text"}
    final_langs = non_text_loc or dict(loc.most_common())
    arch_files = [
        SimpleNamespace(path=p, content=src[p], language=languages[p])
        for p in src
        if not is_noise(p)
    ] or [SimpleNamespace(path=p, content=src[p], language=languages[p]) for p in src]
    arch_layers, _ = classify_architecture_layers(
        arch_files,
        [],  # Interactive layers expose real, navigable paths; technology labels remain separate.
        is_vi=True,
        max_samples=len(src),
    )
    heads.sort(key=lambda r: (
        0 if any(x in f"/{r['path'].lower()}" for x in ("/layouts/header", "/layouts/main", "/shared/_layout", "/app/layout")) else
        1 if any(x in f"/{r['path'].lower()}" for x in ("/home/index", "/index.jsp", "/index.html")) else 2,
        1 if "/admin/" in f"/{r['path'].lower()}" else 0,
        r["path"].count("/"),
        r["path"],
    ))
    site_title_ref = (names if names and "FastAPI" in tools else discovered_ref or (heads[0] if heads else None) or (names[0] if names else None))
    has_views = any(g.get("views") for g in groups.values())
    has_winforms = "C# WinForms" in tools
    has_web_files = any(p.lower().endswith((".html", ".jsp", ".php", ".tsx", ".jsx", ".vue", ".cshtml")) for p in src)
    app_kind = (
        "Ứng dụng Desktop (C# WinForms)" if has_winforms
        else "Ứng dụng Web" if (has_views or has_web_files)
        else "Dịch vụ API / Backend" if api
        else "Ứng dụng phần mềm"
    )
    feat_names = [g["name"] for g in list(groups.values())[:6]]
    table_names = [row["name"] for row in schema["tables"][:6]]
    # Authorization roles and admin routes do not establish the product's target audience.
    # Keep this empty unless a source-backed audience extractor is available.
    audience_list: list[str] = []
    product_title = name if (discovered_ref and name == discovered_ref["label"]) else (site_title_ref["label"] if site_title_ref and is_generic_upload_name(project) else name)
    feat_clause = f" với các chức năng chính: {', '.join(feat_names[:5])}" if feat_names else ""
    table_clause = f"; quản lý dữ liệu gồm {', '.join(table_names)}" if table_names else ""
    tech_clause = f" (nền tảng {', '.join(list(tools.keys())[:4])})" if tools else ""
    # Role-based technology classification (never treat CSS as framework or JSP as pure backend)
    tech_labels = [t["label"] for t in tools.values()]
    ui_techs: list[str] = []
    backend_techs: list[str] = []
    data_techs: list[str] = []
    fw_techs: list[str] = []
    tool_techs: list[str] = []
    infra_techs: list[str] = []

    if ".html" in {Path(p).suffix.lower() for p in src} or any(g.get("views") for g in groups.values()):
        ui_techs.append("HTML")
    if any(Path(p).suffix.lower() in (".css", ".scss", ".sass", ".less") for p in src):
        ui_techs.append("CSS")
    if "jsp" in final_langs or any(Path(p).suffix.lower() in (".jsp", ".jspx") for p in src):
        ui_techs.append("JSP")
    if "JavaScript" in final_langs and any(Path(p).suffix.lower() in (".js", ".jsx") for p in src):
        ui_techs.append("JavaScript")
    if "C# WinForms" in tech_labels:
        ui_techs.append("C# WinForms")
    for lbl in tech_labels:
        if lbl in ("React", "Next.js", "Vue", "Bootstrap", "Tailwind CSS"):
            ui_techs.append(lbl)
        if lbl in ("FastAPI", "Flask", "Django", "Laravel", "Express", "React", "Next.js", "Vue", "Spring Security", "SQLAlchemy"):
            fw_techs.append(lbl)
        if lbl in ("FastAPI", "Flask", "Django", "Laravel", "Express", "Java Servlet", "Spring Security", "ASP.NET Core", "PHP"):
            backend_techs.append(lbl)
        if lbl in ("PostgreSQL", "MySQL", "SQLite", "SQL Server", "SQLAlchemy"):
            data_techs.append(lbl)
        if lbl in ("Maven",):
            tool_techs.append(lbl)
    if "Python" in final_langs and not any(x in backend_techs for x in ("FastAPI", "Flask", "Django")):
        backend_techs.append("Python")
    if "Java" in final_langs and not any(x in backend_techs for x in ("Java Servlet", "Spring Security")):
        backend_techs.append("Java")
    if "C#" in final_langs and "C# WinForms" not in tech_labels and "ASP.NET Core" not in backend_techs:
        backend_techs.append("C#")
    if "SQL" in final_langs or schema["stats"]["table_count"] > 0:
        data_techs.append("SQL")
    for p in src:
        low_name = Path(p).name.lower()
        if low_name == "dockerfile" or low_name.startswith("docker-compose"):
            infra_techs.append("Docker")
        elif ".github/workflows/" in p.lower():
            infra_techs.append("GitHub Actions")
        elif low_name in ("package.json", "requirements.txt", "pyproject.toml", "composer.json"):
            if low_name == "composer.json":
                tool_techs.append("Composer")
            elif low_name == "package.json":
                tool_techs.append("npm")

    def _dedup(seq: list[str]) -> list[str]:
        return list(dict.fromkeys(x for x in seq if x))

    tech_groups = [
        {"id": "frontend", "label": "Giao diện", "items": _dedup(ui_techs)},
        {"id": "backend", "label": "Xử lý nghiệp vụ", "items": _dedup(backend_techs)},
        {"id": "database", "label": "Dữ liệu", "items": _dedup(data_techs)},
        {"id": "frameworks", "label": "Framework & Thư viện", "items": _dedup(fw_techs)},
        {"id": "tooling", "label": "Công cụ phát triển", "items": _dedup(tool_techs)},
        {"id": "infra", "label": "Hạ tầng", "items": _dedup(infra_techs)},
    ]
    tech_groups = [grp for grp in tech_groups if grp["items"]]

    product_overview = {
        "domain": app_kind,
        "title": product_title,
        "what_it_does": f"{product_title} là {app_kind.lower()}{tech_clause}{feat_clause}{table_clause}.",
        "audience": audience_list,
        "highlights": feat_names,
        "entities": table_names,
        "tech_groups": tech_groups,
        "source": site_title_ref,
        "suggested_name": discovered_ref["label"] if discovered_ref else None,
        "suggested_source": discovered_ref,
    }
    return dict(name=name, summary=site_title_ref, overview=product_overview, tech=list(tools.values()),
                commands=commands+entry_points, roles=list(roles.values()), languages=final_langs, folders=dict(folders.most_common(10)),
                files=list(src), skipped=skipped, lines=sum(final_langs.values()), api_count=len(api),
                route_count=len({url for _,_,url,_ in routes}), tables=schema["stats"]["table_count"],
                architecture_layers=arch_layers,
                features=list(groups.values()), edges=edges, issues=issues, symbols=symbols,unmeasured=unmeasured)
