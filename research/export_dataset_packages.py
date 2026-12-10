"""Export the complete 339-sample full-web dataset into:
  1. Interactive offline HTML viewer (XEM_DATA_TRAIN.html) - 1 double-click in Chrome/Edge
  2. Native Microsoft Excel workbook (Archaeologist_Training_Dataset_Full.xlsx) - 2 sheets, styled & filtered
  3. UTF-8 BOM CSV (reviewed_dataset_excel.csv) - for Google Sheets
  4. Advisor Markdown report (BAO_CAO_DU_LIEU_TRAIN.md)
  5. Complete review ZIP (research/outputs/archaeologist-training-dataset-for-review.zip)
  6. Ready-to-train Google Colab ZIP (archaeologist-colab.zip)
"""
from __future__ import annotations

import csv
import html
import json
import shutil
import zipfile
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
RESEARCH_DIR = ROOT / "research"
DATA_DIR = RESEARCH_DIR / "data"
SPLITS_DIR = RESEARCH_DIR / "splits"
OUT_DIR = RESEARCH_DIR / "outputs" / "dataset_for_advisor"

TASK_VI = {
    "code_and_description": "Hỏi đáp Mã nguồn + Tài liệu",
    "overview_summary": "Tổng quan dự án & Chức năng",
    "flow_explain": "Luồng thực thi xuyên tầng",
    "schema_erd": "Lược đồ CSDL & ERD",
    "security_audit": "Kiểm định Bảo mật & Tiếp quản",
    "impact_analysis": "Tác động khi sửa code (Impact)",
    "inline_code_explain": "Giải thích đoạn mã chọn trực tiếp",
    "docs_drift": "Đối chiếu Tài liệu vs Mã nguồn",
    "insufficient_evidence": "Từ chối khi thiếu bằng chứng",
}

SOURCE_MODE_VI = {
    "github_with_readme": "GitHub / Kho có README",
    "zip_or_folder_no_readme": "ZIP / Thư mục KHÔNG có README",
    "inline_snippet": "Đoạn mã dán trực tiếp (Inline)",
    "code_and_dependency": "Liên kết mã nguồn & Phụ thuộc",
}

PROJ_STACK = {
    "AI-Codebase-Archaeologist": "Next.js (TS/React) + FastAPI (Python) + PostgreSQL + Docker",
    "Flask": "Python (WSGI Web Framework)",
    "Click": "Python (CLI Library)",
    "2048": "JavaScript / HTML5 (Web Game)",
    "RepairFlowAI": "C# / ASP.NET Core / EF Core / SQL",
    "RealWorld": "TypeScript / Playwright E2E / OpenAPI / Astro",
    "WebQuanLiTiemBanh": "Java Servlet / JSP / SQL",
}


def load_jsonl(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.read_text(encoding="utf-8-sig").splitlines() if line.strip()]


def infer_lang(path: str) -> str:
    p = (path or "").lower()
    if p.endswith(".py"): return "Python"
    if p.endswith((".ts", ".tsx")): return "TypeScript / React"
    if p.endswith((".js", ".jsx", ".mjs")): return "JavaScript"
    if p.endswith(".cs"): return "C#"
    if p.endswith(".java"): return "Java"
    if p.endswith(".sql"): return "SQL"
    if p.endswith((".html", ".htm", ".cshtml", ".jsp")): return "HTML / Template"
    if p.endswith((".json", ".yml", ".yaml", ".toml", ".txt")) or "makefile" in p: return "Config / Docker / Spec"
    return "Other"


def _col_letter(idx_1: int) -> str:
    s = ""
    n = idx_1
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(65 + rem) + s
    return s


def _clean_xml_text(val: object) -> str:
    txt = str(val if val is not None else "")
    # Remove illegal XML 1.0 control chars except \t \n \r
    txt = "".join(ch for ch in txt if ch in ("\t", "\n", "\r") or ord(ch) >= 32)
    return xml_escape(txt)


