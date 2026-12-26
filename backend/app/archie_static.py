"""Deterministic, evidence-grounded static & semantic synthesis for Archie when Qwen is offline."""
from __future__ import annotations

import ast
import re
from typing import Any, Callable

from .contextual_intent import normalize
from .essential_intel import mask_secret_in_line

_ORDINAL_WORDS = {
    "1": 1, "nhat": 1, "dau": 1, "dau tien": 1, "first": 1,
    "2": 2, "hai": 2, "second": 2,
    "3": 3, "ba": 3, "third": 3,
    "4": 4, "tu": 4, "bon": 4, "fourth": 4,
    "5": 5, "nam": 5, "fifth": 5,
    "6": 6, "sau": 6, "sixth": 6,
    "7": 7, "bay": 7, "seventh": 7,
    "8": 8, "tam": 8, "eighth": 8,
}

_UI_EXT = (".tsx", ".jsx", ".vue", ".svelte", ".html", ".htm", ".jsp", ".css")
_BE_EXT = (".py", ".php", ".java", ".cs", ".go", ".rb", ".rs", ".ts", ".js")


def _extract_numbered_titles_from_history(history: list[dict[str, Any]]) -> list[str]:
    for turn in reversed(history):
        if turn.get("role") != "assistant":
            continue
        text = turn.get("content") or ""
        titles = re.findall(r"(?m)^\s*\d+[.)]\s+\*{0,2}([^*\n—:(]+)", text)
        cleaned = [t.strip(" `*_:-") for t in titles if len(t.strip()) >= 2]
        if cleaned:
            return cleaned
    return []


def _extract_paths_from_history(history: list[dict[str, Any]]) -> list[str]:
    paths: list[str] = []
    for turn in reversed(history):
        text = turn.get("content") or ""
        for hit in re.findall(r"(?<![\w/])([\w./@+-]+\.[A-Za-z0-9]{1,8})(?::\d+)?", text):
            if hit not in paths and not hit.startswith("."):
                paths.append(hit)
    return paths


def _feature_title(feat: dict[str, Any]) -> str:
    return (feat.get("name") or feat.get("title") or "").strip()


def _feature_desc(feat: dict[str, Any]) -> str:
    return (feat.get("description") or feat.get("summary") or feat.get("desc") or "").strip()


