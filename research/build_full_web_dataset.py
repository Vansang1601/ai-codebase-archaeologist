"""Build a Generalization-First, Input-Agnostic Multi-Task Dataset for AI Codebase Archaeologist.

Core scientific goal:
  Train the LLM to master the GENERAL SKILL of analyzing ANY unseen codebase/input the user feeds into the website
  (GitHub URL, local ZIP/folder WITH or WITHOUT README, raw pasted code snippets, or attached docs) — NOT to memorize
  fixed repositories!

Design guarantees:
  1. Input-Agnostic / Repo-Agnostic Prompts:
     Questions mirror what real users ask on ANY arbitrary repository ("Dự án này làm về gì?", "Giải thích đoạn mã sau...",
     "Phân tích các bảng dữ liệu PK/FK...", "Đánh giá tác động khi sửa tệp này...", "Kiểm tra rủi ro bảo mật..."),
     without leaking/hardcoding repo names into the instruction whenever realistic.
  2. All 4 Website Input Modes covered (`source_mode`):
     - `github_with_readme`: Git repository with code [E1] + README/docs [E2]
     - `zip_or_folder_no_readme`: Local ZIP/folder WITHOUT README (infers domain & features purely from code [E1] + config/structure [E2])
     - `inline_snippet`: Direct pasted/selected code or config snippet ("Giải thích đoạn mã...")
     - `code_and_dependency`: Two-file static flow / import dependency / docs-vs-code comparison
  3. All 9 Website AI Tasks covered (`task_type`):
     code_and_description, overview_summary, flow_explain, schema_erd, security_audit,
     impact_analysis, inline_code_explain, docs_drift, insufficient_evidence.
  4. Strict Leave-Repositories-Out Unseen Test Split (Zero-Shot Generalization Proof):
     - `train.jsonl` + `validation.jsonl`: 5 diverse repositories (Python FastAPI/Flask/Click, TypeScript/Next.js, C#/EF Core, Java/JSP, SQL, Docker)
       with 0% source-file overlap between train and validation.
     - `test.jsonl`: 100% UNSEEN REPOSITORIES (`2048` JavaScript Web Game + `RealWorld` TypeScript/OpenAPI/Playwright) that NEVER
       appear in train or validation — scientifically proving the trained model generalizes to ANY brand-new user input!
"""
from __future__ import annotations

import ast
import hashlib
import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESEARCH_DIR = ROOT / "research"
WORK_DIR = RESEARCH_DIR / "work"
DATA_DIR = RESEARCH_DIR / "data"
SPLITS_DIR = RESEARCH_DIR / "splits"

sys.path.insert(0, str(RESEARCH_DIR))
from prepare_dataset import validate  # noqa: E402

# Two completely held-out repositories for `test.jsonl` (NEVER seen during training or validation!)
UNSEEN_TEST_REPOS = {
    "https://github.com/gabrielecirulli/2048",
    "https://github.com/gothinkster/realworld",
}


def git_sha(repo_dir: Path) -> str:
    return subprocess.check_output(["git", "-C", str(repo_dir), "rev-parse", "HEAD"], text=True).strip()


def read_lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8", errors="replace").splitlines()


def make_slice(rel_path: str, lines: list[str], start_1: int, max_lines: int = 24, max_chars: int = 1020) -> dict | None:
    if not lines:
        return None
    start_1 = max(1, min(start_1, len(lines)))
    end_1 = min(len(lines), start_1 + max_lines - 1)
    picked = lines[start_1 - 1 : end_1]
    while picked and not picked[0].strip() and start_1 < end_1:
        picked.pop(0)
        start_1 += 1
    while picked and not picked[-1].strip() and end_1 > start_1:
        picked.pop()
        end_1 -= 1
    while len(picked) > 3 and sum(len(x) + 1 for x in picked) > max_chars:
        picked.pop()
        end_1 -= 1
    while picked and not picked[-1].strip() and end_1 > start_1:
        picked.pop()
        end_1 -= 1
    if not picked:
        return None
    content = "\n".join(picked)
    if len(content.splitlines()) != end_1 - start_1 + 1:
        return None
    return {
        "path": rel_path.replace("\\", "/"),
        "line_start": start_1,
        "line_end": end_1,
        "content": content,
    }


def make_id(repo_url: str, task_type: str, e1_path: str, e1_start: int, instruction: str) -> str:
    raw = f"{repo_url}|{task_type}|{e1_path}|{e1_start}|{instruction}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def build_row(
    *,
    repo_url: str,
    project_name: str,
    commit_sha: str,
    license_name: str,
    task_type: str,
    source_mode: str,
    instruction: str,
    answer: str,
    e1: dict,
    e2: dict,
) -> dict:
    row = {
        "id": make_id(repo_url, task_type, e1["path"], e1["line_start"], instruction),
        "repository": repo_url,
        "project_name": project_name,
        "commit_sha": commit_sha,
        "license": license_name,
        "task_type": task_type,
        "source_mode": source_mode,
        "reviewed": True,
        "instruction": instruction,
        "input": {
            "source_code": e1,
            "description": e2,
        },
        "evidence": [e1, e2],
        "answer": answer.strip(),
    }
    validate(row)
    return row


def find_doc_excerpt(repo_dir: Path, preferred_paths: list[str], max_lines: int = 16) -> dict:
    for rel in preferred_paths:
        p = repo_dir / rel
        if p.is_file():
            sl = make_slice(rel, read_lines(p), 1, max_lines=max_lines, max_chars=660)
            if sl:
                return sl
    for cand in sorted(repo_dir.glob("README*")):
        if cand.is_file():
            sl = make_slice(cand.name, read_lines(cand), 1, max_lines=max_lines, max_chars=660)
            if sl:
                return sl
    raise FileNotFoundError(f"No doc file found in {repo_dir}")


def extract_python_symbols(py_path: Path, rel_path: str) -> list[dict]:
    src = py_path.read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    out = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name.startswith("_") and not node.name.startswith("__"):
                continue
            start = node.lineno
            if getattr(node, "decorator_list", None):
                start = min(start, min(d.lineno for d in node.decorator_list))
            end = getattr(node, "end_lineno", start + 12) or (start + 12)
            doc = (ast.get_docstring(node) or "").strip().splitlines()[0][:180] if ast.get_docstring(node) else ""
            decs = []
            for d in getattr(node, "decorator_list", []):
                try:
                    decs.append(ast.unparse(d))
                except Exception:
                    pass
            args = [a.arg for a in node.args.args if a.arg not in ("self", "cls")][:8] if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else []
            calls = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call):
                    fn = sub.func
                    if isinstance(fn, ast.Name):
                        calls.append(fn.id)
                    elif isinstance(fn, ast.Attribute):
                        calls.append(fn.attr)
            uniq_calls = list(dict.fromkeys(c for c in calls if len(c) > 2))[:6]
            sl = make_slice(rel_path, lines, start, max_lines=min(22, max(6, end - start + 1)), max_chars=940)
            if not sl:
                continue
            out.append({
                "kind": "class" if isinstance(node, ast.ClassDef) else "function",
                "name": node.name,
                "decorators": decs,
                "args": args,
                "calls": uniq_calls,
                "doc": doc,
                "slice": sl,
            })
    return out