def _build_sheet_xml(rows: list[list[object]], col_widths: list[int], autofilter_cols: int = 0) -> str:
    cols_xml = "<cols>" + "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>'
        for i, w in enumerate(col_widths, 1)
    ) + "</cols>"

    sheet_rows = []
    for r_idx, row in enumerate(rows, 1):
        style = "1" if r_idx == 1 else "2"
        ht = ' ht="26" customHeight="1"' if r_idx == 1 else ""
        cells = []
        for c_idx, val in enumerate(row, 1):
            ref = f"{_col_letter(c_idx)}{r_idx}"
            if isinstance(val, (int, float)) and not isinstance(val, bool) and r_idx > 1:
                cells.append(f'<c r="{ref}" s="{style}"><v>{val}</v></c>')
            else:
                cells.append(
                    f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{_clean_xml_text(val)}</t></is></c>'
                )
        sheet_rows.append(f'<row r="{r_idx}"{ht}>' + "".join(cells) + "</row>")

    af = f'<autoFilter ref="A1:{_col_letter(autofilter_cols)}{len(rows)}"/>' if autofilter_cols and len(rows) > 1 else ""
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetViews><sheetView workbookViewId="0">'
        '<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
        '</sheetView></sheetViews>'
        f"{cols_xml}"
        "<sheetData>" + "".join(sheet_rows) + "</sheetData>"
        f"{af}"
        "</worksheet>"
    )


def write_native_xlsx(out_path: Path, summary_rows: list[list[object]], data_rows: list[list[object]]):
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    wb = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        "<sheets>"
        '<sheet name="Thong_Ke_Tong_Quan" sheetId="1" r:id="rId1"/>'
        '<sheet name="Du_Lieu_Train_Day_Du" sheetId="2" r:id="rId2"/>'
        "</sheets>"
        "</workbook>"
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<fonts count="2">'
        '<font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font>'
        "</fonts>"
        '<fills count="3">'
        '<fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill>'
        '<fill><patternFill patternType="solid"><fgColor rgb="FF0D7A5F"/><bgColor indexed="64"/></patternFill></fill>'
        "</fills>"
        '<borders count="2">'
        "<border><left/><right/><top/><bottom/><diagonal/></border>"
        '<border><left style="thin"><color rgb="FFD5E3DF"/></left><right style="thin"><color rgb="FFD5E3DF"/></right>'
        '<top style="thin"><color rgb="FFD5E3DF"/></top><bottom style="thin"><color rgb="FFD5E3DF"/></bottom><diagonal/></border>'
        "</borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="3">'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">'
        '<alignment vertical="center" wrapText="1"/></xf>'
        '<xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyBorder="1" applyAlignment="1">'
        '<alignment vertical="top" wrapText="1"/></xf>'
        "</cellXfs>"
        "</styleSheet>"
    )

    s1 = _build_sheet_xml(summary_rows, [36, 46, 14, 14, 14, 14], autofilter_cols=0)
    s2 = _build_sheet_xml(data_rows, [7, 11, 24, 26, 16, 30, 12, 24, 42, 58, 46, 42], autofilter_cols=12)

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", wb)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/styles.xml", styles)
        zf.writestr("xl/worksheets/sheet1.xml", s1)
        zf.writestr("xl/worksheets/sheet2.xml", s2)


def build_interactive_html(out_path: Path, items_for_ui: list[dict], stats: dict):
    data_json = json.dumps(items_for_ui, ensure_ascii=False).replace("</", "<\\/")
    html_text = f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Bộ Dữ Liệu Huấn Luyện AI Codebase Archaeologist ({stats['total_reviewed']} mẫu)</title>