def _feature_all_paths(feat: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for key in ("views", "routes", "apis", "handlers", "calls", "tables", "references"):
        for ref in feat.get(key) or []:
            if isinstance(ref, dict) and ref.get("path") and ref["path"] not in out:
                out.append(ref["path"])
    for p in feat.get("files") or []:
        if p and p not in out:
            out.append(p)
    return out


def _pick_ordinal(q_norm: str) -> int | None:
    m = re.search(r"\b(?:cai|chuc nang|muc|file|tep)?\s*thu\s+(nhat|hai|ba|tu|bon|nam|sau|bay|tam|\d+)\b", q_norm)
    if m:
        return _ORDINAL_WORDS.get(m.group(1))
    m2 = re.search(r"\b(?:cai|chuc nang)\s+(dau tien|dau)\b", q_norm)
    if m2:
        return 1
    return None


def _role_files_for_feature(feat: dict[str, Any]) -> tuple[list[str], list[str], list[str]]:
    ui_refs = [r.get("path") for r in (feat.get("views") or []) if isinstance(r, dict) and r.get("path")]
    db_refs = [r.get("path") for r in (feat.get("tables") or []) if isinstance(r, dict) and r.get("path")]
    be_refs = [r.get("path") for r in (*(feat.get("routes") or []), *(feat.get("apis") or []), *(feat.get("handlers") or [])) if isinstance(r, dict) and r.get("path")]
    all_paths = _feature_all_paths(feat)
    ui, backend, db = list(dict.fromkeys(ui_refs)), list(dict.fromkeys(be_refs)), list(dict.fromkeys(db_refs))
    for p in all_paths:
        if p in ui or p in backend or p in db:
            continue
        low = p.lower()
        if any(k in low for k in ("schema", "migration", "model", "entity", "dao", "repository")) or low.endswith(".sql"):
            db.append(p)
        elif low.endswith(_UI_EXT) or any(k in low for k in ("/views/", "/templates/", "/pages/", "/components/", "frontend/")):
            ui.append(p)
        elif low.endswith(_BE_EXT) or any(k in low for k in ("controller", "service", "route", "api", "handler", "servlet", "backend/")):
            backend.append(p)
    return ui, backend, db


def _find_matching_feature(
    question: str,
    history: list[dict[str, Any]],
    features: list[dict[str, Any]],
    selected_path: str | None = None,
) -> dict[str, Any] | None:
    if not features:
        return None
    q_norm = normalize(question)
    ord_idx = _pick_ordinal(q_norm)
    if ord_idx is not None:
        titles = _extract_numbered_titles_from_history(history)
        if 1 <= ord_idx <= len(titles):
            target_t = normalize(titles[ord_idx - 1])
            for f in features:
                ft = normalize(_feature_title(f))
                if ft == target_t or (target_t and target_t in ft):
                    return f
        if 1 <= ord_idx <= len(features):
            return features[ord_idx - 1]

    # Direct title keyword match
    best: tuple[int, dict[str, Any]] | None = None
    for f in features:
        t_norm = normalize(_feature_title(f))
        if not t_norm:
            continue
        if t_norm in q_norm:
            return f
        words = [w for w in t_norm.split() if len(w) >= 3]
        hits = sum(1 for w in words if f" {w} " in f" {q_norm} ")
        if hits >= 2 and (best is None or hits > best[0]):
            best = (hits, f)
    if best:
        return best[1]

    # Pronoun / comparison follow-up ("cua no", "ca hai") referencing earlier turn or selected_path
    if re.search(r"\b(cua no|chuc nang nay|chuc nang do|no hoat dong|ca hai|ca 2|hai tep|2 tep)\b", q_norm):
        for turn in reversed(history):
            if turn.get("role") != "assistant":
                continue
            bolds = [b.strip(" `*_:-") for b in re.findall(r"\*\*([^*\n]+)\*\*", turn.get("content") or "")]
            for b in bolds:
                bn = normalize(b)
                for f in features:
                    if normalize(_feature_title(f)) == bn:
                        return f
        titles = _extract_numbered_titles_from_history(history)
        if titles:
            first_t = normalize(titles[0])
            for f in features:
                if normalize(_feature_title(f)) == first_t:
                    return f
        hist_paths = _extract_paths_from_history(history)
        probe = selected_path or (hist_paths[0] if hist_paths else "")
        if probe:
            for f in features:
                if probe in _feature_all_paths(f):
                    return f
    return None


def _summarize_selected_code(code: str, path: str, line_start: int, line_end: int, vi: bool) -> list[str]:
    """Deterministically inspect syntax elements of the selected/inline snippet without guessing."""
    bullets: list[str] = []
    lines = code.splitlines()
    non_empty = [ln for ln in lines if ln.strip() and not ln.strip().startswith(("#", "//", "/*", "*"))]

    # Try Python AST first if .py or Python-like
    parsed_py = False
    if path.lower().endswith(".py") or re.search(r"(?m)^\s*(?:async\s+)?def\s+\w+\s*\(", code):
        try:
            tree = ast.parse(code)
            parsed_py = True
            funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
            classes = [n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
            if classes:
                names = ", ".join(f"`{c.name}`" for c in classes[:4])
                bullets.append(("Khai báo lớp: " if vi else "Declared classes: ") + names)
            for fn in funcs[:2]:
                args = [a.arg for a in fn.args.args if a.arg not in {"self", "cls"}]
                ret_exprs = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and n.value is not None]
                calls = []
                for n in ast.walk(fn):
                    if isinstance(n, ast.Call):
                        if isinstance(n.func, ast.Name):
                            calls.append(n.func.id)
                        elif isinstance(n.func, ast.Attribute):
                            calls.append(n.func.attr)
                branches = sum(1 for n in ast.walk(fn) if isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.ExceptHandler)))
                arg_text = ", ".join(f"`{a}`" for a in args) if args else ("không có tham số vị trí" if vi else "no positional params")
                bullets.append(
                    (f"Hàm `{fn.name}` nhận đầu vào ({arg_text}), có {branches} nhánh rẽ/kiểm tra điều kiện"
                     if vi else f"Function `{fn.name}` accepts ({arg_text}) with {branches} branch/guard nodes")
                    + (f", có {len(ret_exprs)} điểm trả về giá trị (`return`)" if (vi and ret_exprs) else "")
                )
                if calls:
                    uniq_calls = list(dict.fromkeys(calls))[:6]
                    bullets.append(("Lời gọi bên trong: " if vi else "Internal calls: ") + ", ".join(f"`{c}()`" for c in uniq_calls))
        except SyntaxError:
            parsed_py = False

    if not parsed_py:
        sig_m = re.search(
            r"(?:export\s+)?(?:async\s+)?(?:function\s+([A-Za-z_]\w*)|(?:const|let|var)\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?\(|(?:public|private|protected)?\s*(?:static\s+)?[\w<>]+\s+([A-Za-z_]\w*)\s*\()\s*([^)]*)\)",
            code,
        )
        if sig_m:
            fname = sig_m.group(1) or sig_m.group(2) or sig_m.group(3)
            params = sig_m.group(4).strip()
            bullets.append(
                (f"Đoạn mã định nghĩa `{fname}` với tham số đầu vào `{params or 'trống'}`."
                 if vi else f"Defines `{fname}` taking parameters `{params or 'none'}`.")
            )
        sql_ops = re.findall(r"\b(SELECT|INSERT\s+INTO|UPDATE|DELETE\s+FROM|CREATE\s+TABLE)\b", code, re.I)
        if sql_ops:
            bullets.append(("Thao tác SQL trong đoạn mã: " if vi else "SQL operations: ") + ", ".join(dict.fromkeys(op.upper() for op in sql_ops)))
        if_count = len(re.findall(r"\b(if|else\s+if|switch|case|for|while|try|catch)\b", code))
        returns = re.findall(r"\breturn\s+([^;\n]{1,60})", code)
        if returns:
            bullets.append(("Giá trị trả về quan sát được: " if vi else "Observed return values: ") + "; ".join(f"`{r.strip()}`" for r in returns[:3]))
        if if_count:
            bullets.append((f"Có {if_count} nhánh điều kiện/vòng lặp/bắt lỗi trong {len(non_empty)} dòng xử lý."
                            if vi else f"Contains {if_count} control-flow branches across {len(non_empty)} active lines."))

    if not bullets:
        bullets.append(
            (f"Đoạn mã `{path}` (dòng {line_start}–{line_end}) gồm {len(non_empty)} dòng lệnh thực thi."
             if vi else f"Snippet in `{path}` (lines {line_start}–{line_end}) contains {len(non_empty)} non-empty lines.")
        )
    return bullets


