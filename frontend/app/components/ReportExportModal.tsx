"use client";

import { useEffect, useState } from "react";
import { api } from "../../lib/api";

import { useI18n } from "../../lib/i18n";

const TEMPLATES = [
  {
    id: "academic",
    label: "Báo cáo học tập / đồ án", en: "Academic project report",
    sections: ["cover", "overview", "features", "languages_tech", "architecture", "four_pillars", "directory_tree", "dependencies", "git_history", "evidence", "limitations"],
  },
  {
    id: "onboarding",
    label: "Tài liệu giới thiệu cho người mới (Onboarding)", en: "Onboarding guide",
    sections: ["cover", "overview", "features", "languages_tech", "architecture", "directory_tree", "dependencies", "git_history", "limitations"],
  },
  {
    id: "summary1p",
    label: "Tóm tắt nhanh 1 trang", en: "One-page summary",
    sections: ["cover", "overview", "features", "languages_tech", "four_pillars"],
  },
];

const SECTION_LABELS: Array<{ key: string; label: string; en: string }> = [
  { key: "cover", label: "1. Trang bìa", en: "1. Cover page" },
  { key: "overview", label: "2. Tổng quan (đề tài, mục đích, đối tượng)", en: "2. Project overview" },
  { key: "features", label: "3. Chức năng chính", en: "3. Features" },
  { key: "languages_tech", label: "4. Ngôn ngữ & Công nghệ (%)", en: "4. Languages and technologies" },
  { key: "architecture", label: "5. Kiến trúc hệ thống", en: "5. System architecture" },
  { key: "four_pillars", label: "6. Bốn mục phân tích chính", en: "6. Analysis areas" },
  { key: "directory_tree", label: "7. Cây thư mục chú thích", en: "7. Directory tree" },
  { key: "dependencies", label: "8. Phụ thuộc", en: "8. Dependencies" },
  { key: "git_history", label: "9. Lịch sử Git", en: "9. Git history" },
  { key: "evidence", label: "10. Danh sách bằng chứng", en: "10. Source evidence" },
  { key: "limitations", label: "11. Hạn chế & Phần chưa xác định", en: "11. Limitations and unknowns" },
];