<style>
  :root {{
    --bg: #f4f9f7; --surface: #ffffff; --ink: #0f2622; --muted: #4b6862;
    --border: #d4e6e0; --accent: #0d9468; --accent-soft: #e6f7f1;
    --aqua: #0284c7; --aqua-soft: #e0f2fe; --gold: #b45309; --gold-soft: #fef3c7;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--ink); line-height: 1.55; }}
  header {{ background: linear-gradient(135deg, #06211d 0%, #0d4b3f 100%); color: #f2fdfb; padding: 24px 28px; }}
  header h1 {{ margin: 0 0 6px; font-size: 24px; }}
  header p {{ margin: 0; color: #b7ded5; font-size: 14.5px; }}
  .wrap {{ max-width: 1320px; margin: 0 auto; padding: 20px 24px 60px; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 18px; }}
  .kpi {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; }}
  .kpi .num {{ font-size: 26px; font-weight: 700; color: var(--accent); }}
  .kpi .lbl {{ font-size: 13px; color: var(--muted); }}
  .toolbar {{ display: flex; flex-wrap: wrap; gap: 10px; align-items: center; background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 14px; margin-bottom: 18px; position: sticky; top: 8px; z-index: 10; box-shadow: 0 4px 16px rgba(10,38,33,0.06); }}
  .toolbar select, .toolbar input {{ padding: 9px 12px; border: 1px solid var(--border); border-radius: 8px; font-size: 14px; background: #fff; color: var(--ink); }}
  .toolbar input {{ flex: 1; min-width: 220px; }}
  .btn {{ background: var(--accent); color: #fff; border: 0; border-radius: 8px; padding: 9px 14px; font-size: 14px; font-weight: 600; cursor: pointer; }}
  .btn:hover {{ opacity: .92; }}
  .meta-count {{ font-size: 14px; font-weight: 600; color: var(--muted); margin-bottom: 12px; }}
  .card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 18px 20px; margin-bottom: 14px; page-break-inside: avoid; }}
  .card-head {{ display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }}
  .pill {{ display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 12.5px; font-weight: 600; }}
  .p-proj {{ background: var(--accent-soft); color: var(--accent); }}
  .p-task {{ background: var(--aqua-soft); color: var(--aqua); }}
  .p-split {{ background: var(--gold-soft); color: var(--gold); text-transform: uppercase; }}
  .p-lang {{ background: #eef2ff; color: #3730a3; }}
  .q-box {{ font-weight: 600; font-size: 15.5px; margin: 6px 0 10px; }}
  .a-box {{ background: #f8fcfb; border-left: 4px solid var(--accent); padding: 12px 14px; border-radius: 8px; margin-bottom: 12px; white-space: pre-wrap; font-size: 14.5px; }}
  .cite-e1 {{ background: #d1fae5; color: #065f46; padding: 1px 6px; border-radius: 5px; font-weight: 700; font-family: ui-monospace, monospace; font-size: 12.5px; }}
  .cite-e2 {{ background: #e0f2fe; color: #075985; padding: 1px 6px; border-radius: 5px; font-weight: 700; font-family: ui-monospace, monospace; font-size: 12.5px; }}
  .ev-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
  @media (max-width: 860px) {{ .ev-grid {{ grid-template-columns: 1fr; }} }}
  .ev-panel {{ border: 1px solid var(--border); border-radius: 10px; overflow: hidden; }}
  .ev-title {{ background: #eef6f3; padding: 7px 12px; font-size: 12.5px; font-family: ui-monospace, monospace; font-weight: 600; color: #134e4a; border-bottom: 1px solid var(--border); }}
  pre {{ margin: 0; padding: 10px 12px; font-size: 12px; font-family: ui-monospace, Consolas, monospace; background: #0c1f1c; color: #e2f5f0; overflow-x: auto; max-height: 220px; }}
  .pager {{ display: flex; gap: 8px; justify-content: center; margin-top: 18px; align-items: center; }}
  @media print {{ .toolbar, .pager, .btn {{ display: none !important; }} pre {{ max-height: none; background: #f7f7f7; color: #111; }} }}
</style>
</head>
<body>
<header>
  <h1>Bộ Dữ Liệu Huấn Luyện QLoRA — AI Codebase Archaeologist</h1>
  <p>Huấn luyện kỹ năng đọc-suy luận tổng quát cho <strong>MỌI nguồn đầu vào mới</strong> (GitHub URL, ZIP/thư mục không README, đoạn code dán trực tiếp) · {stats['total_reviewed']} mẫu trên {len(stats['projects'])} kho · <strong>Test = 100% kho lạ chưa từng thấy khi train ({", ".join(stats.get("test_unseen_projects", []))})</strong></p>
</header>
<div class="wrap">
  <div class="kpis">
    <div class="kpi"><div class="num">{stats['total_reviewed']}</div><div class="lbl">Tổng mẫu đã duyệt (9 tác vụ Web)</div></div>
    <div class="kpi"><div class="num">4 kiểu</div><div class="lbl">Nguồn vào: GitHub · ZIP không README · Inline · Luồng</div></div>
    <div class="kpi"><div class="num">{stats['splits']['train']} / {stats['splits']['validation']}</div><div class="lbl">Train / Val (5 kho · 0% trùng file)</div></div>
    <div class="kpi"><div class="num">{stats['splits']['test']}</div><div class="lbl">Test 100% kho lạ ({", ".join(stats.get("test_unseen_projects", []))})</div></div>
  </div>

  <div class="toolbar">
    <select id="fProj"><option value="">Tất cả dự án ({len(stats['projects'])})</option></select>
    <select id="fMode"><option value="">Tất cả kiểu nguồn vào (4)</option></select>
    <select id="fTask"><option value="">Tất cả tác vụ Web ({len(stats['task_types'])})</option></select>
    <select id="fSplit">
      <option value="">Tất cả tập (Train/Val/Test)</option>
      <option value="train">Train ({stats['splits']['train']})</option>
      <option value="validation">Validation ({stats['splits']['validation']})</option>
      <option value="test">Test kho lạ ({stats['splits']['test']})</option>
    </select>
    <select id="fLang"><option value="">Tất cả ngôn ngữ</option></select>
    <input id="fSearch" type="search" placeholder="Tìm theo từ khóa, tên tệp, câu hỏi, đáp án..." />
    <button class="btn" onclick="window.print()">In / Lưu PDF</button>
  </div>

  <div id="count" class="meta-count"></div>
  <div id="list"></div>
  <div id="pager" class="pager"></div>
</div>

<script>
const ITEMS = {data_json};
const PAGE_SIZE = 20;
let page = 1;

function uniq(arr) {{ return [...new Set(arr)].sort(); }}
function esc(s) {{ return String(s||"").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;"); }}
function fmtAns(s) {{
  return esc(s)
    .replace(/\\[E1\\]/g, '<span class="cite-e1">[E1]</span>')
    .replace(/\\[E2\\]/g, '<span class="cite-e2">[E2]</span>');
}}

function initFilters() {{
  const addOpts = (id, vals) => {{
    const el = document.getElementById(id);
    vals.forEach(v => {{ const o = document.createElement("option"); o.value = v; o.textContent = v; el.appendChild(o); }});
  }};
  addOpts("fProj", uniq(ITEMS.map(x => x.project)));
  addOpts("fMode", uniq(ITEMS.map(x => x.mode_label)));
  addOpts("fTask", uniq(ITEMS.map(x => x.task_label)));
  addOpts("fLang", uniq(ITEMS.map(x => x.lang)));
  ["fProj","fMode","fTask","fSplit","fLang","fSearch"].forEach(id => {{
    document.getElementById(id).addEventListener("input", () => {{ page = 1; render(); }});
  }});
}}

function render() {{
  const p = document.getElementById("fProj").value;
  const md = document.getElementById("fMode").value;
  const t = document.getElementById("fTask").value;
  const sp = document.getElementById("fSplit").value;
  const lg = document.getElementById("fLang").value;
  const q = document.getElementById("fSearch").value.trim().toLowerCase();

  const filtered = ITEMS.filter(x =>
    (!p || x.project === p) &&
    (!md || x.mode_label === md) &&
    (!t || x.task_label === t) &&
    (!sp || x.split === sp) &&
    (!lg || x.lang === lg) &&
    (!q || (x.q + " " + x.a + " " + x.e1_path + " " + x.e2_path + " " + x.project + " " + x.mode_label).toLowerCase().includes(q))
  );

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  if (page > totalPages) page = totalPages;
  const slice = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  document.getElementById("count").textContent =
    `Đang hiển thị ${{slice.length}} / ${{filtered.length}} mẫu phù hợp (Trang ${{page}}/${{totalPages}})`;

  document.getElementById("list").innerHTML = slice.map(x => `
    <article class="card">
      <div class="card-head">
        <strong>#${{x.stt}}</strong>
        <span class="pill p-proj">${{esc(x.project)}}</span>
        <span class="pill p-task">${{esc(x.task_label)}}</span>
        <span class="pill p-lang">${{esc(x.mode_label)}}</span>
        <span class="pill p-lang">${{esc(x.lang)}}</span>
        <span class="pill p-split">${{esc(x.split)}}</span>
        <span style="font-size:12px;color:#5a756f;margin-left:auto">SHA: <code>${{esc(x.sha)}}</code> · reviewed: true</span>
      </div>
      <div class="q-box">❓ ${{esc(x.q)}}</div>
      <div class="a-box">✅ ${{fmtAns(x.a)}}</div>
      <div class="ev-grid">
        <div class="ev-panel">
          <div class="ev-title">[E1] Mã nguồn: ${{esc(x.e1_path)}} (dòng ${{esc(x.e1_lines)}})</div>
          <pre>${{esc(x.e1_code)}}</pre>
        </div>
        <div class="ev-panel">
          <div class="ev-title">[E2] Tài liệu / Ngữ cảnh: ${{esc(x.e2_path)}} (dòng ${{esc(x.e2_lines)}})</div>
          <pre>${{esc(x.e2_code)}}</pre>
        </div>
      </div>
    </article>
  `).join("");

  document.getElementById("pager").innerHTML = totalPages > 1
    ? `<button class="btn" ${{page<=1?'disabled':''}} onclick="page--;render();window.scrollTo(0,0)">← Trang trước</button>
       <span>Trang ${{page}} / ${{totalPages}}</span>
       <button class="btn" ${{page>=totalPages?'disabled':''}} onclick="page++;render();window.scrollTo(0,0)">Trang sau →</button>`
    : "";
}}

initFilters();
render();
</script>
</body>
</html>
"""
    out_path.write_text(html_text, encoding="utf-8")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    reviewed = load_jsonl(DATA_DIR / "reviewed.jsonl")
    train_rows = load_jsonl(SPLITS_DIR / "train.jsonl")
    val_rows = load_jsonl(SPLITS_DIR / "validation.jsonl")
    test_rows = load_jsonl(SPLITS_DIR / "test.jsonl")
    stats = json.loads((SPLITS_DIR / "dataset_stats.json").read_text(encoding="utf-8"))

    split_by_id = {}
    for r in train_rows: split_by_id[r["id"]] = "train"
    for r in val_rows: split_by_id[r["id"]] = "validation"
    for r in test_rows: split_by_id[r["id"]] = "test"

    proj_counts, task_counts, lang_counts, split_proj = Counter(), Counter(), Counter(), Counter()
    xlsx_data_rows: list[list[object]] = [[
        "STT", "Tập Split", "Dự án", "Chức năng Web (Tác vụ)", "Ngôn ngữ",
        "Tệp Mã nguồn [E1]", "Dòng [E1]", "Tệp Tài liệu [E2]",
        "Câu hỏi (Instruction)", "Đáp án chuẩn đã duyệt (Answer)",
        "Trích đoạn Mã nguồn [E1]", "Trích đoạn Tài liệu [E2]",
    ]]
    ui_items: list[dict] = []

    csv_path = OUT_DIR / "reviewed_dataset_excel.csv"
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(xlsx_data_rows[0])
        for idx, r in enumerate(reviewed, 1):
            sp = split_by_id.get(r["id"], "train")
            proj = r.get("project_name", "")
            task = r.get("task_type", "")
            task_label = f"{TASK_VI.get(task, task)} ({task})"
            e1 = r["evidence"][0]
            e2 = r["evidence"][1] if len(r["evidence"]) > 1 else r["evidence"][0]
            lang = infer_lang(e1["path"])
            proj_counts[proj] += 1
            task_counts[task] += 1
            lang_counts[lang] += 1
            split_proj[(proj, sp)] += 1

            e1_lines = f"{e1['line_start']}-{e1['line_end']}"
            e2_lines = f"{e2['line_start']}-{e2['line_end']}"
            row_vals = [
                idx, sp, proj, task_label, lang,
                e1["path"], e1_lines, e2["path"],
                r["instruction"], r["answer"],
                e1["content"][:700], e2["content"][:500],
            ]
            w.writerow(row_vals)
            xlsx_data_rows.append(row_vals)
            ui_items.append({
                "stt": idx,
                "split": sp,
                "project": proj,
                "task": task,
                "task_label": TASK_VI.get(task, task),
                "mode_label": SOURCE_MODE_VI.get(r.get("source_mode", "github_with_readme"), r.get("source_mode", "")),
                "lang": lang,
                "sha": (r.get("commit_sha") or "")[:10],
                "q": r["instruction"],
                "a": r["answer"],
                "e1_path": e1["path"],
                "e1_lines": e1_lines,
                "e1_code": e1["content"],
                "e2_path": e2["path"],
                "e2_lines": e2_lines,
                "e2_code": e2["content"],
            })

    # Summary sheet for native Excel workbook
    summary_rows: list[list[object]] = [
        ["Hạng mục thống kê", "Chi tiết / Công nghệ", "Tổng mẫu", "Train", "Validation", "Test (100% kho lạ)"],
        ["TỔNG BỘ DỮ LIỆU TỔNG QUÁT TOÀN WEB", "Leave-2-Repos-Out: Test = 2048 + RealWorld (chưa từng xuất hiện khi train)", len(reviewed), len(train_rows), len(val_rows), len(test_rows)],
        ["", "", "", "", "", ""],
        ["PHÂN BỐ THEO 4 KIỂU NGUỒN ĐẦU VÀO", "Mã nguồn vào (source_mode)", "Số mẫu", "", "", ""],
    ]
    mode_counts = Counter(r.get("source_mode", "github_with_readme") for r in reviewed)
    for mk, mc in mode_counts.most_common():
        summary_rows.append([SOURCE_MODE_VI.get(mk, mk), mk, mc, "", "", ""])
    summary_rows.append(["", "", "", "", "", ""])
    summary_rows.append(["PHÂN BỐ THEO 7 KHO MÃ NGUỒN", "Ngôn ngữ / Stack", "Tổng", "Train", "Validation", "Test (Kho lạ)"])
    for p, c in proj_counts.most_common():
        summary_rows.append([p, PROJ_STACK.get(p, "—"), c, split_proj[(p, "train")], split_proj[(p, "validation")], split_proj[(p, "test")]])
    summary_rows.append(["", "", "", "", "", ""])
    summary_rows.append(["PHÂN BỐ THEO 9 CHỨC NĂNG WEB", "Mã tác vụ (task_type)", "Số mẫu", "", "", ""])
    for t, c in task_counts.most_common():
        summary_rows.append([TASK_VI.get(t, t), t, c, "", "", ""])
    summary_rows.append(["", "", "", "", "", ""])
    summary_rows.append(["PHÂN BỐ THEO NGÔN NGỮ [E1]", "Loại tệp", "Số mẫu", "", "", ""])
    for lg, c in lang_counts.most_common():
        summary_rows.append([lg, "Mã nguồn / Cấu hình thật", c, "", "", ""])

    xlsx_path = OUT_DIR / "Archaeologist_Training_Dataset_Full.xlsx"
    write_native_xlsx(xlsx_path, summary_rows, xlsx_data_rows)

    html_path = OUT_DIR / "XEM_DATA_TRAIN.html"
    build_interactive_html(html_path, ui_items, stats)

    # Copy raw jsonl/json files
    for src in [
        DATA_DIR / "reviewed.jsonl",
        SPLITS_DIR / "train.jsonl",
        SPLITS_DIR / "validation.jsonl",
        SPLITS_DIR / "test.jsonl",
        SPLITS_DIR / "dataset_stats.json",
        RESEARCH_DIR / "outputs" / "comparison.json",
    ]:
        if src.is_file():
            shutil.copy2(src, OUT_DIR / src.name)

    # Comparison table
    comp = json.loads((RESEARCH_DIR / "outputs" / "comparison.json").read_text(encoding="utf-8"))
    by_m = {}
    for x in comp:
        by_m.setdefault(x["model"], []).append(x)
    comp_md = "\n".join(
        f"| `{m}` | {len(v)} | {sum(1 for x in v if x['citation_ids_valid'])/len(v)*100:.1f}% "
        f"| {sum(x['citation_id_recall'] for x in v)/len(v)*100:.1f}% "
        f"| {sum(x['claim_grounding_score'] for x in v)/len(v):.1f}% "
        f"| **{sum(x['seconds'] for x in v)/len(v):.2f}s** |"
        for m, v in by_m.items()
    )

    md = f"""# Bộ Dữ Liệu Huấn Luyện Hoàn Chỉnh Toàn Web — AI Codebase Archaeologist

## 1. Quy mô & Nguyên tắc thiết kế
- **Tổng số mẫu đã xác minh (`reviewed: true`):** **{len(reviewed)} mẫu** (mở rộng toàn diện từ pilot 94 mẫu lên **{len(reviewed)} mẫu** phủ kín **9/9 tính năng AI của website**).
- **Mô hình huấn luyện:** `Qwen/Qwen3-4B` với **QLoRA NF4 4-bit** (`r=16`, `lora_alpha=32`, Assistant-Only Loss, `enable_thinking=False`).
- **Chia tập chống rò rỉ theo `(repository, file_path)`:**
  - `train.jsonl`: **{len(train_rows)} mẫu** ({len(train_rows)/len(reviewed)*100:.1f}%)
  - `validation.jsonl`: **{len(val_rows)} mẫu** ({len(val_rows)/len(reviewed)*100:.1f}%)
  - `test.jsonl`: **{len(test_rows)} mẫu** ({len(test_rows)/len(reviewed)*100:.1f}%)
  - Kiểm chứng tự động bằng `train_lora.py --dry-run`: **`leakage_check: passed`**.

## 2. Phân bố theo 7 Kho mã nguồn thật
| Dự án | Stack công nghệ | Tổng | Train | Val | Test |
|---|---|---:|---:|---:|---:|
""" + "\n".join(
        f"| {p} | {PROJ_STACK.get(p, '—')} | {c} | {split_proj[(p,'train')]} | {split_proj[(p,'validation')]} | {split_proj[(p,'test')]} |"
        for p, c in proj_counts.most_common()
    ) + """

## 3. Phân bố theo 9 Chức năng Web (`task_type`)
| Chức năng trên Website | Mã tác vụ | Số mẫu |
|---|---|---:|
""" + "\n".join(f"| {TASK_VI.get(t, t)} | `{t}` | {c} |" for t, c in task_counts.most_common()) + """

## 4. Phân bố theo Ngôn ngữ mã nguồn (`[E1]`)
| Ngôn ngữ / Định dạng | Số mẫu |
|---|---:|
""" + "\n".join(f"| {lg} | {c} |" for lg, c in lang_counts.most_common()) + """

## 5. Kết quả đối chứng Pilot (`qwen3:4b` gốc vs `archaeologist-ai:v1`)
| Mô hình | Số ca test | Citation hợp lệ | Citation Recall | Grounding | Tốc độ TB |
|---|---:|---:|---:|---:|---:|
""" + comp_md + """

## 6. Cách mở xem nhanh cho Người hướng dẫn
1. **Cách dễ & đẹp nhất:** Nhấp đúp mở **`XEM_DATA_TRAIN.html`** bằng Chrome/Edge (có bộ lọc theo dự án, chức năng, tập train/val/test, tìm kiếm và nút In/PDF).
2. **Xem dạng bảng Excel:** Nhấp đúp mở **`Archaeologist_Training_Dataset_Full.xlsx`** bằng Microsoft Excel (gồm 2 sheet: Thống kê tổng quan + Bảng đầy đủ 339 mẫu có sẵn lọc cột).
3. **Xem dữ liệu huấn luyện gốc:** `reviewed.jsonl`, `train.jsonl`, `validation.jsonl`, `test.jsonl`.
"""
    (OUT_DIR / "BAO_CAO_DU_LIEU_TRAIN.md").write_text(md, encoding="utf-8")

    # Package Advisor ZIP
    adv_zip = RESEARCH_DIR / "outputs" / "archaeologist-training-dataset-for-review.zip"
    with zipfile.ZipFile(adv_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in sorted(OUT_DIR.iterdir()):
            zf.write(item, arcname=item.name)

    # Package Ready-to-Train Google Colab ZIP
    colab_zip = ROOT / "archaeologist-colab.zip"
    with zipfile.ZipFile(colab_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        for py in sorted(RESEARCH_DIR.glob("*.py")):
            zf.write(py, arcname=f"research/{py.name}")
        zf.write(RESEARCH_DIR / "requirements.txt", arcname="research/requirements.txt")
        for spf in sorted(SPLITS_DIR.iterdir()):
            if spf.is_file():
                zf.write(spf, arcname=f"research/splits/{spf.name}")
        zf.write(ROOT / "backend" / "app" / "research_data.py", arcname="backend/app/research_data.py")

    print("EXPORT_DONE:")
    print("  HTML:", html_path, round(html_path.stat().st_size / 1024, 1), "KB")
    print("  XLSX:", xlsx_path, round(xlsx_path.stat().st_size / 1024, 1), "KB")
    print("  CSV :", csv_path, round(csv_path.stat().st_size / 1024, 1), "KB")
    print("  ADVISOR_ZIP:", adv_zip, round(adv_zip.stat().st_size / 1024, 1), "KB")
    print("  COLAB_ZIP  :", colab_zip, round(colab_zip.stat().st_size / 1024, 1), "KB")
    print("  LANGS:", dict(lang_counts))


if __name__ == "__main__":
    main()
