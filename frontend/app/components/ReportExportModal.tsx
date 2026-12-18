"use client";

import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../../lib/api";

import { useI18n } from "../../lib/i18n";

const TEMPLATES: ReadonlyArray<{
  id: string;
  label: string;
  en: string;
  tag: string;
  enTag: string;
  sections: readonly string[];
}> = [
  {
    id: "academic",
    label: "Báo cáo học tập / đồ án", en: "Academic project report",
    tag: "11 mục · Đầy đủ", enTag: "11 sections · Full",
    sections: ["cover", "overview", "features", "languages_tech", "architecture", "four_pillars", "directory_tree", "dependencies", "git_history", "evidence", "limitations"],
  },
  {
    id: "onboarding",
    label: "Tài liệu giới thiệu cho người mới (Onboarding)", en: "Onboarding guide",
    tag: "9 mục · Nhập môn", enTag: "9 sections · Onboarding",
    sections: ["cover", "overview", "features", "languages_tech", "architecture", "directory_tree", "dependencies", "git_history", "limitations"],
  },
  {
    id: "summary1p",
    label: "Tóm tắt nhanh 1 trang", en: "One-page summary",
    tag: "5 mục · Gọn 1 trang", enTag: "5 sections · 1 page",
    sections: ["cover", "overview", "features", "languages_tech", "four_pillars"],
  },
];

const SECTION_LABELS: Array<{ key: string; label: string; en: string }> = [
  { key: "cover", label: "1. Trang bìa", en: "1. Cover page" },
  { key: "overview", label: "2. Tổng quan (đề tài, mục đích, đối tượng)", en: "2. Project overview" },
  { key: "features", label: "3. Chức năng chính", en: "3. Features" },
  { key: "languages_tech", label: "4. Ngôn ngữ & Công nghệ (%)", en: "4. Languages and technologies" },
  { key: "architecture", label: "5. Kiến trúc và ERD", en: "5. System architecture" },
  { key: "four_pillars", label: "6. Phạm vi và chất lượng mã", en: "6. Analysis areas" },
  { key: "directory_tree", label: "7. Cây thư mục chú thích", en: "7. Directory tree" },
  { key: "dependencies", label: "8. Phụ thuộc", en: "8. Dependencies" },
  { key: "git_history", label: "9. Lịch sử Git", en: "9. Git history" },
  { key: "evidence", label: "10. Danh sách bằng chứng", en: "10. Source evidence" },
  { key: "limitations", label: "11. Hạn chế & Phần chưa xác định", en: "11. Limitations and unknowns" },
];

