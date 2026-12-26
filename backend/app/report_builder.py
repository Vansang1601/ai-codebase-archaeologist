from __future__ import annotations
import io
import json
from datetime import datetime, timezone
from typing import Any
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import AnalysisJob, CodeFile, CommitRecord, Dependency, Finding, Repository, Snapshot, Symbol


ALL_SECTION_KEYS = [
    "cover",
    "overview",
    "features",
    "languages_tech",
    "architecture",
    "four_pillars",
    "directory_tree",
    "dependencies",
    "git_history",
    "evidence",
    "limitations",
]

TEMPLATE_DEFAULTS = {
    "academic": {
        "label": "Báo cáo học tập / đồ án",
        "slug": "DoAn",
        "sections": ALL_SECTION_KEYS,
    },
    "onboarding": {
        "label": "Tài liệu giới thiệu cho người mới (Onboarding)",
        "slug": "Onboarding",
        "sections": ["cover", "overview", "features", "languages_tech", "architecture", "directory_tree", "dependencies", "git_history", "limitations"],
    },
    "summary1p": {
        "label": "Tóm tắt nhanh 1 trang",
        "slug": "TomTat1Trang",
        "sections": ["cover", "overview", "features", "languages_tech", "four_pillars"],
    },
}


def build_report_data(
    db: Session,
    repo: Repository,
    snapshot: Snapshot,
    template: str = "academic",
    selected_sections: list[str] | None = None,
    summary: dict | None = None,
) -> dict[str, Any]:
    """Tổng hợp dữ liệu báo cáo chuẩn 11 mục dùng chung cho cả Xem trước A4 và Xuất DOCX/PDF/MD."""
    tpl = TEMPLATE_DEFAULTS.get(template, TEMPLATE_DEFAULTS["academic"])
    sections = [s for s in (selected_sections or tpl["sections"]) if s in ALL_SECTION_KEYS]
    if not sections:
        sections = tpl["sections"]

    summary_data = summary or {}
    if not summary and snapshot.summary_json:
        try:
            summary_data = json.loads(snapshot.summary_json)
        except Exception:
            summary_data = {}

    latest_job = db.scalar(
        select(AnalysisJob).where(AnalysisJob.repository_id == repo.id, AnalysisJob.snapshot_id == snapshot.id).order_by(AnalysisJob.created_at.desc()).limit(1)
    )
    elapsed_sec = 0
    if latest_job and latest_job.created_at and latest_job.updated_at:
        elapsed_sec = max(0, int((latest_job.updated_at - latest_job.created_at).total_seconds()))

    files = list(db.scalars(select(CodeFile.path).where(CodeFile.snapshot_id == snapshot.id).order_by(CodeFile.path)).all())
    deps = list(db.scalars(select(Dependency).where(Dependency.snapshot_id == snapshot.id).order_by(Dependency.kind, Dependency.source_path, Dependency.target_path).limit(40)).all())
    commits = list(db.scalars(select(CommitRecord).where(CommitRecord.repository_id == repo.id).order_by(CommitRecord.committed_at.desc().nullslast()).limit(25)).all())
    findings = list(db.scalars(select(Finding).where(Finding.snapshot_id == snapshot.id).limit(30)).all())
    symbols = list(db.scalars(select(Symbol).where(Symbol.snapshot_id == snapshot.id).limit(30)).all())

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    display_name = summary_data.get("analysis_name") or repo.display_name or repo.name
    safe_repo = repo.name.replace(" ", "-")
    slug = tpl.get("slug") or "BaoCao"
    filename_base = f"{safe_repo}_BaoCao_{slug}_{today_str}"

    profile = summary_data.get("project_profile") or {
        "topic": summary_data.get("app_kind_label") or "Dự án phần mềm",
        "purpose": summary_data.get("what_it_does") or f"Kho mã {repo.owner}/{repo.name}.",
        "audience": "Kỹ sư phần mềm & nhóm phát triển",
        "problem_solved": "Chưa xác định chi tiết.",
    }

    langs = summary_data.get("languages") or []
    techs = summary_data.get("technologies") or []
    pillars = summary_data.get("four_pillars") or []
    arch_layers = summary_data.get("architecture_layers") or []
    feature_cards = summary_data.get("feature_cards") or []

    # Cây thư mục cấp 1-2 có chú thích
    dirs: dict[str, int] = {}
    for path in files:
        top = path.split("/")[0] if "/" in path else "(gốc)"
        dirs[top] = dirs.get(top, 0) + 1
    dir_lines = [f"{k}/ ({v} tệp)" for k, v in sorted(dirs.items(), key=lambda x: x[1], reverse=True)]

    # Danh sách bằng chứng
    evidence_list: list[str] = []
    for fc in feature_cards:
        evidence_list.append(f"{fc.get('title')}: {fc.get('path')}:{fc.get('line', 1)}")
    for fn in findings[:10]:
        if fn.evidence_path:
            evidence_list.append(f"{fn.title}: {fn.evidence_path}:{fn.line_start or 1}")
    symbol_paths = dict(db.execute(select(CodeFile.id,CodeFile.path).where(CodeFile.id.in_([x.file_id for x in symbols]))).all())
    for s in symbols[:10]:
        p = symbol_paths.get(s.file_id, "?")
        evidence_list.append(f"Symbol {s.name}: {p}:{s.line_start}")

    # Hạn chế & phần chưa xác định
    limitations = [
        "Hệ thống chỉ phân tích tĩnh mã nguồn, không thực thi trực tiếp ứng dụng.",
    ]
    if not summary_data.get("ai_generated"):
        limitations.append("Tổng quan được tính từ mã nguồn bằng phân tích tĩnh.")
    if not deps:
        limitations.append("Chưa xác định được liên kết phụ thuộc chi tiết giữa các tệp.")

    report_sections: list[dict[str, Any]] = []
    if "cover" in sections:
        report_sections.append({
            "key": "cover",
            "title": "1. Trang bìa",
            "paragraphs": [
                f"Tên dự án: {display_name}",
                f"Đường dẫn kho mã: {repo.canonical_url}",
                f"Commit SHA: {snapshot.commit_sha}",
                f"Ngày phân tích: {today_str}",
                f"Thời gian chạy phân tích: {elapsed_sec} giây",
                f"Mẫu báo cáo: {tpl['label']}",
            ],
        })
    if "overview" in sections:
        report_sections.append({
            "key": "overview",
            "title": "2. Tổng quan dự án",
            "paragraphs": [
                f"Đề tài / Loại hình: {profile.get('topic', 'chưa xác định')}",
                f"Mục đích: {profile.get('purpose', 'chưa xác định')}",
                f"Vai trò nhận diện: {profile.get('audience', 'chưa xác định')}",
                f"Phạm vi: {profile.get('problem_solved', 'chưa xác định')}",
            ],
        })
    if "features" in sections:
        feats: list[str] = []
        for idx, fc in enumerate(feature_cards, 1):
            title = str(fc.get("title") or "").strip()
            path_ref = f"{fc.get('path')}:{fc.get('line', 1)}"
            routes_f = fc.get("routes") or []
            calls_f = fc.get("calls") or []
            tables_f = fc.get("tables") or []
            if routes_f or calls_f or tables_f:
                feats.append(f"{idx}. {title} (Bằng chứng: {path_ref})")
                if routes_f:
                    feats.append(f"   • Đường dẫn / Route: {', '.join(routes_f[:6])}")
                if calls_f:
                    feats.append(f"   • Xử lý / Gọi hàm: {', '.join(calls_f[:4])}")
                if tables_f:
                    feats.append(f"   • Bảng dữ liệu: {', '.join(tables_f[:6])}")
            else:
                desc_clean = " ".join(str(fc.get("desc") or "").split())
                feats.append(f"{idx}. {title}: {desc_clean} (Bằng chứng: {path_ref})")
        report_sections.append({
            "key": "features",
            "title": "3. Chức năng chính",
            "paragraphs": feats or ["Chưa xác định được danh sách chức năng nổi bật."],
        })
    if "languages_tech" in sections:
        lang_lines = [f"- {lg['name']}: {lg['files']} tệp ({lg.get('percent', 0)}%)" for lg in langs]
        report_sections.append({
            "key": "languages_tech",
            "title": "4. Ngôn ngữ lập trình & Công nghệ",
            "paragraphs": (lang_lines or ["Chưa xác định ngôn ngữ."]) + [
                f"Công nghệ & Framework: {', '.join(techs) if techs else 'chưa xác định'}"
            ],
        })
    if "architecture" in sections:
        arch_lines = [
            f"- {ly['label']}: {ly['count']} thành phần ({', '.join(ly.get('samples', [])[:3])})"
            for ly in arch_layers
        ]
        report_sections.append({
            "key": "architecture",
            "title": "5. Kiến trúc hệ thống (Hình 1: Sơ đồ phân tầng)",
            "paragraphs": arch_lines or ["Chưa có bằng chứng phân tầng."],
        })
    if "four_pillars" in sections:
        p_lines = [
            f"- {p['title']}: Đã đọc {p['files_read']}/{p['files_total']} tệp · trích xuất {p['extracted_count']} chi tiết · độ phủ {p['coverage_pct']}%"
            for p in pillars
        ]
        issues_list = summary_data.get("analysis_issues", [])[:12]
        if issues_list:
            p_lines.append("Cảnh báo chất lượng mã cần lưu ý:")
            for issue in issues_list:
                at = issue["where"]
                p_lines.append(
                    f"   • {issue['kind']} ({issue['value']} > {issue['limit']}) — "
                    f"{at['path']}:{at['line_start']}: {issue['fix']}"
                )
        report_sections.append({
            "key": "four_pillars",
            "title": "6. Phạm vi và chất lượng mã",
            "paragraphs": p_lines or [
                f"Tổng số tệp: {snapshot.file_count}, Ký hiệu mã: {snapshot.symbol_count}, Phụ thuộc: {snapshot.dependency_count}."
            ],
        })
    if "directory_tree" in sections:
        report_sections.append({
            "key": "directory_tree",
            "title": "7. Cây thư mục chú thích",
            "paragraphs": [f"- {d}" for d in dir_lines] or ["Chưa có dữ liệu thư mục."],
        })
    if "dependencies" in sections:
        dep_lines = [f"- {d.source_path} -> {d.target_path} ({d.kind})" for d in deps[:20]]
        report_sections.append({
            "key": "dependencies",
            "title": "8. Danh sách phụ thuộc (Dependencies)",
            "paragraphs": dep_lines or ["Chưa phát hiện liên kết phụ thuộc."],
        })
    if "git_history" in sections:
        c_lines = [
            f"- [{c.sha[:7]}] {c.author_name}: {(c.message or '-').splitlines()[0][:80]}"
            for c in commits[:15]
        ]
        report_sections.append({
            "key": "git_history",
            "title": "9. Lịch sử Git & Người đóng góp",
            "paragraphs": c_lines or ["Không có lịch sử commit (kho tải lên từ .zip)."],
        })
    if "evidence" in sections:
        report_sections.append({
            "key": "evidence",
            "title": "10. Danh sách bằng chứng (Evidence)",
            "paragraphs": [f"- {e}" for e in evidence_list[:25]] or ["Chưa có bằng chứng chi tiết."],
        })
    if "limitations" in sections:
        report_sections.append({
            "key": "limitations",
            "title": "11. Hạn chế & Phần chưa xác định",
            "paragraphs": [f"- {lm}" for lm in limitations],
        })

    compact = template == "summary1p"
    if compact:
        display_name = display_name[:55]
        short = {
            "cover": f"{display_name} · Phiên bản {snapshot.commit_sha[:12]} · {today_str}",
            "overview": profile.get("purpose") or profile.get("topic"),
            "features": " · ".join(str(c.get("title")) for c in feature_cards[:10]),
            "languages_tech": " · ".join(s.lstrip("- ").strip() for s in (lang_lines or []) + [f"Công nghệ: {', '.join(techs) if techs else 'chưa xác định'}"]),
            "four_pillars": summary_data.get("analysis_metrics"),
        }
        for position, item in enumerate(report_sections, 1):
            item["title"] = str(position) + ". " + item["title"].split(". ",1)[-1]
            text = short.get(item["key"]) or " · ".join(s.lstrip("- ").strip() for s in item["paragraphs"])
            text = " ".join(text.split())
            size = 230 if len(report_sections)<=5 else 85
            item["paragraphs"] = [text[:size].rsplit(" ", 1)[0]+"…" if len(text)>size else text]
    elif "architecture" in sections:
        from .erd_extractor import extract_erd_from_files
        source = db.execute(select(CodeFile.path,CodeFile.content).where(
            CodeFile.snapshot_id == snapshot.id, CodeFile.path.in_(
                [p for p in files if p.lower().endswith((".py",".sql",".cs",".prisma",".java",".php"))]
            )).order_by(CodeFile.path)).all()
        schema = extract_erd_from_files(source)
        architecture = next(x for x in report_sections if x["key"]=="architecture")
        architecture["edges"] = [(d.source_path, d.kind, d.target_path) for d in deps[:8]]
        architecture["paragraphs"].append(f"Trích {len(architecture['edges'])}/{snapshot.dependency_count} liên kết tệp.")
        rows = schema["relations"]
        diagram = {"title":"Lược đồ dữ liệu", "key":"erd",
                   "paragraphs":[f"{len(schema['tables'])} bảng · {len(rows)} quan hệ. Hiển thị {min(8,len(rows))} liên kết.",
                                 *[f"{t['name']} · {t['path']}:{t['line_start']}" for t in schema["tables"]]],
                   "edges":[(f"{r['from_table']}.{r['from_column']}", "FK", f"{r['to_table']}.{r['to_column']}") for r in rows[:8]]}
        report_sections.insert(report_sections.index(architecture)+1, diagram)
    return {
        "compact": compact,
        "filename_base": filename_base,
        "repo_name": display_name,
        "template_label": tpl["label"],
        "generated_at": today_str,
        "sections": report_sections,
    }