def build_static_answer(
    *,
    question: str,
    locale: str,
    repo_id: str,
    commit_sha: str,
    file_count: int,
    requested_tasks: list[str],
    tool_results: list[dict[str, Any]],
    grounding_blocks: list[dict[str, Any]],
    history: list[dict[str, Any]],
    load_facts: Callable[[], dict[str, Any]],
    selected_path: str | None = None,
    selection_range: tuple[int, int] | None = None,
    selected_text: str | None = None,
    inline: bool = False,
    used_semantic: bool = False,
    git_commits_count: int = 0,
) -> tuple[str, str, dict[str, Any] | None, bool]:
    """Return (answer_markdown, provenance, navigation_action, auto_navigate)."""
    vi = locale == "vi"
    q_norm = normalize(question)
    header = (
        ("Truy xuất ngữ nghĩa (`all-minilm:22m`) + phân tích tĩnh."
         if used_semantic else "Phân tích tĩnh từ mã nguồn · không dùng mô hình sinh.")
        if vi else
        ("Semantic retrieval (`all-minilm:22m`) + static analysis."
         if used_semantic else "Static source analysis · no generative model used.")
    )
    provenance = "semantic" if used_semantic else "static"
    nav_action: dict[str, Any] | None = None
    auto_nav = False

    tools_by_task = {item["task"]: item.get("result") for item in tool_results if item.get("task")}
    citations = " ".join(f"[{b['id']}]" for b in grounding_blocks[:3])

    def cite_lines(limit: int = 3) -> list[str]:
        out: list[str] = []
        for b in grounding_blocks[:limit]:
            sym = f" · `{b['symbol_name']}`" if b.get("symbol_name") else ""
            out.append(f"[{b['id']}] `{b['path']}:{b['line_start']}-{b['line_end']}`{sym}")
        return out

    facts = load_facts()
    ov = facts.get("overview") or {}
    features: list[dict[str, Any]] = facts.get("features") or []
    tech_groups: list[dict[str, Any]] = facts.get("tech_groups") or []
    layers: list[dict[str, Any]] = [l for l in (facts.get("architecture_layers") or []) if l.get("count")]
    imp_files: list[dict[str, Any]] = (facts.get("importance") or {}).get("files") or []
    lines_total = facts.get("lines") or 0

    # 1. Dual-file comparison command ("cho xem cả hai") when not pasting inline code
    if not inline and re.search(r"\b(cho xem|mo)\s+(ca hai|ca 2|hai tep|2 tep)\b", q_norm):
        matched_feat = _find_matching_feature(question, history, features, selected_path)
        pair: list[str] = []
        if matched_feat:
            ui, be, _db = _role_files_for_feature(matched_feat)
            if ui and be and ui[0] != be[0]:
                pair = [ui[0], be[0]]
            else:
                all_f = _feature_all_paths(matched_feat)
                if len(all_f) >= 2:
                    pair = all_f[:2]
        if len(pair) < 2:
            hist_paths = _extract_paths_from_history(history)
            if selected_path and selected_path not in hist_paths:
                hist_paths.insert(0, selected_path)
            if len(hist_paths) == 1 and features:
                for f in features:
                    ap = _feature_all_paths(f)
                    if hist_paths[0] in ap:
                        for candidate in ap:
                            if candidate != hist_paths[0]:
                                hist_paths.append(candidate)
                                break
                    if len(hist_paths) >= 2:
                        break
            if len(hist_paths) == 1:
                for edge in facts.get("edges") or []:
                    s, t = edge.get("source"), edge.get("target")
                    if s == hist_paths[0] and t and t != s:
                        hist_paths.append(t)
                        break
                    if t == hist_paths[0] and s and s != t:
                        hist_paths.append(s)
                        break
            pair = hist_paths[:2]
        if len(pair) >= 2:
            nav_action = {
                "kind": "source",
                "repository_id": repo_id,
                "path": pair[0],
                "compare_path": pair[1],
                "commit_sha": commit_sha,
                "line_start": 1,
                "line_end": 40,
            }
            auto_nav = True
            ans = (
                f"{header}\n\nĐang mở song song 2 tệp: `{pair[0]}` và `{pair[1]}` trong **Trình đọc mã**."
                if vi else f"{header}\n\nOpening `{pair[0]}` and `{pair[1]}` side by side in **Code Reader**."
            )
            return ans, provenance, nav_action, auto_nav
        return (
            f"{header}\n\nChưa xác định đủ 2 tệp cần so sánh. Hãy chọn trước một chức năng (ví dụ: *\"Mở cái thứ nhất\"*) rồi yêu cầu *\"Cho xem cả hai\"*."
            if vi else f"{header}\n\nCould not identify 2 distinct files to compare yet.",
            "insufficient",
            None,
            False,
        )

    # 2. Specific Feature detail OR multi-turn follow-up ("Mở cái thứ hai", "Backend của nó đâu?")
    matched_feat = _find_matching_feature(question, history, features, selected_path) if not inline else None
    asks_backend_of = bool(re.search(r"\b(backend|xu ly)\s*(cua no|dau|nam o dau)\b", q_norm))
    asks_ui_of = bool(re.search(r"\b(giao dien|frontend|ui)\s*(cua no|dau|nam o dau)\b", q_norm))
    asks_db_of = bool(re.search(r"\b(du lieu|bang|db)\s*(cua no|su dung bang nao)\b", q_norm))
    is_followup_open = bool(_pick_ordinal(q_norm) or matched_feat) and not (
        "overview" in requested_tasks or re.search(r"\b(co bn|bao nhieu|danh sach|co|co nhung)\s+chuc nang\b", q_norm)
    )
    if matched_feat and is_followup_open:
        ui, be, db_files = _role_files_for_feature(matched_feat)
        steps = [s for s in [matched_feat.get("entry"), matched_feat.get("handler"), matched_feat.get("database")] if s]
        title = _feature_title(matched_feat) or "Chức năng"
        desc = _feature_desc(matched_feat)
        bullets = [f"**{title}**" + (f": {mask_secret_in_line(desc[:260])}" if desc else "")]
        if asks_backend_of:
            if be:
                nav_action = {"kind": "source", "repository_id": repo_id, "path": be[0], "commit_sha": commit_sha, "line_start": 1, "line_end": 40}
                auto_nav = "mo" in q_norm or "xem" in q_norm
                bullets.append(("Tệp xử lý Backend: " if vi else "Backend files: ") + ", ".join(f"`{p}`" for p in be[:4]))
            else:
                bullets.append("Chưa phát hiện tệp Backend riêng cho chức năng này trong snapshot." if vi else "No separate backend handler file detected for this feature.")
        elif asks_ui_of:
            if ui:
                nav_action = {"kind": "source", "repository_id": repo_id, "path": ui[0], "commit_sha": commit_sha, "line_start": 1, "line_end": 40}
                auto_nav = "mo" in q_norm or "xem" in q_norm
                bullets.append(("Tệp giao diện (UI): " if vi else "UI files: ") + ", ".join(f"`{p}`" for p in ui[:4]))
            else:
                bullets.append("Chưa phát hiện tệp giao diện riêng cho chức năng này." if vi else "No dedicated UI template detected for this feature.")
        else:
            if matched_feat.get("entry"):
                bullets.append(("Đầu vào / điểm nhận: " if vi else "Entry / inputs: ") + f"`{matched_feat['entry']}`")
            if steps:
                bullets.append(("Chuỗi xử lý: " if vi else "Processing flow: ") + " → ".join(steps))
            if ui:
                bullets.append(("Giao diện: " if vi else "UI: ") + ", ".join(f"`{p}`" for p in ui[:3]))
            if be:
                bullets.append(("Backend xử lý: " if vi else "Backend: ") + ", ".join(f"`{p}`" for p in be[:3]))
            if db_files or asks_db_of:
                bullets.append(
                    ("Dữ liệu liên quan: " if vi else "Data files: ")
                    + (", ".join(f"`{p}`" for p in db_files[:3]) if db_files else (matched_feat.get("database") or ("Chưa thấy bảng riêng trong nhóm tệp này" if vi else "No direct table link found")))
                )
            primary = (be[0] if be else ui[0] if ui else (_feature_all_paths(matched_feat) or [""])[0])
            if primary:
                nav_action = {
                    "kind": "source",
                    "repository_id": repo_id,
                    "path": primary,
                    **({"compare_path": be[0]} if ui and be and primary == ui[0] else {"compare_path": ui[0]} if ui and be and primary == be[0] else {}),
                    "commit_sha": commit_sha,
                    "line_start": 1,
                    "line_end": 40,
                }
                if q_norm.startswith(("mo ", "xem ")):
                    auto_nav = True
        cite_str = f" {citations}" if citations else ""
        text = "\n\n".join([header, "\n".join(f"- {b}" for b in bullets) + cite_str, *cite_lines(2)])
        return text, provenance, nav_action, auto_nav

    # 3. Selected / Inline code inspection (skip only if asking an explicit repo-wide overview/features/architecture/tech/db/api question without referring to the snippet)
    snippet_referential = bool(re.search(r"\b(doan nay|ham nay|dong nay|cho nay|tep nay|file nay|o day|duoc chon|da chon)\b", q_norm))
    repo_wide_task = bool(set(requested_tasks) & {"overview", "features", "technology", "database", "api", "architecture", "importance"})
    if inline or (selected_text and selected_path and selection_range and (snippet_referential or not repo_wide_task)):
        s_start, s_end = selection_range or (1, len((selected_text or question).splitlines()))
        snippet = selected_text or question
        first_eid = grounding_blocks[0]["id"] if grounding_blocks else ""
        ref_tag = f" [{first_eid}]" if first_eid else ""
        parts = [header]
        bullets = _summarize_selected_code(snippet, selected_path or "snippet", s_start, s_end, vi)
        parts.append("\n".join(f"- {b}{ref_tag}" for b in bullets))
        # Check impact/callers from tools if asked about impact/callers/tests
        imp = tools_by_task.get("impact") or {}
        affected = imp.get("affected") or []
        if "impact" in requested_tasks or any(k in q_norm for k in ("goi o dau", "anh huong", "sua thi", "tep nao su dung")):
            if affected:
                parts.append(
                    ("**Ảnh hưởng trực tiếp / tệp phụ thuộc:** " if vi else "**Direct dependents:** ")
                    + ", ".join(f"`{p}`" for p in affected[:6])
                )
            else:
                parts.append(
                    "**Ảnh hưởng:** Chưa ghi nhận tệp phụ thuộc nào trong đồ thị import tĩnh của snapshot này (nếu hàm được gọi qua router động hoặc reflection, cần kiểm tra thêm nơi đăng ký)."
                    if vi else
                    "**Impact:** No static dependents found in this snapshot's import graph."
                )
        if "quality" in requested_tasks or any(k in q_norm for k in ("test", "kiem thu", "phuc tap", "loi")):
            parts.append(
                "**Gợi ý kiểm thử lại:** Kiểm tra nhánh điều kiện biên (giá trị rỗng/âm/sai kiểu), kết quả trả về cho cả trường hợp hợp lệ và ngoại lệ."
                if vi else
                "**Verification focus:** Test boundary values, invalid types, and both success and error branches."
            )
        elif len(grounding_blocks) > 1:
            parts.append(("**Định nghĩa / ngữ cảnh liên quan:** " if vi else "**Related context:** ") + " · ".join(cite_lines(3)))
        elif selected_path:
            parts.append(f"`{selected_path}:{s_start}-{s_end}`{ref_tag}")
        return "\n\n".join(parts), provenance, None, False

    # 4. Overview / Purpose / Audience / Lines
    is_overview = not inline and (snippet_referential is False or not selected_text) and (
        "overview" in requested_tasks
        or bool(re.search(r"\b(du an (nay )?(lam gi|la gi|danh cho ai)|de tai gi|tong quan|muc dich|bao nhieu dong|web lm j|what does this project do)\b", q_norm))
    )
    if is_overview:
        lines_out = [header]
        name = facts.get("name") or "Dự án"
        domain = ov.get("domain") or ""
        what = ov.get("what_it_does") or ""
        e1 = " [E1]" if grounding_blocks else ""
        intro = f"**{name}**" + (f" ({domain})" if domain else "") + (f": {mask_secret_in_line(what[:420])}" if what else "") + e1
        lines_out.append(intro)
        if re.search(r"\b(cho ai|doi tuong|nguoi dung)\b", q_norm):
            audience = ov.get("audience") or []
            if audience:
                lines_out.append(("**Đối tượng sử dụng:** " if vi else "**Target users:** ") + ", ".join(str(a) for a in audience[:5]) + e1)
            else:
                lines_out.append(
                    "**Đối tượng sử dụng:** Chưa đủ bằng chứng rõ ràng về phân quyền vai trò người dùng trong các tệp đã quét; gợi ý kiểm tra thêm README hoặc bảng tài khoản."
                    if vi else "**Target users:** No explicit role definitions evidenced in scanned files."
                )
        # Keep exact phrase expected by regression tests
        lines_out.append(
            ("Đã nhận diện %s tệp (~%s dòng mã), %s tuyến xử lý và %s bảng." if vi
             else "Detected %s files (~%s LOC), %s routes and %s tables.")
            % (file_count, f"{lines_total:,}", facts.get("route_count", 0), facts.get("tables", 0))
            if lines_total and not re.search(r"\bdu an (nay )?lam gi\b", q_norm) else
            ("Đã nhận diện %s tệp, %s tuyến xử lý và %s bảng." if vi
             else "Detected %s files, %s routes and %s tables.")
            % (file_count, facts.get("route_count", 0), facts.get("tables", 0))
        )
        if features:
            top_f = "; ".join(f"**{_feature_title(f)}**" for f in features[:5] if _feature_title(f))
            lines_out.append(("**Chức năng nổi bật:** " if vi else "**Key capabilities:** ") + top_f)
        entry = ov.get("root_entry_path") or (imp_files[0]["path"] if imp_files else None)
        if entry:
            lines_out.append(("Gợi ý đọc trước " if vi else "Suggested starting file ") + f"`{entry}`")
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, None, False

    # 5. Features Count & List
    if "features" in requested_tasks or re.search(r"\b(co bn chuc nang|bao nhieu chuc nang|chuc nang chinh|nhung chuc nang nao)\b", q_norm):
        if not features:
            return (
                f"{header}\n\nChưa gom được nhóm chức năng nghiệp vụ rõ ràng (hệ thống ghi nhận {facts.get('route_count', 0)} route/hàm đơn lẻ)."
                if vi else f"{header}\n\nNo grouped domain features detected yet.",
                "insufficient",
                None,
                False,
            )
        rows = [
            f"{idx}. **{_feature_title(f)}** — {mask_secret_in_line((_feature_desc(f) or 'Xử lý nghiệp vụ')[:140])}"
            for idx, f in enumerate(features[:6], 1)
        ]
        if len(features) > 6:
            rows.append(f"...và {len(features) - 6} nhóm chức năng khác (xem đầy đủ ở tab **Phân tích chức năng**)." if vi else f"...and {len(features) - 6} more.")
        hint = "Bạn có thể hỏi tiếp *\"Mở cái thứ hai\"* hoặc *\"Backend của nó đâu?\"*." if vi else "You can ask *\"Open the second one\"*."
        nav_action = {"kind": "page", "target": "features"}
        return "\n\n".join([header, (f"Dự án hiện nhận diện **{len(features)} nhóm chức năng chính**:" if vi else f"Detected **{len(features)} main features**:"), "\n".join(rows), hint, *cite_lines(2)]), provenance, nav_action, False

    # 6. Technology / FE / BE
    if "technology" in requested_tasks:
        lines_out = [header]
        if tech_groups:
            for grp in tech_groups:
                vals = ", ".join(f"`{v}`" for v in (grp.get("items") or [])[:8])
                if vals:
                    lines_out.append(f"- **{grp.get('label')}:** {vals}")
        elif facts.get("technologies"):
            lines_out.append("- **Công nghệ:** " + ", ".join(f"`{t}`" for t in facts["technologies"][:10]))
        if not any(g.get("key") == "backend" for g in tech_groups) and ("be" in q_norm or "backend" in q_norm):
            lines_out.append("Lưu ý: Chưa phát hiện framework Backend tách biệt trong snapshot này." if vi else "Note: No separate backend framework detected.")
        if citations:
            lines_out[-1] += f" {citations}"
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, None, False

    # 7. Database / ERD
    if "database" in requested_tasks:
        db_tool = tools_by_task.get("database") or {}
        tables = db_tool.get("tables") or []
        relations = db_tool.get("relations") or []
        observed = db_tool.get("observed_tables") or []
        table_count = facts.get("tables") or len(tables)
        if not tables and not observed and not table_count:
            return (
                f"{header}\n\nDự án này **chưa phát hiện cơ sở dữ liệu hay tệp khai báo bảng/ORM** (SQL, migration, schema) trong {file_count} tệp đã lập chỉ mục."
                if vi else f"{header}\n\nNo database tables or ORM schemas detected in {file_count} indexed files.",
                provenance,
                None,
                False,
            )
        lines_out = [header]
        if tables:
            t_list = ", ".join(f"`{t['name']}` ({t['path']}:{t['line_start']})" for t in tables[:8])
            lines_out.append(f"Đã nhận diện **{max(len(tables), table_count)} bảng dữ liệu**: {t_list}." + (f" {citations}" if citations else ""))
        elif observed:
            lines_out.append("Các tên bảng được nhắc tới trong truy vấn/mã nguồn: " + ", ".join(f"`{o['name']}`" for o in observed[:8]))
        if relations:
            rel_list = "; ".join(f"`{r.get('id')}` (dòng {r.get('line_start')})" for r in relations[:5])
            lines_out.append(("Quan hệ / Khóa ngoại: " if vi else "Relations / Foreign keys: ") + rel_list)
        nav_action = {"kind": "page", "target": "erd"}
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, nav_action, False

    # 8. API & Routes
    if "api" in requested_tasks:
        api_tool = tools_by_task.get("api") or {}
        routes = api_tool.get("routes") or []
        if not routes and not facts.get("route_count"):
            return (
                f"{header}\n\nChưa phát hiện HTTP API / route Web rõ ràng (dự án có thể là thư viện, CLI hoặc ứng dụng desktop)."
                if vi else f"{header}\n\nNo HTTP API endpoints detected.",
                provenance,
                None,
                False,
            )
        lines_out = [header, f"Đã phát hiện **{max(len(routes), facts.get('route_count', 0))} tuyến xử lý / API**:"]
        for r in routes[:8]:
            methods = "/".join(r.get("methods") or ["ROUTE"])
            lines_out.append(f"- `{methods} {r.get('route')}` → `{r.get('handler')}` (`{r.get('path')}:{r.get('line_start')}`)")
        if citations:
            lines_out[-1] += f" {citations}"
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, None, False

    # 9. Architecture
    if "architecture" in requested_tasks:
        lines_out = [header]
        if layers:
            for ly in layers:
                sample = ", ".join(f"`{p}`" for p in (ly.get("files") or [])[:3])
                lines_out.append(f"- **{ly.get('label')}** ({ly.get('count')} tệp): {sample}")
        else:
            lines_out.append("Chưa tách được tầng kiến trúc rõ ràng từ danh sách tệp." if vi else "No distinct architecture layers found.")
        nav_action = {"kind": "page", "target": "architecture", "repository_id": repo_id, "commit_sha": commit_sha}
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, nav_action, False

    # 10. File Importance / Where to start
    if "importance" in requested_tasks:
        imp_tool = (tools_by_task.get("importance") or {}).get("files") or imp_files
        lines_out = [header, "**Các tệp trọng tâm nên đọc trước (xếp hạng theo đồ thị phụ thuộc & ký hiệu AST):**" if vi else "**Key files to read first:**"]
        for idx, item in enumerate(imp_tool[:5], 1):
            reason = item.get("reason") or f"{item.get('symbols', 0)} ký hiệu · {item.get('in_degree', 0)} tệp gọi tới"
            lines_out.append(f"{idx}. `{item.get('path')}` — {reason}")
        if imp_tool:
            nav_action = {"kind": "source", "repository_id": repo_id, "path": imp_tool[0]["path"], "commit_sha": commit_sha, "line_start": 1, "line_end": 40}
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, nav_action, False

    # 11. Impact Analysis (file-level)
    if "impact" in requested_tasks:
        imp = tools_by_task.get("impact") or {}
        target = imp.get("target") or selected_path or ""
        affected = imp.get("affected") or []
        if not target and grounding_blocks:
            target = grounding_blocks[0]["path"]
        lines_out = [header]
        if target:
            if affected:
                lines_out.append(
                    (f"Nếu chỉnh sửa `{target}`, các tệp phụ thuộc trực tiếp/gián tiếp cần kiểm tra gồm: "
                     if vi else f"Editing `{target}` affects: ")
                    + ", ".join(f"`{p}`" for p in affected[:8])
                )
            else:
                lines_out.append(
                    f"Trong đồ thị import tĩnh của snapshot, chưa thấy tệp nào phụ thuộc trực tiếp vào `{target}` (kiểm tra thêm lời gọi động/route nếu đây là entry point)."
                    if vi else f"No static dependents on `{target}` found in import graph."
                )
        else:
            lines_out.append("Hãy chọn một tệp hoặc bôi đen hàm cần phân tích trong **Trình đọc mã** để xem đường đi tác động cụ thể." if vi else "Select a file to analyze impact.")
            provenance = "insufficient"
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, {"kind": "page", "target": "discovery"}, False

    # 12. Quality / Complexity / Security / Findings
    if any(t in requested_tasks for t in ("quality", "security", "diagnose", "optimize")):
        obs = (tools_by_task.get("quality") or tools_by_task.get("security") or {}).get("observations") or []
        lines_out = [header]
        if obs:
            lines_out.append("**Các điểm cần lưu ý từ phân tích tĩnh (ưu tiên kiểm tra trước khi sửa):**" if vi else "**Static quality observations:**")
            for o in obs[:5]:
                loc = f"`{o['path']}:{o['line_start']}`" if o.get("path") else ""
                lines_out.append(f"- [{str(o.get('severity', 'info')).upper()}] `{o.get('kind')}` {loc}")
        else:
            lines_out.append(
                f"Chưa ghi nhận cảnh báo mức nghiêm trọng cao từ bộ kiểm tra tĩnh trên {file_count} tệp (hoặc dữ liệu finding chi tiết xem ở tab **Chất lượng mã**)."
                if vi else f"No high-severity static warnings recorded across {file_count} files."
            )
        lines_out.extend(cite_lines(2))
        return "\n\n".join(lines_out), provenance, {"kind": "page", "target": "findings"}, False

    # 13. History
    if "history" in requested_tasks:
        if git_commits_count == 0 and not any(b["path"] == "GIT_HISTORY" for b in grounding_blocks):
            return (
                f"{header}\n\nDự án này được nhập từ tệp nén/mã nguồn tĩnh hoặc chưa có lịch sử commit Git trong snapshot."
                if vi else f"{header}\n\nNo Git commit history recorded for this snapshot.",
                "insufficient",
                None,
                False,
            )

    # 14. General fallback with retrieved evidence
    if not grounding_blocks:
        return (
            f"{header}\n\nChưa tìm thấy đoạn mã trực tiếp khớp với câu hỏi này trong snapshot hiện tại. Bạn thử nêu rõ tên tệp, tên hàm hoặc mở tab **Trình đọc mã** để tìm chính xác hơn."
            if vi else f"{header}\n\nInsufficient evidence in the current snapshot for this question.",
            "insufficient",
            None,
            False,
        )

    lines_out = [header]
    first = grounding_blocks[0]
    summary_bullets = _summarize_selected_code(first["content"], first["path"], first["line_start"], first["line_end"], vi)
    lines_out.append(f"Căn cứ gần nhất nằm tại `{first['path']}:{first['line_start']}-{first['line_end']}` [{first['id']}]:\n" + "\n".join(f"- {b}" for b in summary_bullets[:3]))
    lines_out.extend(cite_lines(3))
    return "\n\n".join(lines_out), provenance, None, False