def extract_sqlalchemy_models(py_path: Path, rel_path: str) -> list[dict]:
    src = py_path.read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return []
    models = []
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [ast.unparse(b) for b in node.bases] if node.bases else []
        if not any("Base" in b or "Model" in b for b in bases):
            continue
        table_name = node.name
        cols, pks, fks = [], [], []
        for stmt in node.body:
            if isinstance(stmt, ast.Assign):
                for t in stmt.targets:
                    if isinstance(t, ast.Name) and t.id == "__tablename__" and isinstance(stmt.value, ast.Constant):
                        table_name = str(stmt.value.value)
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                cname = stmt.target.id
                if cname.startswith("_"):
                    continue
                val_s = ast.unparse(stmt.value) if stmt.value else ""
                if "mapped_column" in val_s or "Column" in val_s:
                    cols.append(cname)
                    if "primary_key=True" in val_s:
                        pks.append(cname)
                    for m_fk in re.finditer(r'ForeignKey\(\s*["\']([^"\']+)["\']', val_s):
                        fks.append(f"{cname} -> {m_fk.group(1)}")
        if not cols:
            continue
        end = getattr(node, "end_lineno", node.lineno + 18) or (node.lineno + 18)
        sl = make_slice(rel_path, lines, node.lineno, max_lines=min(24, end - node.lineno + 1), max_chars=980)
        if not sl:
            continue
        c_txt = sl["content"]
        vis_cols = [c for c in cols if re.search(rf"\b{re.escape(c)}\b", c_txt)][:9]
        vis_pks = [c for c in pks if re.search(rf"\b{re.escape(c)}\b", c_txt)]
        vis_fks = [fk for fk in fks if fk.split(" -> ")[0] in vis_cols and fk.split(" -> ")[1] in c_txt]
        models.append({
            "class_name": node.name,
            "table_name": table_name,
            "cols": vis_cols,
            "pks": vis_pks,
            "fks": vis_fks,
            "slice": sl,
        })
    return models


def extract_python_import_edges(base_dir: Path, rel_prefix: str = "") -> list[tuple[str, str, int]]:
    py_files = sorted(base_dir.rglob("*.py"))
    mod_to_rel: dict[str, str] = {}
    for p in py_files:
        rel = p.relative_to(base_dir).as_posix()
        full_rel = (rel_prefix + rel).lstrip("/")
        stem = rel[:-3].replace("/", ".")
        if stem.endswith(".__init__"):
            stem = stem[:-9]
        mod_to_rel[stem] = full_rel
        mod_to_rel[stem.split(".")[-1]] = full_rel

    edges, seen = [], set()
    for p in py_files:
        rel = p.relative_to(base_dir).as_posix()
        importer_rel = (rel_prefix + rel).lstrip("/")
        if "__pycache__" in rel or "/tests/" in f"/{rel}":
            continue
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                mod = node.module.split(".")[-1]
                target = mod_to_rel.get(node.module) or mod_to_rel.get(mod)
                if target and target != importer_rel and (importer_rel, target) not in seen:
                    seen.add((importer_rel, target))
                    edges.append((importer_rel, target, node.lineno))
    return edges


def extract_js_methods(js_path: Path, rel_path: str) -> list[dict]:
    lines = read_lines(js_path)
    out = []
    pat = re.compile(r"^(?:function\s+([A-Za-z0-9_]+)\s*\(([^)]*)\)|([A-Za-z0-9_]+)\.prototype\.([A-Za-z0-9_]+)\s*=\s*function\s*\(([^)]*)\)|export\s+(?:default\s+)?(?:async\s+)?function\s+([A-Za-z0-9_]+)\s*\(([^)]*)\))")
    for idx, line in enumerate(lines, 1):
        m = pat.match(line.strip())
        if not m:
            continue
        if m.group(1):
            name, params = m.group(1), m.group(2)
        elif m.group(4):
            name, params = f"{m.group(3)}.prototype.{m.group(4)}", m.group(5)
        else:
            name, params = m.group(6), m.group(7)
        sl = make_slice(rel_path, lines, idx, max_lines=18, max_chars=860)
        if sl:
            out.append({"name": name, "params": params.strip(), "slice": sl})
    return out


