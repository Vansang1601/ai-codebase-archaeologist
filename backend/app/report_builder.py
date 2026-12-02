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
        "sections": ALL_SECTION_KEYS,
    },
    "onboarding": {
        "label": "Tài liệu giới thiệu cho người mới (Onboarding)",
        "sections": ["cover", "overview", "features", "languages_tech", "architecture", "directory_tree", "dependencies", "git_history", "limitations"],
    },
    "summary1p": {
        "label": "Tóm tắt nhanh 1 trang",
        "sections": ["cover", "overview", "features", "languages_tech", "four_pillars"],
    },
}


def build_report_data(
    db: Session,
    repo: Repository,
    snapshot: Snapshot,
    template: str = "academic",
    selected_sections: list[str] | None = None,
) -> dict[str, Any]:
    """Tổng hợp dữ liệu báo cáo chuẩn 11 mục dùng chung cho cả Xem trước A4 và Xuất DOCX/PDF/MD."""
    tpl = TEMPLATE_DEFAULTS.get(template, TEMPLATE_DEFAULTS["academic"])
    sections = [s for s in (selected_sections or tpl["sections"]) if s in ALL_SECTION_KEYS]
    if not sections:
        sections = tpl["sections"]

    summary_data: dict[str, Any] = {}
    if snapshot.summary_json:
        try:
            summary_data = json.loads(snapshot.summary_json)
        except Exception:
            summary_data = {}

    latest_job = db.scalar(
        select(AnalysisJob).where(AnalysisJob.repository_id == repo.id).order_by(AnalysisJob.created_at.desc()).limit(1)
    )
    elapsed_sec = 0
    if latest_job and latest_job.created_at and latest_job.updated_at:
        elapsed_sec = max(0, int((latest_job.updated_at - latest_job.created_at).total_seconds()))

    files = list(db.scalars(select(CodeFile).where(CodeFile.snapshot_id == snapshot.id).order_by(CodeFile.path).limit(200)).all())
    deps = list(db.scalars(select(Dependency).where(Dependency.snapshot_id == snapshot.id).limit(40)).all())
    commits = list(db.scalars(select(CommitRecord).where(CommitRecord.repository_id == repo.id).order_by(CommitRecord.committed_at.desc().nullslast()).limit(25)).all())
    findings = list(db.scalars(select(Finding).where(Finding.snapshot_id == snapshot.id).limit(30)).all())
    symbols = list(db.scalars(select(Symbol).where(Symbol.snapshot_id == snapshot.id).limit(30)).all())

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    safe_repo = repo.name.replace(" ", "-")
    filename_base = f"{safe_repo}_BaoCao_{today_str}"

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
    for f in files:
        top = f.path.split("/")[0] if "/" in f.path else "(gốc)"
        dirs[top] = dirs.get(top, 0) + 1
    dir_lines = [f"{k}/ ({v} tệp)" for k, v in sorted(dirs.items(), key=lambda x: x[1], reverse=True)[:15]]

    # Danh sách bằng chứng
    evidence_list: list[str] = []
    for fc in feature_cards:
        evidence_list.append(f"{fc.get('title')}: {fc.get('path')}:{fc.get('line', 1)}")
    for fn in findings[:10]:
        if fn.evidence_path:
            evidence_list.append(f"{fn.title}: {fn.evidence_path}:{fn.line_start or 1}")
    for s in symbols[:10]:
        p = s.qualified_name.split(":")[0] if ":" in s.qualified_name else "chưa xác định"
        evidence_list.append(f"Symbol {s.name}: {p}:{s.line_start}")

    # Hạn chế & phần chưa xác định
    limitations = [
        "Hệ thống chỉ phân tích tĩnh mã nguồn, không thực thi trực tiếp ứng dụng.",
    ]
    if not summary_data.get("ai_generated"):
        limitations.append("Đang sử dụng chế độ tổng hợp cấu trúc (chưa gắn API LLM thật).")
    if not deps:
        limitations.append("Chưa xác định được liên kết phụ thuộc chi tiết giữa các tệp.")

    report_sections: list[dict[str, Any]] = []
    if "cover" in sections:
        report_sections.append({
            "key": "cover",
            "title": "1. Trang bìa",
            "paragraphs": [
                f"Tên dự án: {repo.owner}/{repo.name}",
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
                f"Đối tượng sử dụng: {profile.get('audience', 'chưa xác định')}",
                f"Vấn đề giải quyết: {profile.get('problem_solved', 'chưa xác định')}",
            ],
        })
    if "features" in sections:
        feats = [f"- {fc.get('title')}: {fc.get('desc')} (Bằng chứng: {fc.get('path')}:{fc.get('line', 1)})" for fc in feature_cards]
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
            "paragraphs": arch_lines or ["Frontend <-> Backend API <-> Database & Dịch vụ ngoài."],
        })
    if "four_pillars" in sections:
        p_lines = [
            f"- {p['title']}: Đã đọc {p['files_read']}/{p['files_total']} tệp · trích xuất {p['extracted_count']} chi tiết · độ phủ {p['coverage_pct']}%"
            for p in pillars
        ]
        report_sections.append({
            "key": "four_pillars",
            "title": "6. Bốn mục phân tích chính (Bảng 1: Độ phủ dữ liệu)",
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
            f"- [{c.sha[:7]}] {c.author_name}: {(c.message or '').splitlines()[0][:80]}"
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

    return {
        "filename_base": filename_base,
        "repo_name": f"{repo.owner}/{repo.name}",
        "template_label": tpl["label"],
        "generated_at": today_str,
        "sections": report_sections,
    }


def render_markdown(data: dict[str, Any]) -> bytes:
    lines = [f"# Báo cáo Phân tích Dự án: {data['repo_name']}", f"*Mẫu: {data['template_label']} · Ngày: {data['generated_at']}*", ""]
    for sec in data["sections"]:
        lines.append(f"## {sec['title']}")
        for p in sec["paragraphs"]:
            lines.append(p)
        lines.append("")
    return "\n".join(lines).encode("utf-8")


def render_docx(data: dict[str, Any]) -> bytes:
    from docx import Document
    from docx.shared import Cm, Pt

    doc = Document()
    # Khổ A4: 21cm x 29.7cm; lề trái 3cm, các lề còn lại 2cm
    for section in doc.sections:
        section.page_width = Cm(21.0)
        section.page_height = Cm(29.7)
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.header.paragraphs[0].text = f"AI Codebase Archaeologist · {data['repo_name']}"
        section.footer.paragraphs[0].text = f"Ngày xuất: {data['generated_at']} · {data['template_label']}"

    normal_style = doc.styles["Normal"]
    normal_style.font.name = "Times New Roman"
    normal_style.font.size = Pt(13)
    normal_style.paragraph_format.line_spacing = 1.35

    title_p = doc.add_paragraph()
    r = title_p.add_run(f"BÁO CÁO PHÂN TÍCH MÃ NGUỒN\n{data['repo_name']}")
    r.bold = True
    r.font.name = "Times New Roman"
    r.font.size = Pt(16)

    # Mục lục tóm tắt
    toc_h = doc.add_paragraph()
    tr = toc_h.add_run("MỤC LỤC")
    tr.bold = True
    tr.font.size = Pt(14)
    for sec in data["sections"]:
        doc.add_paragraph(sec["title"])
    doc.add_page_break()

    for sec in data["sections"]:
        hp = doc.add_paragraph()
        hr = hp.add_run(sec["title"])
        hr.bold = True
        hr.font.name = "Times New Roman"
        hr.font.size = Pt(14)
        for p in sec["paragraphs"]:
            para = doc.add_paragraph(p)
            para.paragraph_format.line_spacing = 1.35

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()


def render_pdf(data: dict[str, Any]) -> bytes:
    from fpdf import FPDF

    # Bảng chuyển đổi ký tự Unicode tiếng Việt sang ASCII an toàn nếu font hệ thống chưa có TTF
    def _safe_txt(s: str) -> str:
        return s.encode("latin-1", "replace").decode("latin-1")

    pdf = FPDF(format="A4")
    pdf.set_margins(30, 20, 20)
    pdf.set_auto_page_break(auto=True, margin=20)
    pdf.add_page()
    pdf.set_font("Times", "B", 16)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 8, _safe_txt(f"BAO CAO PHAN TICH DU AN: {data['repo_name']}"))
    pdf.set_font("Times", "", 11)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(pdf.epw, 7, _safe_txt(f"Mau: {data['template_label']} | Ngay: {data['generated_at']}"))
    pdf.ln(4)

    for sec in data["sections"]:
        pdf.set_font("Times", "B", 14)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(pdf.epw, 7, _safe_txt(sec["title"]))
        pdf.set_font("Times", "", 12)
        for p in sec["paragraphs"]:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(pdf.epw, 6, _safe_txt(p))
        pdf.ln(3)

    return bytes(pdf.output())