def render_markdown(data: dict[str, Any]) -> bytes:
    lines = [
        f"# Báo cáo Phân tích Dự án: {data['repo_name']}",
        f"> *Mẫu: {data['template_label']} · Ngày xuất: {data['generated_at']}*",
        "",
    ]
    for sec in data["sections"]:
        lines.append(f"## {sec['title']}")
        lines.append("")
        for p in sec["paragraphs"]:
            s = str(p).rstrip()
            if s.startswith("   • "):
                lines.append("  - " + s[5:])
            elif ":" in s and not s.startswith(("-", "•")) and not re_match_num(s):
                k, v = s.split(":", 1)
                lines.append(f"- **{k.strip()}:** {v.strip()}")
            else:
                lines.append(s)
        if sec.get("edges"):
            import html
            lines.extend(["", "```mermaid", "flowchart LR"])
            for i, (left, kind, right) in enumerate(sec["edges"]):
                lines.append(f'A{i}["{html.escape(left)}"] -->|{kind}| B{i}["{html.escape(right)}"]')
            lines.append("```")
        lines.append("")
    return "\n".join(lines).encode("utf-8")


def re_match_num(text: str) -> bool:
    return bool(text) and text[0].isdigit() and ". " in text[:6]


def render_docx(data: dict[str, Any]) -> bytes:
    from docx import Document
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    compact = bool(data.get("compact"))
    # Khổ A4: 21cm x 29.7cm; lề trái 3cm, các lề còn lại 2cm
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.left_margin = Cm(2.8)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.header.paragraphs[0].text = f"AI Codebase Archaeologist · {data['repo_name']}"
        section.footer.paragraphs[0].text = f"Ngày xuất: {data['generated_at']} · {data['template_label']}"

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(10 if compact else 12)
    normal_style.paragraph_format.line_spacing = 1.15 if compact else 1.3

    emerald = RGBColor(0x04, 0x66, 0x48)
    title_p = doc.add_paragraph()
    title_p.paragraph_format.space_after = Pt(4)
    r = title_p.add_run(f"BÁO CÁO PHÂN TÍCH MÃ NGUỒN\n{data['repo_name']}")
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(15 if compact else 17)
    r.font.color.rgb = emerald

    meta_p = doc.add_paragraph(f"Mẫu: {data['template_label']} · Ngày xuất: {data['generated_at']}")
    meta_p.paragraph_format.space_after = Pt(8 if compact else 12)

    # Mục lục tóm tắt
    if not compact:
        toc_h = doc.add_paragraph()
        tr = toc_h.add_run("MỤC LỤC")
        tr.bold = True
        tr.font.size = Pt(13)
        tr.font.color.rgb = emerald
        for sec in data["sections"]:
            tp = doc.add_paragraph(sec["title"])
            tp.paragraph_format.space_after = Pt(2)
        doc.add_page_break()

    for sec in data["sections"]:
        hp = doc.add_paragraph()
        hp.paragraph_format.space_before = Pt(4 if compact else 10)
        hp.paragraph_format.space_after = Pt(2 if compact else 5)
        hr = hp.add_run(sec["title"])
        hr.bold = True
        hr.font.name = "Times New Roman"
        hr.font.size = Pt(11 if compact else 13.5)
        hr.font.color.rgb = emerald
        if sec.get("edges"):
            doc.add_picture(_diagram(sec["edges"]), width=Cm(15.8))
        for p in sec["paragraphs"]:
            txt = str(p).rstrip()
            para = doc.add_paragraph()
            para.paragraph_format.line_spacing = 1.05 if compact else 1.28
            para.paragraph_format.space_after = Pt(1 if compact else 3)
            if txt.startswith("   • "):
                para.paragraph_format.left_indent = Cm(0.6)
                txt = "• " + txt[5:]
            elif re_match_num(txt):
                para.paragraph_format.space_before = Pt(0 if compact else 3)
            if not compact and ":" in txt and not txt.startswith("- "):
                head, tail = txt.split(":", 1)
                if len(head) <= 55:
                    hr_k = para.add_run(head + ":")
                    hr_k.bold = True
                    para.add_run(tail)
                    continue
            para.add_run(txt)

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()