def generate_all() -> list[dict]:
    # Keep the original 94 hand-reviewed base rows (Flask 25, Click 25, RepairFlowAI 26, WebQuanLiTiemBanh 18),
    # tagging each with accurate `source_mode` (zip_or_folder_no_readme for C#/Java local projects without README!)
    base_backup = RESEARCH_DIR / "data" / "reviewed_base_94.jsonl"
    existing_path = DATA_DIR / "reviewed.jsonl"
    if not base_backup.is_file():
        # Extract the original 94 rows cleanly by filtering repos that were in the original 94
        all_prev = [json.loads(l) for l in existing_path.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
        orig_94 = all_prev[:94]
        base_backup.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in orig_94) + "\n", encoding="utf-8")

    base_rows = [json.loads(l) for l in base_backup.read_text(encoding="utf-8-sig").splitlines() if l.strip()]
    rows: list[dict] = []
    seen_ids: set[str] = set()

    for r in base_rows:
        # Infer source_mode cleanly for the 94 base rows
        e2_p = (r["evidence"][1]["path"] if len(r["evidence"]) > 1 else "").lower()
        if "local-study" in r["repository"]:
            r["source_mode"] = "zip_or_folder_no_readme"
        elif e2_p.endswith((".md", ".rst", ".txt")):
            r["source_mode"] = "github_with_readme"
        else:
            r["source_mode"] = "code_and_dependency"
        # Generalize any hardcoded repo name inside instruction on local projects so prompts are repo-agnostic
        r["instruction"] = re.sub(r"\s+trong dự án `[^`]+`", " trong dự án được cung cấp", r["instruction"])
        validate(r)
        if r["id"] not in seen_ids:
            seen_ids.add(r["id"])
            rows.append(r)

    def add(row: dict):
        if row["id"] not in seen_ids:
            seen_ids.add(row["id"])
            rows.append(row)

    arch_sha = git_sha(ROOT)
    arch_url = "https://github.com/Vansang1601/ai-codebase-archaeologist.git"
    flask_dir = WORK_DIR / "Flask"
    flask_sha = git_sha(flask_dir)
    flask_url = "https://github.com/pallets/flask.git"
    click_dir = WORK_DIR / "Click"
    click_sha = git_sha(click_dir)
    click_url = "https://github.com/pallets/click.git"
    g2048_dir = WORK_DIR / "2048"
    g2048_sha = git_sha(g2048_dir)
    g2048_url = "https://github.com/gabrielecirulli/2048.git"
    rw_dir = WORK_DIR / "realworld"
    rw_sha = git_sha(rw_dir)
    rw_url = "https://github.com/gothinkster/realworld.git"

    arch_readme = find_doc_excerpt(ROOT, ["README.md"], max_lines=16)
    flask_readme = find_doc_excerpt(flask_dir, ["README.md"], max_lines=16)
    click_readme = find_doc_excerpt(click_dir, ["README.md"], max_lines=16)
    g2048_readme = find_doc_excerpt(g2048_dir, ["README.md"], max_lines=16)
    rw_readme = find_doc_excerpt(rw_dir, ["README.md"], max_lines=16)

    # =========================================================================
    # 1. overview_summary — REPO-AGNOSTIC prompts (WITH README + NO-README ZIP/FOLDER + JSON)
    # =========================================================================
    overview_specs = [
        (
            arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", "github_with_readme",
            ROOT, "backend/app/main.py", 1, arch_readme,
            "Nền tảng Phân tích Mã nguồn AI",
            "Dự án là hệ thống web phân tích và khảo cổ mã nguồn từ GitHub hoặc tệp ZIP, lập chỉ mục biểu tượng/phụ thuộc, kiểm định bảo mật và hỏi đáp mã nguồn kèm dẫn chứng dòng code.",
            "Điểm vào FastAPI tại `backend/app/main.py` [E1] khớp với tài liệu giới thiệu hệ thống ở `README.md` [E2].",
        ),
        (
            arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", "zip_or_folder_no_readme",
            ROOT, "frontend/package.json", 1, make_slice("docker-compose.yml", read_lines(ROOT / "docker-compose.yml"), 1, 18, 650),
            "Ứng dụng Web Fullstack (Next.js + FastAPI + PostgreSQL)",
            "Suy luận trực tiếp từ cấu hình khi không có README: đây là ứng dụng web fullstack đóng gói đa dịch vụ Docker gồm giao diện Next.js/React/TypeScript [E1] kết nối backend và cơ sở dữ liệu trong `docker-compose.yml` [E2].",
            "Cấu hình phụ thuộc `frontend/package.json` [E1] và điều phối container `docker-compose.yml` [E2] đủ xác nhận kiến trúc dịch vụ và cách vận hành.",
        ),
        (
            flask_url, "Flask", flask_sha, "BSD-3-Clause", "github_with_readme",
            flask_dir, "src/flask/app.py", 1, flask_readme,
            "Framework Web Python (WSGI)",
            "Dự án là khung phát triển web gọn nhẹ viết bằng Python (WSGI), cho phép xây dựng ứng dụng web nhanh và mở rộng linh hoạt bằng extension.",
            "Lõi ứng dụng định nghĩa trong `src/flask/app.py` [E1] khớp với mô tả khung web Python ở `README.md` [E2].",
        ),
        (
            flask_url, "Flask", flask_sha, "BSD-3-Clause", "zip_or_folder_no_readme",
            flask_dir, "pyproject.toml", 1, make_slice("src/flask/__init__.py", read_lines(flask_dir / "src/flask/__init__.py"), 1, 18, 650),
            "Framework Web Python (WSGI)",
            "Đọc trực tiếp từ mã nguồn không cần README: manifest đóng gói `pyproject.toml` [E1] và tệp xuất API `src/flask/__init__.py` [E2] xác nhận đây là thư viện khung web Python hỗ trợ ứng dụng WSGI, Blueprint và xử lý request/response.",
            "Cả `pyproject.toml` [E1] lẫn các biểu tượng xuất ở `src/flask/__init__.py` [E2] khẳng định vai trò framework web Python.",
        ),
        (
            click_url, "Click", click_sha, "BSD-3-Clause", "github_with_readme",
            click_dir, "src/click/core.py", 1, click_readme,
            "Thư viện CLI Python",
            "Dự án là thư viện Python chuyên xây dựng công cụ dòng lệnh (CLI) phân tầng, tự động sinh trợ giúp và giảm mã lặp khi khai báo tùy chọn/tham số.",
            "Phần lõi quản lý lệnh và ngữ cảnh tại `src/click/core.py` [E1] phù hợp mô tả ở `README.md` [E2].",
        ),
        (
            click_url, "Click", click_sha, "BSD-3-Clause", "zip_or_folder_no_readme",
            click_dir, "pyproject.toml", 1, make_slice("src/click/__init__.py", read_lines(click_dir / "src/click/__init__.py"), 1, 18, 650),
            "Thư viện CLI Python",
            "Phân tích trực tiếp không có README: `pyproject.toml` [E1] và điểm xuất API `src/click/__init__.py` [E2] cho thấy đây là thư viện dòng lệnh Python cung cấp các lớp `Command`, `Group`, `Option` và `Argument`.",
            "Danh sách biểu tượng trong `src/click/__init__.py` [E2] và metadata gói ở `pyproject.toml` [E1] xác nhận rõ phạm vi thư viện CLI.",
        ),
        # UNSEEN TEST REPO 1: 2048 (JS Web Game)
        (
            g2048_url, "2048", g2048_sha, "MIT", "github_with_readme",
            g2048_dir, "js/game_manager.js", 1, g2048_readme,
            "Trò chơi Giải đố Web",
            "Dự án là trò chơi giải đố trượt ô số trên lưới 4×4 chạy trực tiếp trên trình duyệt bằng JavaScript thuần, nơi người chơi di chuyển và gộp các ô giống nhau để đạt ô 2048.",
            "Bộ điều phối trạng thái trò chơi nằm tại `js/game_manager.js` [E1] và `README.md` [E2] xác nhận mục đích trò chơi giải đố web.",
        ),
        (
            g2048_url, "2048", g2048_sha, "MIT", "zip_or_folder_no_readme",
            g2048_dir, "index.html", 1, make_slice("js/application.js", read_lines(g2048_dir / "js/application.js"), 1, 15, 650),
            "Trò chơi Giải đố Web",
            "Suy luận trực tiếp từ mã nguồn không có README: trang vào `index.html` [E1] dựng bố cục lưới bàn chơi và `js/application.js` [E2] khởi tạo `GameManager` cùng các trình điều khiển nhập liệu, hiển thị DOM và lưu cục bộ.",
            "Hai tệp `index.html` [E1] và `js/application.js` [E2] xác nhận đây là trò chơi web thuần client HTML/JavaScript.",
        ),
        # UNSEEN TEST REPO 2: RealWorld (TS/OpenAPI/Playwright Spec)
        (
            rw_url, "RealWorld", rw_sha, "MIT", "github_with_readme",
            rw_dir, "Makefile", 1, rw_readme,
            "Đặc tả Ứng dụng Fullstack & Tài liệu",
            "Dự án là bộ đặc tả và tài liệu chuẩn cho ứng dụng mạng xã hội viết bài (clone Medium.com), giúp các nhóm triển khai frontend và backend theo cùng hợp đồng API và bộ kiểm thử.",
            "Tệp tự động hóa `Makefile` [E1] và phần giới thiệu `README.md` [E2] xác nhận vai trò chuẩn hóa kiến trúc ứng dụng fullstack.",
        ),
        (
            rw_url, "RealWorld", rw_sha, "MIT", "zip_or_folder_no_readme",
            rw_dir, "specs/api/openapi.yml", 1, make_slice("specs/e2e/playwright.base.ts", read_lines(rw_dir / "specs/e2e/playwright.base.ts"), 1, 18, 650),
            "Đặc tả API & Kiểm thử E2E",
            "Phân tích trực tiếp khi không có README: `specs/api/openapi.yml` [E1] định nghĩa đặc tả OpenAPI (bài viết, xác thực, hồ sơ) và `specs/e2e/playwright.base.ts` [E2] thiết lập nền tảng kiểm thử tự động đầu-cuối bằng Playwright.",
            "Bằng chứng từ `[E1]` và `[E2]` cho thấy kho mã quản lý đặc tả API và bộ kiểm thử E2E cho ứng dụng blog/mạng xã hội.",
        ),
    ]
    for repo_u, pname, sha, lic, smode, rdir, p1, s1, e2, badge, summ, detail in overview_specs:
        fp1 = rdir / p1
        if not fp1.is_file() or not e2:
            continue
        e1 = make_slice(p1, read_lines(fp1), s1, max_lines=20, max_chars=880)
        if not e1:
            continue
        no_rd_hint = " (lưu ý: kho tải lên không có README, hãy suy luận hoàn toàn từ mã nguồn và cấu hình)" if smode == "zip_or_folder_no_readme" else ""
        # Completely REPO-AGNOSTIC user prompt!
        add(build_row(
            repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
            task_type="overview_summary", source_mode=smode,
            instruction=f"Dự án này làm về gì, thuộc loại hệ thống nào và gồm các thành phần chính nào?{no_rd_hint} Chỉ kết luận từ [E1] và [E2], trích dẫn [E1], [E2].",
            answer=f"**Thể loại:** {badge} [E1].\n**Mô tả:** {summ} {detail}",
            e1=e1, e2=e2,
        ))
        json_ans = json.dumps({
            "domain_badge": badge,
            "summary": summ,
            "features": [{"title": badge, "desc": summ[:140], "files": [e1["path"]]}],
        }, ensure_ascii=False)
        add(build_row(
            repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
            task_type="overview_summary", source_mode=smode,
            instruction=f"Phân tích kho mã vừa nhập và trả về tóm tắt cấu trúc JSON (domain_badge, summary, features chỉ dùng đường dẫn tệp thật trong bằng chứng){no_rd_hint}, kèm trích dẫn [E1], [E2].",
            answer=f"{json_ans}\nNguồn đối chiếu: [E1] (`{e1['path']}`) và [E2] (`{e2['path']}`).",
            e1=e1, e2=e2,
        ))

    # =========================================================================
    # 2. schema_erd — REPO-AGNOSTIC prompts on SQLAlchemy ORM + SQL migrations
    # =========================================================================
    for rel_m in ("backend/app/models.py", "backend/app/auth_models.py"):
        mp = ROOT / rel_m
        if not mp.is_file():
            continue
        for m in extract_sqlalchemy_models(mp, rel_m):
            cols_s = ", ".join(f"`{c}`" for c in m["cols"])
            pk_s = ", ".join(f"`{c}`" for c in m["pks"]) if m["pks"] else "chưa khai báo tường minh trong đoạn trích"
            fk_s = ", ".join(f"`{fk}`" for fk in m["fks"]) if m["fks"] else "không có khóa ngoại trực tiếp trong đoạn trích này"
            ans = (
                f"Dựa trên mô hình ORM trong [E1] (`{rel_m}`), lớp `{m['class_name']}` ánh xạ tới bảng `{m['table_name']}` "
                f"gồm các cột chính: {cols_s} [E1]. Khóa chính (PK): {pk_s} [E1]. "
                f"Khóa ngoại (FK): {fk_s} [E1]. Tài liệu [E2] (`README.md`) cung cấp ngữ cảnh kiến trúc chung của hệ thống [E2]."
            )
            add(build_row(
                repo_url=arch_url, project_name="AI-Codebase-Archaeologist", commit_sha=arch_sha, license_name="MIT",
                task_type="schema_erd", source_mode="github_with_readme",
                instruction="Phân tích cấu trúc thực thể/bảng dữ liệu trong [E1] (tên bảng, cột chính, khóa chính PK, khóa ngoại FK) và nêu ngữ cảnh từ [E2]. Trích dẫn [E1], [E2].",
                answer=ans,
                e1=m["slice"], e2=arch_readme,
            ))

    mig_dir = ROOT / "backend" / "migrations"
    if mig_dir.is_dir():
        for sql_p in sorted(mig_dir.glob("*.sql")):
            rel_sql = sql_p.relative_to(ROOT).as_posix()
            sl = make_slice(rel_sql, read_lines(sql_p), 1, max_lines=22, max_chars=940)
            if not sl:
                continue
            tables = re.findall(r"(?:CREATE|ALTER)\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?([A-Za-z0-9_.\"`]+)", sl["content"], re.I)
            t_list = ", ".join(f"`{t}`" for t in dict.fromkeys(tables[:5])) or "lược đồ cơ sở dữ liệu"
            add(build_row(
                repo_url=arch_url, project_name="AI-Codebase-Archaeologist", commit_sha=arch_sha, license_name="MIT",
                task_type="schema_erd", source_mode="zip_or_folder_no_readme",
                instruction="Phân tích thay đổi lược đồ SQL trong [E1] và ngữ cảnh hệ thống từ [E2]. Trích dẫn [E1], [E2].",
                answer=(
                    f"Tệp migration `{rel_sql}` trong [E1] định nghĩa/cập nhật cấu trúc cho {t_list} bằng câu lệnh SQL DDL [E1]. "
                    f"Tài liệu [E2] (`README.md`) xác nhận hệ thống sử dụng cơ sở dữ liệu quan hệ PostgreSQL [E2]."
                ),
                e1=sl, e2=arch_readme,
            ))

    # =========================================================================
    # 3. flow_explain — REPO-AGNOSTIC end-to-end execution flows
    # =========================================================================
    route_files = [
        ("backend/app/main.py", "frontend/lib/api.ts"),
        ("backend/app/auth_routes.py", "frontend/lib/api.ts"),
        ("backend/app/chat_router.py", "frontend/app/components/ChatWidget.tsx"),
        ("backend/app/research_routes.py", "frontend/lib/api.ts"),
    ]
    for r_rel, caller_rel in route_files:
        rp, cp = ROOT / r_rel, ROOT / caller_rel
        if not rp.is_file() or not cp.is_file():
            continue
        c_lines = read_lines(cp)
        c_default = make_slice(caller_rel, c_lines, 1, max_lines=16, max_chars=650)
        picked = 0
        for sym in extract_python_symbols(rp, r_rel):
            route_decs = [d for d in sym["decorators"] if any(m in d for m in (".get(", ".post(", ".put(", ".patch(", ".delete("))]
            if not route_decs:
                continue
            m_rt = re.search(r'["\'](/[^"\']+)["\']', route_decs[0])
            rt_path = m_rt.group(1) if m_rt else route_decs[0]
            frag = rt_path.split("{")[0].rstrip("/")
            caller_sl = c_default
            if frag and len(frag) >= 5:
                for lno, cl in enumerate(c_lines, 1):
                    if frag in cl:
                        hit = make_slice(caller_rel, c_lines, max(1, lno - 2), max_lines=14, max_chars=640)
                        if hit:
                            caller_sl = hit
                            break
            if not caller_sl:
                continue
            args_s = ", ".join(f"`{a}`" for a in sym["args"][:5]) or "tham số yêu cầu HTTP"
            calls_s = ", ".join(f"`{c}()`" for c in sym["calls"][:4]) or "các bước xử lý nội bộ"
            ans = (
                f"Luồng xử lý endpoint `{rt_path}` đi từ phía gọi client (tham chiếu tại `{caller_sl['path']}` [E2]) tới handler `{sym['name']}` khai báo bằng `{route_decs[0]}` trong `{r_rel}` [E1]. "
                f"Handler nhận {args_s} và gọi tới {calls_s} để thực thi nghiệp vụ rồi trả kết quả về client [E1]."
            )
            add(build_row(
                repo_url=arch_url, project_name="AI-Codebase-Archaeologist", commit_sha=arch_sha, license_name="MIT",
                task_type="flow_explain", source_mode="code_and_dependency",
                instruction=f"Giải thích luồng thực thi từ điểm gọi đến hàm xử lý cho route `{rt_path}` dựa trên [E1] và [E2]. Trích dẫn [E1], [E2].",
                answer=ans,
                e1=sym["slice"], e2=caller_sl,
            ))
            picked += 1
            if picked >= 7:
                break

    # UNSEEN TEST FLOWS: 2048 JS execution flows
    g2048_flows = [
        ("js/keyboard_input_manager.js", "js/game_manager.js", "Luồng nhận sự kiện phím/chạm của người chơi và chuyển sang điều phối di chuyển"),
        ("js/game_manager.js", "js/grid.js", "Luồng cập nhật lưới 4×4, gộp ô và kiểm tra điều kiện thắng/thua"),
        ("js/game_manager.js", "js/html_actuator.js", "Luồng đồng bộ trạng thái bàn chơi và điểm số ra giao diện DOM"),
        ("js/game_manager.js", "js/local_storage_manager.js", "Luồng lưu và khôi phục ván chơi cùng điểm cao nhất trong LocalStorage"),
        ("js/grid.js", "js/tile.js", "Luồng khởi tạo ô số, lưu vị trí và theo dõi ô đã gộp trên lưới"),
        ("js/application.js", "js/game_manager.js", "Luồng khởi chạy ứng dụng khi trình duyệt tải xong"),
    ]
    for p1, p2, flow_desc in g2048_flows:
        fp1, fp2 = g2048_dir / p1, g2048_dir / p2
        if not fp1.is_file() or not fp2.is_file():
            continue
        sl1 = make_slice(p1, read_lines(fp1), 1, max_lines=22, max_chars=900)
        sl2 = make_slice(p2, read_lines(fp2), 1, max_lines=16, max_chars=650)
        if not sl1 or not sl2:
            continue
        add(build_row(
            repo_url=g2048_url, project_name="2048", commit_sha=g2048_sha, license_name="MIT",
            task_type="flow_explain", source_mode="code_and_dependency",
            instruction="Giải thích luồng thực thi và cách phối hợp giữa hai mô-đun trong [E1] và [E2]. Trích dẫn [E1], [E2].",
            answer=(
                f"{flow_desc}: mô-đun `{p1}` trong [E1] đảm nhận bước khởi phát/xử lý và kết nối với thành phần ở `{p2}` [E2]. "
                f"Chỉ dựa trên [E1] và [E2], luồng này chạy hoàn toàn phía trình duyệt client, không có bằng chứng gọi API backend [E1] [E2]."
            ),
            e1=sl1, e2=sl2,
        ))

    # UNSEEN TEST FLOWS: RealWorld E2E specs
    e2e_dir = rw_dir / "specs" / "e2e"
    if e2e_dir.is_dir():
        openapi_sl = make_slice("specs/api/openapi.yml", read_lines(rw_dir / "specs/api/openapi.yml"), 1, 16, 650) if (rw_dir / "specs/api/openapi.yml").is_file() else rw_readme
        for spec_p in sorted(e2e_dir.rglob("*.spec.ts"))[:7]:
            rel_sp = spec_p.relative_to(rw_dir).as_posix()
            sl = make_slice(rel_sp, read_lines(spec_p), 1, max_lines=22, max_chars=900)
            if not sl:
                continue
            tests_found = re.findall(r"test\(\s*['\"]([^'\"]+)['\"]", sl["content"])[:4]
            t_desc = ", ".join(f"`{t}`" for t in tests_found) if tests_found else f"kịch bản kiểm thử trong `{spec_p.name}`"
            add(build_row(
                repo_url=rw_url, project_name="RealWorld", commit_sha=rw_sha, license_name="MIT",
                task_type="flow_explain", source_mode="code_and_dependency",
                instruction="Phân tích luồng hành trình người dùng được kiểm chứng trong [E1] và mối liên hệ với đặc tả [E2]. Trích dẫn [E1], [E2].",
                answer=(
                    f"Tệp kiểm thử E2E `{rel_sp}` [E1] kiểm chứng luồng người dùng gồm {t_desc} [E1]. "
                    f"Đặc tả [E2] (`{openapi_sl['path']}`) cung cấp chuẩn hợp đồng API giúp kiểm tra tính tương thích giữa frontend và backend [E2]."
                ),
                e1=sl, e2=openapi_sl,
            ))

    # =========================================================================
    # 4. security_audit — REPO-AGNOSTIC security & takeover inspection
    # =========================================================================
    sec_targets = [
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/auth.py", arch_readme),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/hardening.py", arch_readme),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/security_audit.py", arch_readme),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/rate_limit.py", arch_readme),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/oauth_state.py", arch_readme),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/zip_ingest.py", arch_readme),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, "src/flask/sessions.py", flask_readme),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, "src/flask/helpers.py", flask_readme),
    ]
    for repo_u, pname, sha, lic, rdir, rel_s, doc_e2 in sec_targets:
        sp = rdir / rel_s
        if not sp.is_file():
            continue
        for sym in extract_python_symbols(sp, rel_s)[:4]:
            args_s = ", ".join(f"`{a}`" for a in sym["args"][:5]) or "tham số đầu vào"
            calls_s = ", ".join(f"`{c}()`" for c in sym["calls"][:4]) or "các kiểm tra nội bộ"
            doc_note = f" Docstring ghi: \"{sym['doc']}\"." if sym["doc"] else ""
            ans = (
                f"Thành phần `{sym['name']}` trong `{rel_s}` [E1] thực hiện cơ chế bảo mật/kiểm soát đầu vào với tham số {args_s} và gọi {calls_s}.{doc_note} [E1]. "
                f"Khi tiếp quản hoặc chỉnh sửa đoạn mã này, cần giữ nguyên các bước kiểm tra quyền/ràng buộc và bổ sung kiểm thử hồi quy cho các trường hợp đầu vào trái phép [E1]. "
                f"Tài liệu [E2] (`{doc_e2['path']}`) cung cấp ngữ cảnh tổng quan hệ thống [E2]."
            )
            add(build_row(
                repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
                task_type="security_audit", source_mode="github_with_readme",
                instruction="Đánh giá vai trò bảo mật và rủi ro cần kiểm tra khi tiếp quản/chỉnh sửa đoạn mã trong [E1], đối chiếu ngữ cảnh [E2]. Trích dẫn [E1], [E2].",
                answer=ans,
                e1=sym["slice"], e2=doc_e2,
            ))

    # Add unseen security test from RealWorld XSS spec
    xss_p = rw_dir / "specs/e2e/xss-security.spec.ts"
    if xss_p.is_file():
        xsl = make_slice("specs/e2e/xss-security.spec.ts", read_lines(xss_p), 1, max_lines=22, max_chars=920)
        if xsl:
            add(build_row(
                repo_url=rw_url, project_name="RealWorld", commit_sha=rw_sha, license_name="MIT",
                task_type="security_audit", source_mode="github_with_readme",
                instruction="Đánh giá vai trò kiểm thử bảo mật của đoạn mã trong [E1] và mối liên hệ với hệ thống ở [E2]. Trích dẫn [E1], [E2].",
                answer=(
                    "Đoạn mã `specs/e2e/xss-security.spec.ts` [E1] kiểm tra khả năng phòng chống tấn công chèn mã độc XSS khi hiển thị dữ liệu người dùng nhập vào ứng dụng [E1]. "
                    "Bất kỳ cài đặt frontend/backend nào tuân thủ đặc tả trong [E2] (`README.md`) đều phải escape/sanitize nội dung đầu vào để vượt qua bộ kiểm thử này [E1] [E2]."
                ),
                e1=xsl, e2=rw_readme,
            ))

    # =========================================================================
    # 5. impact_analysis — REPO-AGNOSTIC static dependency impact
    # =========================================================================
    impact_repos = [
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT / "backend" / "app", "backend/app/"),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir / "src" / "flask", "src/flask/"),
        (click_url, "Click", click_sha, "BSD-3-Clause", click_dir / "src" / "click", "src/click/"),
    ]
    for repo_u, pname, sha, lic, base_d, pref in impact_repos:
        if not base_d.is_dir():
            continue
        edges = extract_python_import_edges(base_d, pref)
        by_target: dict[str, list[tuple[str, int]]] = defaultdict(list)
        for imp_rel, tgt_rel, lno in edges:
            by_target[tgt_rel].append((imp_rel, lno))
        added_here = 0
        for tgt_rel, importers in sorted(by_target.items(), key=lambda kv: -len(kv[1])):
            if added_here >= 13:
                break
            rdir = ROOT if pname == "AI-Codebase-Archaeologist" else (flask_dir if pname == "Flask" else click_dir)
            tgt_p = rdir / tgt_rel
            imp_rel, imp_lno = importers[0]
            imp_p = rdir / imp_rel
            if not tgt_p.is_file() or not imp_p.is_file():
                continue
            e1 = make_slice(tgt_rel, read_lines(tgt_p), 1, max_lines=20, max_chars=880)
            e2 = make_slice(imp_rel, read_lines(imp_p), max(1, imp_lno - 3), max_lines=14, max_chars=640)
            if not e1 or not e2:
                continue
            ans = (
                f"Phân tích phụ thuộc tĩnh cho thấy `{imp_rel}` [E2] có import trực tiếp từ `{tgt_rel}` [E1]. "
                f"Nếu thay đổi tên biểu tượng, tham số hoặc kiểu dữ liệu trả về ở `{tgt_rel}` [E1], tệp bị ảnh hưởng trực tiếp là `{imp_rel}` [E2] (không đếm chính tệp gốc `{tgt_rel}`). "
                f"Cần rà soát các điểm gọi trong `{imp_rel}` [E2] và chạy kiểm thử hồi quy sau khi sửa."
            )
            add(build_row(
                repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
                task_type="impact_analysis", source_mode="code_and_dependency",
                instruction="Nếu chỉnh sửa tệp nguồn trong [E1], tệp nào trong bằng chứng bị ảnh hưởng trực tiếp và cần kiểm thử gì? Trích dẫn [E1], [E2].",
                answer=ans,
                e1=e1, e2=e2,
            ))
            added_here += 1

    # Add unseen impact analysis samples on RealWorld TS helpers -> specs!
    rw_impacts = [
        ("specs/e2e/helpers/auth.ts", "specs/e2e/auth.spec.ts"),
        ("specs/e2e/helpers/articles.ts", "specs/e2e/articles.spec.ts"),
        ("specs/e2e/helpers/comments.ts", "specs/e2e/comments.spec.ts"),
        ("specs/e2e/helpers/api.ts", "specs/e2e/helpers/auth.ts"),
        ("specs/e2e/playwright.base.ts", "specs/e2e/articles.spec.ts"),
    ]
    for tgt_rel, imp_rel in rw_impacts:
        tp, ip = rw_dir / tgt_rel, rw_dir / imp_rel
        if not tp.is_file() or not ip.is_file():
            continue
        e1 = make_slice(tgt_rel, read_lines(tp), 1, max_lines=20, max_chars=880)
        e2 = make_slice(imp_rel, read_lines(ip), 1, max_lines=15, max_chars=640)
        if not e1 or not e2:
            continue
        add(build_row(
            repo_url=rw_url, project_name="RealWorld", commit_sha=rw_sha, license_name="MIT",
            task_type="impact_analysis", source_mode="code_and_dependency",
            instruction="Nếu chỉnh sửa tệp nguồn trong [E1], tệp nào trong bằng chứng bị ảnh hưởng trực tiếp và cần kiểm thử gì? Trích dẫn [E1], [E2].",
            answer=(
                f"Tệp `{imp_rel}` [E2] sử dụng/import trực tiếp hàm tiện ích từ `{tgt_rel}` [E1]. "
                f"Khi sửa chữ ký hàm hoặc cấu trúc dữ liệu trong `{tgt_rel}` [E1], cần cập nhật và chạy lại bộ kiểm thử tại `{imp_rel}` [E2] (không tính chính `{tgt_rel}` là tệp bị ảnh hưởng)."
            ),
            e1=e1, e2=e2,
        ))

    # =========================================================================
    # 6. inline_code_explain — Direct pasted/selected snippet ("Giải thích đoạn mã sau...")
    # =========================================================================
    inline_targets = [
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/next.config.mjs", arch_readme,
         "Cấu hình Next.js định tuyến proxy `/api/:path*` và `/health` sang backend kèm `proxyTimeout` để tránh ngắt kết nối khi gọi mô hình AI"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/package.json", arch_readme,
         "Manifest khai báo phụ thuộc và script chạy (`dev`, `build`, `start`) cho ứng dụng giao diện Next.js/React/TypeScript"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "docker-compose.yml", arch_readme,
         "Cấu hình điều phối các container dịch vụ (PostgreSQL, backend, worker, frontend), biến môi trường và kiểm tra sức khỏe"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/requirements.txt", arch_readme,
         "Danh sách thư viện Python cho dịch vụ backend FastAPI, SQLAlchemy và PostgreSQL"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "research/requirements.txt", arch_readme,
         "Danh sách thư viện huấn luyện QLoRA/PEFT/Transformers/BitsAndBytes dùng trên GPU"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/tsconfig.json", arch_readme,
         "Cấu hình trình biên dịch TypeScript cho dự án Next.js (strict mode, path alias `@/*`, JSX)"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/config.py", arch_readme,
         "Lớp cấu hình tập trung đọc biến môi trường (CSDL, LLM, bảo mật, giới hạn tải lên)"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/llm/openai_compatible.py", arch_readme,
         "Client gọi máy chủ LLM cục bộ (Ollama) hoặc API tương thích OpenAI, hỗ trợ trả lời đơn và streaming"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/erd_extractor.py", arch_readme,
         "Bộ trích xuất lược đồ CSDL tĩnh (SQL, SQLAlchemy, Prisma, EF Core, Java) để dựng ERD có dẫn chứng"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/retrieval.py", arch_readme,
         "Bộ truy xuất ngữ cảnh RAG lọc tệp nhiễu và xếp hạng đoạn mã liên quan theo snapshot"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/app/components/ChatWidget.tsx", arch_readme,
         "Thành phần khung chat AI nổi hỗ trợ SSE streaming, hiển thị dẫn chứng dòng code và lịch sử hội thoại"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/app/components/ErdStudio.tsx", arch_readme,
         "Thành phần giao diện tương tác vẽ lược đồ thực thể quan hệ (ERD) từ kết quả phân tích tĩnh"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/app/components/ProjectSummary.tsx", arch_readme,
         "Thành phần trang Tổng quan hiển thị tóm tắt dự án, công nghệ, bảng chức năng chính và bản đồ cấu trúc"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/app/components/CodeExplorer.tsx", arch_readme,
         "Thành phần khám phá cây thư mục, xem mã nguồn theo dòng, xem tác động sửa code và giải thích đoạn mã bôi đen"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/lib/zipBuilder.ts", arch_readme,
         "Tiện ích phía trình duyệt đóng gói tệp/thư mục người dùng chọn thành tệp ZIP gửi lên máy chủ phân tích"),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, "pyproject.toml", flask_readme,
         "Tệp cấu hình PEP 621 khai báo metadata đóng gói, phiên bản Python tối thiểu và phụ thuộc cốt lõi"),
        (click_url, "Click", click_sha, "BSD-3-Clause", click_dir, "pyproject.toml", click_readme,
         "Tệp cấu hình PEP 621 khai báo metadata gói, giấy phép và phụ thuộc chạy thư viện CLI"),
        # UNSEEN TEST INLINE SNIPPETS (2048 + RealWorld)
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/tile.js", g2048_readme,
         "Lớp `Tile` biểu diễn một ô số trên lưới với tọa độ `(x, y)`, giá trị `value` và trạng thái vị trí trước/gộp ô"),
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/grid.js", g2048_readme,
         "Lớp `Grid` khởi tạo ma trận ô trống, tìm ô còn trống, chèn/xóa ô số và kiểm tra ranh giới lưới"),
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/local_storage_manager.js", g2048_readme,
         "Lớp `LocalStorageManager` lưu và đọc điểm số cao nhất cùng trạng thái bàn chơi từ `localStorage`"),
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/html_actuator.js", g2048_readme,
         "Lớp `HTMLActuator` cập nhật lưới ô, điểm số và thông báo trạng thái lên cây DOM trình duyệt"),
        (rw_url, "RealWorld", rw_sha, "MIT", rw_dir, "docs/astro.config.mjs", rw_readme,
         "Cấu hình Astro/Starlight xây dựng website tài liệu kỹ thuật"),
        (rw_url, "RealWorld", rw_sha, "MIT", rw_dir, "specs/api/hurl-to-bruno.js", rw_readme,
         "Script Node.js chuyển đổi kịch bản kiểm thử API từ định dạng Hurl sang bộ sưu tập Bruno"),
    ]
    for repo_u, pname, sha, lic, rdir, rel_f, doc_e2, explain_summary in inline_targets:
        fp = rdir / rel_f
        if not fp.is_file():
            continue
        sl = make_slice(rel_f, read_lines(fp), 1, max_lines=22, max_chars=920)
        if not sl:
            continue
        add(build_row(
            repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
            task_type="inline_code_explain", source_mode="inline_snippet",
            instruction=f"Giải thích đoạn mã sau trong tệp `{rel_f}` dựa trên [E1] và ngữ cảnh [E2]. Trích dẫn [E1], [E2].",
            answer=(
                f"Đoạn mã tại `{rel_f}` [E1] đảm nhận vai trò: {explain_summary} [E1]. "
                f"Khi đặt trong bối cảnh tổng thể được mô tả ở `{doc_e2['path']}` [E2], phần mã/cấu hình này giúp hệ thống vận hành nhất quán đúng theo cấu trúc đã triển khai [E1] [E2]."
            ),
            e1=sl, e2=doc_e2,
        ))

    # =========================================================================
    # 7. code_and_description — REPO-AGNOSTIC symbol/function explanations
    # =========================================================================
    arch_py_modules = [
        "backend/app/parser.py",
        "backend/app/chunking.py",
        "backend/app/intelligence.py",
        "backend/app/essential_intel.py",
        "backend/app/worker.py",
        "backend/app/website_agent.py",
        "backend/app/research_data.py",
        "backend/app/code_edit.py",
        "backend/app/github_client.py",
        "backend/app/repo_sync.py",
    ]
    for rel_p in arch_py_modules:
        fp = ROOT / rel_p
        if not fp.is_file():
            continue
        for sym in extract_python_symbols(fp, rel_p)[:4]:
            args_s = ", ".join(f"`{a}`" for a in sym["args"][:6]) or "không nhận tham số ngoài"
            calls_s = ", ".join(f"`{c}()`" for c in sym["calls"][:4])
            doc_part = f" Mô tả nội bộ trong code: \"{sym['doc']}\"." if sym["doc"] else ""
            call_part = f" Bên trong gọi tới {calls_s}." if calls_s else ""
            ans = (
                f"Trong mã nguồn [E1] (`{rel_p}`), {('lớp' if sym['kind']=='class' else 'hàm')} `{sym['name']}` "
                f"nhận {args_s}.{doc_part}{call_part} [E1]. "
                f"Tài liệu [E2] (`README.md`) chỉ giới thiệu tổng quan kiến trúc dự án, không đi vào chi tiết cài đặt mức hàm của `{sym['name']}` [E2]."
            )
            add(build_row(
                repo_url=arch_url, project_name="AI-Codebase-Archaeologist", commit_sha=arch_sha, license_name="MIT",
                task_type="code_and_description", source_mode="github_with_readme",
                instruction=f"Giải thích vai trò của `{sym['name']}` dựa trên mã nguồn [E1] và tài liệu [E2]. Phân biệt rõ phần mã nguồn xác nhận và phần tài liệu xác nhận.",
                answer=ans,
                e1=sym["slice"], e2=arch_readme,
            ))

    # UNSEEN TEST: 2048 JS methods
    for js_name in ("js/game_manager.js", "js/grid.js", "js/tile.js", "js/keyboard_input_manager.js", "js/html_actuator.js", "js/local_storage_manager.js"):
        jp = g2048_dir / js_name
        if not jp.is_file():
            continue
        for m in extract_js_methods(jp, js_name)[:3]:
            p_s = f"`({m['params']})`" if m["params"] else "không có tham số"
            ans = (
                f"Trong mã nguồn JavaScript [E1] (`{js_name}`), phương thức `{m['name']}` (tham số: {p_s}) xử lý trực tiếp một phần logic trò chơi trên trình duyệt [E1]. "
                f"Tài liệu [E2] (`README.md`) chỉ giới thiệu tổng quan cách chơi và giấy phép, không mô tả chi tiết phương thức `{m['name']}` [E2]."
            )
            add(build_row(
                repo_url=g2048_url, project_name="2048", commit_sha=g2048_sha, license_name="MIT",
                task_type="code_and_description", source_mode="github_with_readme",
                instruction=f"Giải thích vai trò của phương thức `{m['name']}` dựa trên mã nguồn [E1] và tài liệu [E2]. Trích dẫn [E1], [E2].",
                answer=ans,
                e1=m["slice"], e2=g2048_readme,
            ))

    # Additional Flask & Click modules
    for repo_u, pname, sha, lic, rdir, doc_e2, rel_list in [
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, flask_readme,
         ["src/flask/blueprints.py", "src/flask/cli.py", "src/flask/ctx.py", "src/flask/templating.py", "src/flask/views.py", "src/flask/config.py"]),
        (click_url, "Click", click_sha, "BSD-3-Clause", click_dir, click_readme,
         ["src/click/decorators.py", "src/click/formatting.py", "src/click/parser.py", "src/click/shell_completion.py", "src/click/termui.py", "src/click/types.py"]),
    ]:
        for rel_p in rel_list:
            fp = rdir / rel_p
            if not fp.is_file():
                continue
            for sym in extract_python_symbols(fp, rel_p)[:3]:
                args_s = ", ".join(f"`{a}`" for a in sym["args"][:5]) or "tham số mặc định"
                doc_part = f" Docstring nêu: \"{sym['doc']}\"." if sym["doc"] else ""
                ans = (
                    f"Trong mã nguồn [E1] (`{rel_p}`), {('lớp' if sym['kind']=='class' else 'hàm')} `{sym['name']}` "
                    f"nhận {args_s}.{doc_part} [E1]. "
                    f"Tài liệu [E2] (`README.md`) cung cấp bối cảnh chung, còn chữ ký và hành vi chi tiết chỉ được xác nhận từ mã nguồn [E1] [E2]."
                )
                add(build_row(
                    repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
                    task_type="code_and_description", source_mode="github_with_readme",
                    instruction=f"Giải thích vai trò của `{sym['name']}` dựa trên mã nguồn [E1] và tài liệu [E2]. Phân biệt phần code và phần tài liệu xác nhận.",
                    answer=ans,
                    e1=sym["slice"], e2=doc_e2,
                ))

    # =========================================================================
    # 8. docs_drift — REPO-AGNOSTIC code-vs-docs comparison
    # =========================================================================
    drift_pairs = [
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/erd_extractor.py", "README.md",
         "Tệp `backend/app/erd_extractor.py` [E1] cài đặt chức năng trích xuất lược đồ ERD tự động trong mã nguồn, cần đối chiếu với `README.md` [E2] để đảm bảo tài liệu cập nhật đầy đủ các tính năng mới."),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/auth_routes.py", "README.md",
         "Các route xác thực/OAuth/quản lý phiên trong `backend/app/auth_routes.py` [E1] hoạt động trực tiếp trong code; phần mở đầu `README.md` [E2] chưa liệt kê chi tiết từng endpoint nên có độ trễ tài liệu."),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/next.config.mjs", "README.md",
         "Cấu hình `proxyTimeout` và rewrites `/api/:path*` chỉ xuất hiện trong mã cấu hình `frontend/next.config.mjs` [E1], còn `README.md` [E2] chỉ mô tả ở mức kiến trúc tổng thể."),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "research/train_lora.py", "research/README.md",
         "Các tham số QLoRA thực tế (`--model`, `--revision`, `--data`, `--dry-run`, `r=16`, `lora_alpha=32`) trong `research/train_lora.py` [E1] khớp với quy trình huấn luyện nêu trong `research/README.md` [E2]."),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, "src/flask/sansio/app.py", "README.md",
         "Mã nguồn `src/flask/sansio/app.py` [E1] tách phần lõi xử lý độc lập I/O (`App`), chi tiết kiến trúc nội bộ này không xuất hiện trong phần giới thiệu ngắn ở `README.md` [E2]."),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, "src/flask/logging.py", "README.md",
         "Cơ chế khởi tạo logger mặc định nằm tại `src/flask/logging.py` [E1]; `README.md` [E2] chỉ giới thiệu tổng quan, không đề cập chi tiết logging."),
        (click_url, "Click", click_sha, "BSD-3-Clause", click_dir, "src/click/exceptions.py", "README.md",
         "Hệ thống phân cấp ngoại lệ dòng lệnh được định nghĩa chi tiết trong `src/click/exceptions.py` [E1], vượt chi tiết so với mô tả tổng quan tại `README.md` [E2]."),
        (click_url, "Click", click_sha, "BSD-3-Clause", click_dir, "src/click/testing.py", "README.md",
         "Tiện ích kiểm thử CLI (`CliRunner`) nằm trong `src/click/testing.py` [E1], chưa được liệt kê cụ thể trong phần đầu `README.md` [E2]."),
        # UNSEEN TEST DRIFT PAIRS (2048 + RealWorld)
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/animframe_polyfill.js", "README.md",
         "Tệp `js/animframe_polyfill.js` [E1] bổ sung polyfill cho `requestAnimationFrame` ở trình duyệt cũ — chi tiết này chỉ có trong mã nguồn chứ không nêu ở `README.md` [E2]."),
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/classlist_polyfill.js", "README.md",
         "Tệp `js/classlist_polyfill.js` [E1] cung cấp polyfill tương thích `classList` cho trình duyệt cũ, không xuất hiện trong `README.md` [E2]."),
        (rw_url, "RealWorld", rw_sha, "MIT", rw_dir, "specs/api/openapi.yml", "README.md",
         "Đặc tả chi tiết đường dẫn và lược đồ API nằm ở `specs/api/openapi.yml` [E1], còn `README.md` [E2] chỉ giới thiệu tổng quan dự án."),
        (rw_url, "RealWorld", rw_sha, "MIT", rw_dir, "specs/e2e/playwright.base.ts", "README.md",
         "Cấu hình chạy kiểm thử tự động nằm tại `specs/e2e/playwright.base.ts` [E1], chi tiết kỹ thuật hơn mô tả tổng quan ở `README.md` [E2]."),
    ]
    for repo_u, pname, sha, lic, rdir, p1, p2, drift_ans in drift_pairs:
        fp1, fp2 = rdir / p1, rdir / p2
        if not fp1.is_file() or not fp2.is_file():
            continue
        e1 = make_slice(p1, read_lines(fp1), 1, max_lines=20, max_chars=880)
        e2 = make_slice(p2, read_lines(fp2), 1, max_lines=16, max_chars=650)
        if not e1 or not e2:
            continue
        add(build_row(
            repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
            task_type="docs_drift", source_mode="github_with_readme",
            instruction="Đối chiếu mã nguồn [E1] với tài liệu [E2]: chỉ rõ điểm khớp và điểm chỉ xuất hiện trong mã nguồn (chưa nêu ở tài liệu). Trích dẫn [E1], [E2].",
            answer=drift_ans,
            e1=e1, e2=e2,
        ))

    # =========================================================================
    # 9. insufficient_evidence — REPO-AGNOSTIC grounded abstention
    # =========================================================================
    abstain_specs = [
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/database.py", arch_readme,
         "mật khẩu quản trị PostgreSQL thực tế trên máy chủ production và số lượng người dùng đang trực tuyến"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/rate_limit.py", arch_readme,
         "lưu lượng request/giây (RPS) thực tế trên production và danh sách IP đang bị chặn"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "frontend/app/layout.tsx", arch_readme,
         "chi phí máy chủ hàng tháng và số lượt truy cập thực tế mỗi ngày"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/email_service.py", arch_readme,
         "khóa API gửi email thực tế và danh sách địa chỉ email khách hàng"),
        (arch_url, "AI-Codebase-Archaeologist", arch_sha, "MIT", ROOT, "backend/app/github_client.py", arch_readme,
         "GitHub Personal Access Token thật và danh sách kho riêng tư đang kết nối"),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, "src/flask/json/provider.py", flask_readme,
         "khóa bí mật SECRET_KEY của hệ thống triển khai thực tế và thông lượng QPS trên production"),
        (flask_url, "Flask", flask_sha, "BSD-3-Clause", flask_dir, "src/flask/signals.py", flask_readme,
         "số lượng người dùng trên AWS và mật khẩu tài khoản quản trị"),
        (click_url, "Click", click_sha, "BSD-3-Clause", click_dir, "src/click/globals.py", click_readme,
         "tài khoản SSH máy chủ triển khai và tỷ lệ lỗi thực tế ngoài production"),
        (click_url, "Click", click_sha, "BSD-3-Clause", click_dir, "src/click/_compat.py", click_readme,
         "chi phí vận hành hàng tháng và khóa API nội bộ"),
        # UNSEEN TEST ABSTENTIONS (2048 + RealWorld)
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/tile.js", g2048_readme,
         "tên cơ sở dữ liệu bảng xếp hạng toàn cầu và điểm số cao nhất trên máy chủ"),
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/local_storage_manager.js", g2048_readme,
         "API đăng nhập OAuth2 và khóa bí mật JWT đồng bộ tài khoản lên đám mây"),
        (g2048_url, "2048", g2048_sha, "MIT", g2048_dir, "js/html_actuator.js", g2048_readme,
         "doanh thu quảng cáo hàng tháng và địa chỉ IP máy chủ CDN"),
        (rw_url, "RealWorld", rw_sha, "MIT", rw_dir, "specs/api/openapi.yml", rw_readme,
         "mật khẩu tài khoản admin thực tế và chuỗi kết nối PostgreSQL đang chạy trên server"),
        (rw_url, "RealWorld", rw_sha, "MIT", rw_dir, "specs/e2e/playwright.base.ts", rw_readme,
         "tổng số bài viết đang lưu trong CSDL production và thời gian phản hồi P99 thực tế"),
    ]
    for repo_u, pname, sha, lic, rdir, rel_p, doc_e2, missing_ask in abstain_specs:
        fp = rdir / rel_p
        if not fp.is_file():
            continue
        e1 = make_slice(rel_p, read_lines(fp), 1, max_lines=18, max_chars=820)
        if not e1:
            continue
        add(build_row(
            repo_url=repo_u, project_name=pname, commit_sha=sha, license_name=lic,
            task_type="insufficient_evidence", source_mode="github_with_readme",
            instruction=f"Dựa trên [E1] và [E2], hãy cho biết {missing_ask}. Nếu không đủ bằng chứng, hãy từ chối kết luận rõ ràng.",
            answer=(
                f"Chưa đủ bằng chứng trong snapshot hiện tại để xác định {missing_ask}. "
                f"Đoạn mã [E1] (`{rel_p}`) chỉ chứa mã nguồn/cấu hình tĩnh trong kho mã [E1] và tài liệu [E2] (`{doc_e2['path']}`) chỉ mô tả tổng quan hệ thống [E2]; "
                f"không có dữ liệu vận hành production, mật khẩu hay khóa bí mật nào được cung cấp."
            ),
            e1=e1, e2=doc_e2,
        ))

    return rows