export default function ReportExportModal({
  repoId,
  commitSha,
  open,
  onClose,
}: {
  repoId: string;
  commitSha: string;
  open: boolean;
  onClose: () => void;
}) {
  const vi = useI18n().locale === "vi";
  const [selectedTemplates, setSelectedTemplates] = useState<string[]>(["academic"]);
  const [activePreviewTpl, setActivePreviewTpl] = useState("academic");
  const [sections, setSections] = useState<string[]>([...TEMPLATES[0].sections]);
  const [formats, setFormats] = useState<Array<"pdf" | "docx" | "md">>(["pdf"]);
  const [downloadStatus, setDownloadStatus] = useState("");
  const [downloadedFiles, setDownloadedFiles] = useState<string[]>([]);
  const [step, setStep] = useState<"config" | "preview">("config");
  const [zoom, setZoom] = useState(100);
  const [pageIdx, setPageIdx] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const transfer = useRef<AbortController | null>(null);
  const [pdf,setPdf]=useState<Blob|null>(null);
  const [pdfUrl,setPdfUrl]=useState("");
  useEffect(()=>{
    if(!pdf){setPdfUrl("");return}
    const url=URL.createObjectURL(pdf);
    setPdfUrl(url);
    return ()=>URL.revokeObjectURL(url);
  },[pdf]);
  const [previewData, setPreviewData] = useState<{
    filename_base: string;
    repo_name: string;
    template_label: string;
    generated_at: string;
    sections: Array<{ key: string; title: string; paragraphs: string[] }>;
  } | null>(null);

  useEffect(() => {
    if (!open) {
      transfer.current?.abort();
      transfer.current = null;
      setLoading(false);
      setError("");
      setSelectedTemplates(["academic"]);
      setActivePreviewTpl("academic");
      setSections([...TEMPLATES[0].sections]);
      setFormats(["pdf"]);
      setDownloadStatus("");
      setDownloadedFiles([]);
      setZoom(100);
      setPreviewData(null);setPdf(null);
      setStep("config");
      setPageIdx(0);
    }
  }, [open]);

  if (!open) return null;

  function templateSectionsFor(id: string): string[] {
    if (selectedTemplates.length === 1 && selectedTemplates[0] === id) {
      return sections;
    }
    const tpl = TEMPLATES.find((t) => t.id === id);
    return tpl ? [...tpl.sections] : [...TEMPLATES[0].sections];
  }

  function toggleTemplate(id: string) {
    setSelectedTemplates((prev) => {
      let next: string[];
      if (prev.includes(id)) {
        if (prev.length <= 1) return prev;
        next = prev.filter((t) => t !== id);
      } else {
        next = TEMPLATES.map((t) => t.id).filter((t) => t === id || prev.includes(t));
      }
      if (next.length === 1) {
        const single = TEMPLATES.find((t) => t.id === next[0]);
        if (single) setSections([...single.sections]);
      }
      setActivePreviewTpl(next.includes(id) ? id : next[0]);
      return next;
    });
  }

  function selectAllTemplates() {
    setSelectedTemplates(TEMPLATES.map((t) => t.id));
    setActivePreviewTpl("academic");
  }

  function toggleSection(key: string) {
    setSections((prev) => (prev.includes(key) ? prev.filter((s) => s !== key) : [...prev, key]));
  }

  function toggleFormat(fmt: "pdf" | "docx" | "md") {
    setFormats((prev) => {
      if (prev.includes(fmt)) {
        return prev.length > 1 ? prev.filter((f) => f !== fmt) : prev;
      }
      return [...prev, fmt];
    });
  }

  function formatLabel(fmt: "pdf" | "docx" | "md") {
    return fmt === "md" ? "Markdown" : fmt.toUpperCase();
  }

  function startTransfer() {
    const controller = new AbortController();
    transfer.current = controller;
    setError("");
    setLoading(true);
    return controller;
  }

  function finishTransfer(controller: AbortController) {
    if (transfer.current !== controller) return;
    transfer.current = null;
    setLoading(false);
  }

  function showError(cause: unknown, controller: AbortController) {
    if (controller.signal.aborted) return;
    const message = vi ? "Không thể tạo báo cáo. Vui lòng thử lại." : "Could not prepare the report. Please try again.";
    setError(cause instanceof ApiError ? message + " (HTTP " + cause.status + ")" : message);
  }

  async function loadPreviewFor(tplId: string) {
    if (transfer.current || formats.length === 0) return;
    const controller = startTransfer();
    const tplSecs = templateSectionsFor(tplId);
    try {
      const data = await api.reportPreview(repoId, tplId, tplSecs, commitSha, controller.signal);
      if (controller.signal.aborted) return;
      const ready = formats.includes("pdf")
        ? await api.reportDownload(repoId, "pdf", tplId, tplSecs, commitSha, controller.signal)
        : null;
      if (controller.signal.aborted) return;
      setActivePreviewTpl(tplId);
      setPdf(ready);
      setPreviewData(data);
      setPageIdx(0);
      setStep("preview");
    } catch (cause) {
      showError(cause, controller);
    } finally {
      finishTransfer(controller);
    }
  }

  async function openPreview() {
    const firstTpl = selectedTemplates[0] || "academic";
    await loadPreviewFor(firstTpl);
  }

  async function downloadSelected(targetTemplates: string[], targetFormats: Array<"pdf" | "docx" | "md">) {
    if (transfer.current || targetTemplates.length === 0 || targetFormats.length === 0) return;
    const controller = startTransfer();
    setDownloadedFiles([]);
    try {
      const orderedTemplates = TEMPLATES.map((t) => t.id).filter((id) => targetTemplates.includes(id));
      const orderedFormats: Array<"pdf" | "docx" | "md"> = (["pdf", "docx", "md"] as const).filter((f) => targetFormats.includes(f));
      const total = orderedTemplates.length * orderedFormats.length;
      const blobs: Array<{ blob: Blob; filename: string }> = [];
      let index = 0;

      for (const tplId of orderedTemplates) {
        const tplSecs = targetTemplates.length === 1 && targetTemplates[0] === tplId
          ? sections
          : [...(TEMPLATES.find((t) => t.id === tplId)?.sections || TEMPLATES[0].sections)];
        const meta =
          previewData && activePreviewTpl === tplId
            ? previewData
            : await api.reportPreview(repoId, tplId, tplSecs, commitSha, controller.signal);
        if (controller.signal.aborted) return;

        for (const fmt of orderedFormats) {
          index += 1;
          setDownloadStatus(
            vi
              ? `Đang chuẩn bị ${meta.filename_base}.${fmt} (${index}/${total})…`
              : `Preparing ${meta.filename_base}.${fmt} (${index}/${total})…`
          );
          const blob =
            fmt === "pdf" && pdf && activePreviewTpl === tplId
              ? pdf
              : await api.reportDownload(repoId, fmt, tplId, tplSecs, commitSha, controller.signal);
          if (controller.signal.aborted) return;
          blobs.push({ blob, filename: `${meta.filename_base}.${fmt}` });
        }
      }

      const doneNames: string[] = [];
      for (let i = 0; i < blobs.length; i++) {
        const item = blobs[i];
        setDownloadStatus(
          vi
            ? `Đang tải xuống ${item.filename} (${i + 1}/${blobs.length})…`
            : `Downloading ${item.filename} (${i + 1}/${blobs.length})…`
        );
        const url = URL.createObjectURL(item.blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = item.filename;
        link.style.display = "none";
        document.body.append(link);
        link.click();
        link.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 45_000);
        doneNames.push(item.filename);
        setDownloadedFiles([...doneNames]);
        if (i < blobs.length - 1) {
          await new Promise((r) => setTimeout(r, 450));
        }
      }
      setDownloadStatus("");
    } catch (cause) {
      setDownloadStatus("");
      showError(cause, controller);
    } finally {
      finishTransfer(controller);
    }
  }

  async function downloadReport() {
    await downloadSelected(selectedTemplates, formats);
  }

  const activeFormatsLabel = (["pdf", "docx", "md"] as const).filter((f) => formats.includes(f)).map(formatLabel).join(" + ");

  // Chia các mục thành các trang A4 (mỗi trang tối đa 3 mục)
  const pages: Array<Array<{ key: string; title: string; paragraphs: string[] }>> = [];
  if (previewData) {
    for (let i = 0; i < previewData.sections.length; i += 3) {
      pages.push(previewData.sections.slice(i, i + 3));
    }
  }
  const currentSections = pages[pageIdx] ?? [];

  return (
    <div className="modal-backdrop" onKeyDown={(event) => { if (event.key === "Escape") onClose(); }} role="dialog" aria-modal="true" aria-label={vi ? "Xuất báo cáo và xem trước A4" : "Export report and Report preview"}>
      <div className="modal-card" style={{ width: step === "preview" ? "min(960px, 96vw)" : "min(560px, 96vw)", maxHeight: "90vh", overflowY: "auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
          <h3>{step === "config" ? (vi ? "Xuất báo cáo phân tích dự án" : "Export project analysis report") : (vi ? "Xem trước nội dung" : "A4 preview")}</h3>
          <button type="button" className="icon-button" onClick={onClose} aria-label={vi ? "Đóng" : "Close"}>✕</button>
        </div>

        {error && <p className="upgrade-error" role="alert">{error}</p>}
        {step === "config" ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 14, marginTop: 12 }}>
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 6, flexWrap: "wrap" }}>
                <label style={{ margin: 0 }}>{vi ? "1. Chọn mục đích / mẫu báo cáo (chọn 1 hoặc cả 3 mẫu)" : "1. Choose report templates (pick 1 to all 3)"}</label>
                <button
                  type="button"
                  className="quiet small"
                  disabled={loading}
                  onClick={() => {
                    if (selectedTemplates.length === 3) {
                      setSelectedTemplates(["academic"]);
                      setSections([...TEMPLATES[0].sections]);
                      setActivePreviewTpl("academic");
                    } else {
                      selectAllTemplates();
                    }
                  }}
                  style={{ fontSize: 12, padding: "4px 10px" }}
                >
                  {selectedTemplates.length === 3
                    ? (vi ? "Chỉ chọn mẫu đầu" : "Keep first only")
                    : (vi ? "Chọn cả 3 mẫu" : "Select all 3 templates")}
                </button>
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                {TEMPLATES.map((tpl) => {
                  const checked = selectedTemplates.includes(tpl.id);
                  return (
                    <label
                      key={tpl.id}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        gap: 8,
                        cursor: "pointer",
                        fontWeight: checked ? 600 : 450,
                        padding: "7px 10px",
                        borderRadius: 9,
                        border: `1px solid ${checked ? "var(--accent)" : "var(--line)"}`,
                        background: checked ? "var(--tint)" : "transparent",
                      }}
                    >
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <input
                          type="checkbox"
                          name="report-tpl"
                          checked={checked}
                          onChange={() => toggleTemplate(tpl.id)}
                          disabled={loading}
                          style={{ width: "auto" }}
                        />
                        <span>{vi ? tpl.label : tpl.en}</span>
                      </span>
                      <span style={{ fontSize: 11.5, color: "var(--muted)" }}>{vi ? tpl.tag : tpl.enTag}</span>
                    </label>
                  );
                })}
              </div>
              {selectedTemplates.length > 1 && (
                <p style={{ margin: "6px 0 0", fontSize: 12, color: "var(--accent)" }}>
                  {vi
                    ? `Đã chọn ${selectedTemplates.length}/3 mẫu — mỗi mẫu sẽ tự dùng đúng bộ mục chuẩn và tải thành tệp riêng biệt.`
                    : `${selectedTemplates.length}/3 templates selected — each template will export as its own file using its standard sections.`}
                </p>
              )}
            </div>

            <div>
              <label style={{ display: "block", marginBottom: 6 }}>
                {vi
                  ? (selectedTemplates.length > 1 ? "2. Phần nội dung chuẩn (tự khớp theo từng mẫu đã chọn)" : "2. Chọn phần nội dung (chuẩn 11 mục)")
                  : "2. Choose sections"}
              </label>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: 6, opacity: selectedTemplates.length > 1 ? 0.65 : 1 }}>
                {SECTION_LABELS.map((sec) => (
                  <label key={sec.key} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, fontWeight: 450, cursor: selectedTemplates.length > 1 ? "default" : "pointer" }}>
                    <input
                      type="checkbox"
                      checked={selectedTemplates.length > 1 ? TEMPLATES.find((t) => t.id === "academic")!.sections.includes(sec.key) : sections.includes(sec.key)}
                      disabled={selectedTemplates.length > 1}
                      onChange={() => toggleSection(sec.key)}
                      style={{ width: "auto" }}
                    />
                    <span>{vi ? sec.label : sec.en}</span>
                  </label>
                ))}
              </div>
            </div>

            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 6, flexWrap: "wrap" }}>
                <label style={{ margin: 0 }}>{vi ? "3. Chọn định dạng tải xuống (có thể chọn nhiều định dạng cùng lúc)" : "3. Choose download formats (multi-select)"}</label>
                <button
                  type="button"
                  className="quiet small"
                  disabled={loading}
                  onClick={() => setFormats(formats.length === 3 ? ["pdf"] : ["pdf", "docx", "md"])}
                  style={{ fontSize: 12, padding: "4px 10px" }}
                >
                  {formats.length === 3
                    ? (vi ? "Chỉ chọn PDF" : "PDF only")
                    : (vi ? "Chọn cả 3 định dạng" : "Select all 3")}
                </button>
              </div>
              <div className="report-formats">
                {(["pdf", "docx", "md"] as const).map((fmt) => {
                  const checked = formats.includes(fmt);
                  return (
                    <label
                      key={fmt}
                      className="report-format"
                      style={{
                        borderColor: checked ? "var(--accent)" : undefined,
                        background: checked ? "var(--tint)" : undefined,
                      }}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleFormat(fmt)}
                        disabled={loading}
                      />
                      <span>{formatLabel(fmt)}</span>
                    </label>
                  );
                })}
              </div>
            </div>

            {downloadStatus && (
              <p className="notice" role="status" style={{ margin: 0, fontSize: 13 }}>
                {downloadStatus}
              </p>
            )}
            {downloadedFiles.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                {downloadedFiles.map((fname) => (
                  <span key={fname} className="jewel-tech-pill" style={{ fontSize: 12 }}>
                    ✓ {fname}
                  </span>
                ))}
              </div>
            )}

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginTop: 6, flexWrap: "wrap" }}>
              <button
                type="button"
                className="quiet"
                disabled={loading || sections.length === 0}
                onClick={() => {
                  const allIds = TEMPLATES.map((t) => t.id);
                  setSelectedTemplates(allIds);
                  void downloadSelected(allIds, formats);
                }}
                style={{ borderColor: "var(--accent)", color: "var(--accent)", fontWeight: 650 }}
              >
                {vi ? `Xuất cả 3 mẫu (${activeFormatsLabel}) ↓` : `Export all 3 templates (${activeFormatsLabel}) ↓`}
              </button>
              <div style={{ display: "flex", gap: 8, marginLeft: "auto" }}>
                <button type="button" className="quiet" onClick={onClose}>{vi ? "Hủy" : "Cancel"}</button>
                <button type="button" className="primary" disabled={loading || sections.length === 0 || formats.length === 0} onClick={openPreview}>
                  {loading
                    ? (downloadStatus || (vi ? "Đang tạo bản xem trước…" : "Preparing preview…"))
                    : (vi ? `Xem trước (${selectedTemplates.length} mẫu) →` : `Preview (${selectedTemplates.length}) →`)}
                </button>
              </div>
            </div>
          </div>
        ) : previewData ? (
          <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: 12 }}>
            {selectedTemplates.length > 1 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                <span style={{ fontSize: 12, color: "var(--muted)" }}>{vi ? "Xem mẫu:" : "Template:"}</span>
                {TEMPLATES.filter((t) => selectedTemplates.includes(t.id)).map((tpl) => {
                  const active = activePreviewTpl === tpl.id;
                  return (
                    <button
                      key={tpl.id}
                      type="button"
                      className="quiet small"
                      disabled={loading}
                      onClick={() => void loadPreviewFor(tpl.id)}
                      style={{
                        fontSize: 12,
                        padding: "4px 10px",
                        borderColor: active ? "var(--accent)" : "var(--line)",
                        background: active ? "var(--tint)" : "transparent",
                        color: active ? "var(--accent)" : undefined,
                        fontWeight: active ? 700 : 500,
                      }}
                    >
                      {vi ? tpl.label : tpl.en}
                    </button>
                  );
                })}
              </div>
            )}
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                <button type="button" className="quiet small" onClick={() => setStep("config")}>{vi ? "← Quay lại chỉnh" : "← Edit settings"}</button>
                {!pdf && <>
                <button type="button" className="quiet small" onClick={() => setZoom((z) => Math.max(75, z - 15))}>−</button>
                <span style={{ fontSize: 12.5 }}>{zoom}%</span>
                <button type="button" className="quiet small" onClick={() => setZoom((z) => Math.min(130, z + 15))}>+</button></>}
              </div>
              <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                {(["pdf", "docx", "md"] as const).map((fmt) => (
                  <label key={fmt} style={{ display: "inline-flex", alignItems: "center", gap: 4, fontSize: 12.5, cursor: "pointer", padding: "3px 8px", borderRadius: 7, border: "1px solid var(--line)", background: formats.includes(fmt) ? "var(--tint)" : "transparent" }}>
                    <input type="checkbox" checked={formats.includes(fmt)} onChange={() => toggleFormat(fmt)} disabled={loading} style={{ width: "auto" }} />
                    <span>{formatLabel(fmt)}</span>
                  </label>
                ))}
                {formats.length < 3 && (
                  <button type="button" className="quiet small" disabled={loading} onClick={() => setFormats(["pdf", "docx", "md"])} style={{ fontSize: 12, padding: "4px 8px" }}>
                    {vi ? "Cả 3" : "All 3"}
                  </button>
                )}
                {!pdf && <><button type="button" className="quiet small" disabled={pageIdx <= 0} onClick={() => setPageIdx((p) => p - 1)}>{vi ? "‹ Trước" : "‹ Previous"}</button>
                <span style={{ fontSize: 12.5 }}>{vi ? "Trang" : "Page"} {pageIdx + 1} / {Math.max(1, pages.length)}</span>
                <button type="button" className="quiet small" disabled={pageIdx >= pages.length - 1} onClick={() => setPageIdx((p) => p + 1)}>{vi ? "Sau ›" : "Next ›"}</button></>}
                <button type="button" className="primary" disabled={loading} onClick={downloadReport}>
                  {loading
                    ? (downloadStatus || (vi ? "Đang chuẩn bị tệp…" : "Preparing files…"))
                    : (vi ? `Tải ${selectedTemplates.length > 1 ? `${selectedTemplates.length} mẫu ` : ""}(${activeFormatsLabel})` : `Download (${selectedTemplates.length} × ${activeFormatsLabel})`)}
                </button>
              </div>
            </div>
            {downloadedFiles.length > 0 && (
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                {downloadedFiles.map((fname) => (
                  <span key={fname} className="jewel-tech-pill" style={{ fontSize: 12 }}>
                    ✓ {fname}
                  </span>
                ))}
              </div>
            )}

            {pdf ? <iframe src={pdfUrl+"#view=FitH"} title="PDF" style={{width:"100%",height:"66vh",border:0}}/> :
            <div
              style={{
                background: "#ffffff",
                color: "#09251b",
                border: "1px solid #9ecbb4",
                borderRadius: 6,
                padding: "28px 28px 28px 42px",
                fontFamily: '"Times New Roman", Times, serif',
                fontSize: `${(13 * zoom) / 100}pt`,
                lineHeight: 1.4,
                minHeight: 440,
                boxShadow: "0 8px 24px rgba(0,0,0,0.12)",
              }}
            >
              <div style={{ fontSize: "10pt", color: "#295c4a", borderBottom: "1px solid #9ecbb4", paddingBottom: 4, marginBottom: 14, display: "flex", justifyContent: "space-between" }}>
                <span>AI Codebase Archaeologist · {previewData.repo_name}</span>
                <span>{previewData.generated_at}</span>
              </div>
              {currentSections.map((sec) => (
                <div key={sec.key} style={{ marginBottom: 16 }}>
                  <h4 style={{ fontSize: "13.5pt", fontWeight: 700, color: "#046648", borderBottom: "1px solid #c3e0d3", paddingBottom: 3, margin: "0 0 8px" }}>{sec.title}</h4>
                  {sec.paragraphs.map((p, idx) => {
                    const isSub = p.startsWith("   • ");
                    const text = isSub ? `• ${p.slice(5)}` : p.startsWith("- ") ? `• ${p.slice(2)}` : p;
                    return (
                      <p key={idx} style={{ margin: "0 0 4px", paddingLeft: isSub ? 18 : p.startsWith("- ") ? 10 : 0 }}>
                        {text}
                      </p>
                    );
                  })}
                </div>
              ))}
              <div style={{ fontSize: "10pt", color: "#295c4a", borderTop: "1px solid #9ecbb4", paddingTop: 4, marginTop: 18, textAlign: "right" }}>
                {vi ? "Trang" : "Page"} {pageIdx + 1} / {Math.max(1, pages.length)}
              </div>
            </div>}
          </div>
        ) : null}
      </div>
    </div>
  );
}