def _render_pdf_line(
    pdf: Any,
    text: str,
    *,
    compact: bool,
    indent: float,
    line_h: float,
    font_size: float,
    bold_all: bool,
    label_color: tuple[int, int, int],
    body_color: tuple[int, int, int],
) -> None:
    """Render one wrapped PDF line with safe bold key-value splitting and restored margins."""
    base_l = pdf.l_margin
    if not compact and not bold_all and ":" in text:
        prefix, tail = text.split(":", 1)
        if len(prefix.strip()) <= 44 and not prefix.strip().startswith(("http", "/")):
            pdf.set_left_margin(base_l + indent)
            pdf.set_x(base_l + indent)
            pdf.set_text_color(*label_color)
            pdf.set_font("Report", "B", font_size)
            pdf.write(line_h, prefix + ":")
            pdf.set_text_color(*body_color)
            pdf.set_font("Report", "", font_size)
            pdf.write(line_h, tail)
            pdf.ln(line_h + (0.4 if indent else 0.7))
            pdf.set_left_margin(base_l)
            return

    pdf.set_x(base_l + indent)
    pdf.set_text_color(*(label_color if bold_all else body_color))
    pdf.set_font("Report", "B" if bold_all else "", font_size)
    pdf.multi_cell(pdf.epw - indent, line_h, text, align="L")
    if not compact and indent == 0:
        pdf.ln(0.5)