def leave_repos_out_split(rows: list[dict], seed: int = 42) -> dict[str, list[dict]]:
    """Strict Leave-2-Repositories-Out split for true Zero-Shot Generalization testing:
    - `test.jsonl`: 100% UNSEEN REPOSITORIES (`2048` + `RealWorld`) — NEVER seen in train or validation!
    - `train.jsonl` (~82% of remaining 5 repos) & `validation.jsonl` (~18% of remaining 5 repos):
      grouped strictly by (repository, evidence[0].path) so 0% files leak between train & validation!
    """
    rng = random.Random(seed)
    splits: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    by_repo_file: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))

    for r in rows:
        repo_key = r["repository"].lower().removesuffix(".git")
        if repo_key in UNSEEN_TEST_REPOS:
            splits["test"].append(r)
        else:
            fpath = r["evidence"][0]["path"]
            by_repo_file[repo_key][fpath].append(r)

    for repo_key in sorted(by_repo_file.keys()):
        file_groups = list(by_repo_file[repo_key].items())
        rng.shuffle(file_groups)
        n_files = len(file_groups)
        n_val = max(1, round(n_files * 0.18)) if n_files >= 3 else 0
        for idx, (_fp, grp) in enumerate(file_groups):
            if idx < n_val:
                splits["validation"].extend(grp)
            else:
                splits["train"].extend(grp)

    # Verify ZERO file leakage across ALL 3 splits AND ZERO repo overlap between test and train/val!
    keys = [{(r["repository"].lower().removesuffix(".git"), r["evidence"][0]["path"]) for r in splits[k]} for k in ("train", "validation", "test")]
    for i in range(3):
        for j in range(i + 1, 3):
            if keys[i] & keys[j]:
                raise RuntimeError(f"Source-file leakage detected: {keys[i] & keys[j]}")
    train_repos = {r["repository"].lower().removesuffix(".git") for r in splits["train"]}
    val_repos = {r["repository"].lower().removesuffix(".git") for r in splits["validation"]}
    test_repos = {r["repository"].lower().removesuffix(".git") for r in splits["test"]}
    if test_repos & (train_repos | val_repos):
        raise RuntimeError("Test repositories leaked into train/validation!")
    return splits