export default function ReportExportModal({
  repoId,
  open,
  onClose,
}: {
  repoId: string;
  open: boolean;
  onClose: () => void;
}) {
  const vi = useI18n().locale === "vi";
  const [template, setTemplate] = useState("academic");
  const [sections, setSections] = useState<string[]>(TEMPLATES[0].sections);
  const [format, setFormat] = useState<"docx" | "pdf" | "md">("docx");
  const [step, setStep] = useState<"config" | "preview">("config");
  const [zoom, setZoom] = useState(100);
  const [pageIdx, setPageIdx] = useState(0);
  const [loading, setLoading] = useState(false);
  const [previewData, setPreviewData] = useState<{
    filename_base: string;
    repo_name: string;
    template_label: string;
    generated_at: string;
    sections: Array<{ key: string; title: string; paragraphs: string[] }>;
  } | null>(null);

  useEffect(() => {
    if (!open) {
      setStep("config");
      setPageIdx(0);
    }
  }, [open]);

  if (!open) return null;

  function chooseTemplate(id: string) {
    setTemplate(id);
    const tpl = TEMPLATES.find((t) => t.id === id);
    if (tpl) setSections(tpl.sections);
  }

  function toggleSection(key: string) {
    setSections((prev) => (prev.includes(key) ? prev.filter((s) => s !== key) : [...prev, key]));
  }

  async function openPreview() {
    setLoading(true);
    try {
      const data = await api.reportPreview(repoId, template, sections);
      setPreviewData(data);
      setPageIdx(0);
      setStep("preview");
    } finally {
      setLoading(false);
    }
  }

  // Chia các mục thành các trang A4 (mỗi trang tối đa 3 mục)
  const pages: Array<Array<{ key: string; title: string; paragraphs: string[] }>> = [];
  if (previewData) {
    for (let i = 0; i < previewData.sections.length; i += 3) {
      pages.push(previewData.sections.slice(i, i + 3));
    }
  }
  const currentSections = pages[pageIdx] ?? [];

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label={vi ? "Xuất báo cáo và xem trước A4" : "Export report and A4 preview"}>
      <div className="modal-card" style={{ width: step === "preview" ? "min(860px, 96vw)" : "min(560px, 96vw)", maxHeight: "90vh", overflowY: "auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
          <h3>{step === "config" ? (vi ? "Xuất báo cáo dự án" : "Export project report") : (vi ? "Xem trước trang A4" : "A4 preview")}</h3>
          <button type="button" className="icon-button" onClick={onClose} aria-label={vi ? "Đóng" : "Close"}>✕</button>
        </div>

        {step === "config" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 12 }}>
            <div>
              <label style={{ display: "block", marginBottom: 6 }}>{vi ? "1. Chọn mục đích / mẫu báo cáo" : "1. Choose a report template"}</label>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {TEMPLATES.map((tpl) => (
                  <label key={tpl.id} style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer", fontWeight: 450 }}>
                    <input
                      type="radio"
                      name="report-tpl"
                      checked={template === tpl.id}
                      onChange={() => chooseTemplate(tpl.id)}
                      style={{ width: "auto" }}
                    />
                    <span>{vi ? tpl.label : tpl.en}</span>
                  </label>
                ))}
              </div>
            </div>

            <div>
              <label style={{ display: "block", marginBottom: 6 }}>{vi ? "2. Chọn phần nội dung (chuẩn 11 mục)" : "2. Choose sections"}</label>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 6 }}>
                {SECTION_LABELS.map((sec) => (
                  <label key={sec.key} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 450, cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={sections.includes(sec.key)}
                      onChange={() => toggleSection(sec.key)}
                      style={{ width: "auto" }}
                    />
                    <span>{vi ? sec.label : sec.en}</span>
                  </label>
                ))}
              </div>
            </div>

            <div>
              <label style={{ display: "block", marginBottom: 6 }}>{vi ? "3. Chọn định dạng tải xuống" : "3. Choose a download format"}</label>
              <div style={{ display: "flex", gap: 8 }}>
                {(["docx", "pdf", "md"] as const).map((fmt) => (
                  <button
                    key={fmt}
                    type="button"
                    className={`quiet small${format === fmt ? " active-view" : ""}`}
                    onClick={() => setFormat(fmt)}
                  >
                    {fmt === "md" ? "Markdown (.md)" : fmt.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 6 }}>
              <button type="button" className="quiet" onClick={onClose}>{vi ? "Hủy" : "Cancel"}</button>
              <button type="button" className="primary" disabled={loading || sections.length === 0} onClick={openPreview}>
                {loading ? (vi ? "Đang tạo bản xem trước…" : "Preparing preview…") : (vi ? "Xem trước A4 →" : "Preview A4 →")}
              </button>
            </div>
          </div>
        ) : previewData ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <button type="button" className="quiet small" onClick={() => setStep("config")}>{vi ? "← Quay lại chỉnh" : "← Edit settings"}</button>
                <button type="button" className="quiet small" onClick={() => setZoom((z) => Math.max(75, z - 15))}>−</button>
                <span style={{ fontSize: 12.5 }}>{zoom}%</span>
                <button type="button" className="quiet small" onClick={() => setZoom((z) => Math.min(130, z + 15))}>+</button>
              </div>
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <button type="button" className="quiet small" disabled={pageIdx <= 0} onClick={() => setPageIdx((p) => p - 1)}>{vi ? "‹ Trước" : "‹ Previous"}</button>
                <span style={{ fontSize: 12.5 }}>{vi ? "Trang" : "Page"} {pageIdx + 1} / {Math.max(1, pages.length)}</span>
                <button type="button" className="quiet small" disabled={pageIdx >= pages.length - 1} onClick={() => setPageIdx((p) => p + 1)}>{vi ? "Sau ›" : "Next ›"}</button>
                <a
                  href={api.reportDownloadUrl(repoId, format, template, sections)}
                  download={`${previewData.filename_base}.${format}`}
                  className="primary"
                  style={{ textDecoration: "none", padding: "8px 14px", fontSize: 13 }}
                >
                  {vi ? "Tải xuống" : "Download"} ({format.toUpperCase()})
                </a>
              </div>
            </div>

            {/* Khung trang A4 (lề trái 3cm, các lề 2cm, Times New Roman) */}
            <div
              style={{
                background: "#ffffff",
                color: "#111827",
                border: "1px solid #cbd5e1",
                borderRadius: 6,
                padding: "28px 28px 28px 42px",
                fontFamily: '"Times New Roman", Times, serif',
                fontSize: `${(13 * zoom) / 100}pt`,
                lineHeight: 1.4,
                minHeight: 440,
                boxShadow: "0 8px 24px rgba(0,0,0,0.12)",
              }}
            >
              <div style={{ fontSize: "10pt", color: "#64748b", borderBottom: "1px solid #e2e8f0", paddingBottom: 4, marginBottom: 14, display: "flex", justifyContent: "space-between" }}>
                <span>AI Codebase Archaeologist · {previewData.repo_name}</span>
                <span>{previewData.generated_at}</span>
              </div>
              {currentSections.map((sec) => (
                <div key={sec.key} style={{ marginBottom: 16 }}>
                  <h4 style={{ fontSize: "14pt", fontWeight: 700, margin: "0 0 6px" }}>{sec.title}</h4>
                  {sec.paragraphs.map((p, idx) => (
                    <p key={idx} style={{ margin: "0 0 4px" }}>{p}</p>
                  ))}
                </div>
              ))}
              <div style={{ fontSize: "10pt", color: "#64748b", borderTop: "1px solid #e2e8f0", paddingTop: 4, marginTop: 18, textAlign: "right" }}>
                {vi ? "Trang" : "Page"} {pageIdx + 1} / {Math.max(1, pages.length)}
              </div>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