def _pdf_safe_text(text: str) -> str:
    """Replace glyphs absent from bundled Arial/DejaVu fonts so PDF never renders □."""
    return (
        (text or "")
        .replace("✓", "[v]")
        .replace("✔", "[v]")
        .replace("✗", "[x]")
        .replace("✘", "[x]")
        .replace("⚠", "(!)")
        .replace("✦", "*")
        .replace("↗", "->")
        .replace("↙", "<-")
    )


def render_pdf(data: dict[str, Any]) -> bytes:
    from fpdf import FPDF

    import os
    from pathlib import Path

    compact = bool(data.get("compact"))
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts" if os.name == "nt" else Path("/usr/share/fonts/truetype/dejavu")
    regular, bold = ("arial.ttf", "arialbd.ttf") if os.name == "nt" else ("DejaVuSans.ttf", "DejaVuSans-Bold.ttf")

    class _ReportPDF(FPDF):
        def header(self) -> None:
            if compact or self.page_no() == 1:
                return
            self.set_y(9)
            self.set_font("Report", "", 8.5)
            self.set_text_color(76, 108, 95)
            self.cell(0, 5, f"AI Codebase Archaeologist  ·  {data['repo_name']}  ·  {data['template_label']}", align="L")
            self.set_draw_color(210, 231, 221)
            self.line(self.l_margin, 14.5, self.w - self.r_margin, 14.5)
            self.set_y(18)

        def footer(self) -> None:
            if compact:
                return
            self.set_y(-13)
            self.set_draw_color(210, 231, 221)
            self.line(self.l_margin, self.get_y() - 1.5, self.w - self.r_margin, self.get_y() - 1.5)
            self.set_font("Report", "", 8.5)
            self.set_text_color(76, 108, 95)
            self.cell(0, 5, f"Ngày xuất: {data['generated_at']}", align="L")
            self.set_x(self.l_margin)
            self.cell(0, 5, f"Trang {self.page_no()}/{{nb}}", align="R")

    pdf = _ReportPDF(format="A4")
    pdf.alias_nb_pages()
    pdf.add_font("Report", fname=str(fonts / regular))
    pdf.add_font("Report", style="B", fname=str(fonts / bold))
    pdf.set_margins(20, 14 if compact else 18, 18)
    pdf.set_auto_page_break(auto=True, margin=10 if compact else 18)
    pdf.add_page()

    if not compact:
        banner_y = pdf.get_y()
        pdf.set_fill_color(237, 246, 241)
        pdf.set_draw_color(4, 102, 72)
        pdf.rect(pdf.l_margin, banner_y, pdf.epw, 22, style="F")
        pdf.set_line_width(0.6)
        pdf.line(pdf.l_margin, banner_y, pdf.l_margin, banner_y + 22)
        pdf.set_line_width(0.2)
        pdf.set_xy(pdf.l_margin + 4, banner_y + 3.2)
        pdf.set_text_color(4, 102, 72)
        pdf.set_font("Report", "B", 15.5)
        pdf.multi_cell(pdf.epw - 8, 7.5, _pdf_safe_text(f"BÁO CÁO PHÂN TÍCH DỰ ÁN: {data['repo_name']}"), align="L")
        pdf.set_x(pdf.l_margin + 4)
        pdf.set_text_color(54, 88, 75)
        pdf.set_font("Report", "", 10)
        pdf.multi_cell(pdf.epw - 8, 5.5, _pdf_safe_text(f"Mẫu: {data['template_label']}  ·  Ngày xuất: {data['generated_at']}"), align="L")
        pdf.set_y(banner_y + 27)
    else:
        pdf.set_text_color(4, 102, 72)
        pdf.set_font("Report", "B", 14.5)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 6.8, _pdf_safe_text(f"BÁO CÁO PHÂN TÍCH DỰ ÁN: {data['repo_name']}"), align="L")
        pdf.set_text_color(70, 95, 86)
        pdf.set_font("Report", "", 9.2)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.0, _pdf_safe_text(f"Mẫu: {data['template_label']}  ·  Ngày xuất: {data['generated_at']}"), align="L")
        pdf.ln(2.5)

    for sec in data["sections"]:
        if not compact:
            edges = sec.get("edges") or []
            img_reserve = min(65.0, pdf.epw * (len(edges) * 80.0) / 1200.0) if edges else 0.0
            min_need = 22.0 + img_reserve
            if pdf.get_y() + min_need > (pdf.h - 20):
                pdf.add_page()

        pdf.set_text_color(4, 102, 72)
        pdf.set_font("Report", "B", 10.8 if compact else 12.8)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 5.2 if compact else 6.8, _pdf_safe_text(sec["title"]), align="L")
        if not compact:
            pdf.set_draw_color(195, 224, 211)
            pdf.line(pdf.l_margin, pdf.get_y() + 0.8, pdf.w - pdf.r_margin, pdf.get_y() + 0.8)
            pdf.ln(2.4)

        if sec.get("edges"):
            pdf.image(_diagram(sec["edges"]), x=pdf.l_margin, w=pdf.epw)
            pdf.ln(2.2)

        for p in sec["paragraphs"]:
            raw = str(p).rstrip()
            is_sub = raw.startswith("   • ")
            is_bullet = raw.startswith("- ")
            txt = raw
            if is_sub:
                txt = "• " + raw[5:].strip()
                indent = 5.0
            elif is_bullet:
                txt = "• " + " ".join(raw[2:].split())
                indent = 3.2
            else:
                indent = 0.0

            is_num = (not is_sub and not is_bullet) and re_match_num(txt)
            is_subhead = (not is_sub and not is_bullet and not is_num) and txt == "Cảnh báo chất lượng mã cần lưu ý:"

            if not compact and is_num and pdf.get_y() > (pdf.h - 44):
                pdf.add_page()
            elif not compact and is_subhead and pdf.get_y() > (pdf.h - 36):
                pdf.add_page()

            if is_num and not compact:
                pdf.ln(1.2)
            if is_subhead and not compact:
                pdf.ln(1.0)

            _render_pdf_line(
                pdf,
                _pdf_safe_text(txt),
                compact=compact,
                indent=indent,
                line_h=4.7 if compact else 5.5,
                font_size=9.2 if compact else (10.2 if is_sub else 10.6),
                bold_all=(is_num or is_subhead),
                label_color=(12, 68, 48) if (is_num or is_subhead) else (22, 68, 52),
                body_color=(42, 68, 58) if is_sub else (18, 40, 32),
            )
        pdf.ln(1.5 if compact else 3.5)

    return bytes(pdf.output())



def _diagram(edges):
    """Portable print diagram. One row per dependency, preserving its direction."""
    import os
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(os.path.join(os.environ.get("WINDIR","C:/Windows"), "Fonts", "arial.ttf")
                              if os.name=="nt" else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 21)
    image = Image.new("RGB",(1200, len(edges)*80), "white")
    draw = ImageDraw.Draw(image)
    for index,(source,kind,target) in enumerate(edges):
        y = index * 80 + 40
        for x,label in [(250,source),(950,target)]:
            draw.rounded_rectangle((x-246,y-30,x+246,y+30),radius=12,fill="#EDF3EF",outline="#046244")
            while font.getlength(label)>470:
                label="…"+label[2:]
            draw.text((x,y),label,anchor="mm",font=font,fill="#102E21")
        draw.line((496,y+9,700,y+9),fill="#006743",width=3)
        draw.polygon([(701,y+9),(685,y+1),(685,y+17)],fill="#006743")
        draw.text((600,y-10),kind,anchor="mm",font=font,fill="#046244")
    raw = io.BytesIO()
    image.save(raw,format="PNG")
    raw.seek(0)
    return raw