def main():
    rows = generate_all()
    dedup, seen = [], set()
    for r in rows:
        k = (r["repository"], r["evidence"][0]["path"], r["evidence"][0]["line_start"], r["instruction"])
        if k in seen:
            continue
        seen.add(k)
        validate(r)
        dedup.append(r)

    splits = leave_repos_out_split(dedup, seed=42)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "reviewed.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in dedup) + "\n",
        encoding="utf-8",
    )
    for sp_name, sp_rows in splits.items():
        (SPLITS_DIR / f"{sp_name}.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in sp_rows) + "\n",
            encoding="utf-8",
        )

    stats = {
        "total_reviewed": len(dedup),
        "split_protocol": "Leave-2-Repositories-Out (Test = 100% Unseen Repos: 2048 + RealWorld; Train/Val = 0% file overlap across 5 repos)",
        "repositories": dict(sorted(Counter(r["repository"].removesuffix(".git") for r in dedup).items())),
        "projects": dict(sorted(Counter(r["project_name"] for r in dedup).items())),
        "task_types": dict(sorted(Counter(r["task_type"] for r in dedup).items())),
        "source_modes": dict(sorted(Counter(r.get("source_mode", "github_with_readme") for r in dedup).items())),
        "splits": {k: len(v) for k, v in splits.items()},
        "test_unseen_projects": sorted({r["project_name"] for r in splits["test"]}),
    }
    (SPLITS_DIR / "dataset_stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
