"use client";

import CardGrid from "./components/CardGrid";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";
import { api } from "../lib/api";
import { useI18n } from "../lib/i18n";
import Icon from "./components/Icon";
import dynamic from "next/dynamic";
import type { PyramidPhase } from "./components/PyramidArchitecture";

const PyramidArchitecture = dynamic(() => import("./components/PyramidArchitecture"), {
  ssr: false,
  loading: () => (
    <div className="arc-pyramid-stage" aria-hidden="true" />
  ),
});
import { messageOf } from "./components/WorkspaceUI";

export default function HomeHero() {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const zipInputRef = useRef<HTMLInputElement>(null);
  const [importMode, setImportMode] = useState<"url" | "zip">("url");
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [createdId, setCreatedId] = useState("");

  const trimmedUrl = url.trim();
  const urlValid =
    !trimmedUrl ||
    /^https?:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(\.git)?\/?$/.test(trimmedUrl) ||
    /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(trimmedUrl);

  const pyramidPhase: PyramidPhase = error
    ? "error"
    : busy
      ? "analyzing"
      : importMode === "url"
        ? (trimmedUrl && urlValid ? "ready" : "idle")
        : (zipFile ? "ready" : "idle");

  async function analyze(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (importMode === "zip") {
      if (!zipFile) {
        setError(vi ? "Vui lòng chọn tệp .zip trước khi phân tích." : "Please select a .zip archive first.");
        return;
      }
      setError("");
      setCreatedId("");
      setBusy(true);
      try {
        const res = await api.uploadZipRepo(zipFile);
        setCreatedId(res.repository_id);
        router.push("/repos/" + res.repository_id + "?job=" + encodeURIComponent(res.job_id));
      } catch (err) {
        setError(messageOf(err, locale));
        setBusy(false);
      }
      return;
    }
    if (!url.trim()) return;
    setError("");
    setCreatedId("");
    setBusy(true);
    try {
      const targetBranch = branch.trim() || undefined;
      const repo = await api.createRepo(url.trim(), targetBranch);
      setCreatedId(repo.id);
      const job = await api.sync(repo.id, targetBranch);
      router.push("/repos/" + repo.id + "?job=" + encodeURIComponent(job.id));
    } catch (err) {
      setError(messageOf(err, locale));
      setBusy(false);
    }
  }

  const steps = [
    {
      num: "01",
      icon: "repository" as const,
      title: vi ? "Tiếp nhận kho mã & chọn nhánh" : "Repository & Branch Ingestion",
      desc: vi
        ? "Nhập đường dẫn GitHub công khai (hoặc tệp .zip) và chỉ định nhánh cần phân tích."
        : "Provide a public GitHub URL (or .zip archive) and target branch to index.",
    },
    {
      num: "02",
      icon: "layers" as const,
      title: vi ? "Quét toàn bộ tệp & bóc tách AST" : "Full Scan & AST Indexing",
      desc: vi
        ? "Theo dõi tiến độ đọc từng tệp, trích xuất hàm/lớp và dựng đồ thị phụ thuộc."
        : "Track file-by-file scan progress, parse symbols, and build dependency graphs.",
    },
    {
      num: "03",
      icon: "sparkles" as const,
      title: vi ? "Tổng hợp AI & lịch sử tác giả" : "AI Synthesis & Contributor History",
      desc: vi
        ? "Tóm tắt mục tiêu dự án, công nghệ, lịch sử commit theo ngày và đóng góp từng thành viên."
        : "Summarize project purpose, tech stack, daily commit timeline, and per-author contributions.",
    },
    {
      num: "04",
      icon: "audit" as const,
      title: vi ? "Kiểm định, chỉnh sửa & xuất báo cáo" : "Inspect, Refactor & Export .docx",
      desc: vi
        ? "Đọc mã nguồn kèm trích dẫn dòng, xem trước bản sửa và tải báo cáo kỹ thuật .docx."
        : "Read source code with line citations, preview edits, and export a .docx report.",
    },
  ];

  return (
    <>
      <section id="analyze" className="hero-band">
        <div className="wrap hero-layout">
          <div className="hero-copy">
            <div className="hero-badge">
              <Icon name="sparkles" size={14} />
              <span>{vi ? "AI PHÂN TÍCH MÃ NGUỒN" : "AI CODEBASE ARCHAEOLOGIST"}</span>
            </div>
            <h1>
              {vi
                ? "Giải mã dự án cũ theo cách trực quan và dễ hiểu hơn."
                : "Decode legacy codebases visually and intuitively."}
            </h1>
            <p>
              {vi
                ? "Phân tích kho mã nguồn, bóc tách kiến trúc hệ thống và dẫn bạn đến đúng vị trí cần đọc, cần hiểu và cần chỉnh sửa."
                : "Analyze repositories, map system architecture layers, and jump straight to the files you need to read, understand, and refactor."}
            </p>

            <div className="import-tabs" role="tablist" aria-label={vi ? "Nguồn mã nguồn" : "Source input mode"}>
              <button
                type="button"
                role="tab"
                aria-selected={importMode === "url"}
                className={`import-tab${importMode === "url" ? " active" : ""}`}
                onClick={() => { setImportMode("url"); setError(""); }}
              >
                <Icon name="github" size={15} />
                {vi ? "URL GitHub" : "GitHub URL"}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={importMode === "zip"}
                className={`import-tab${importMode === "zip" ? " active" : ""}`}
                onClick={() => { setImportMode("zip"); setError(""); }}
              >
                <Icon name="folder" size={15} />
                {vi ? "Tải lên .zip" : "Upload .zip"}
              </button>
            </div>

            <form onSubmit={analyze} className="import-form">
              {importMode === "url" ? (
                <>
                  <label htmlFor="repo-url" className="sr-only">
                    {t.inputLabel}
                  </label>
                  <div className="url-field">
                    <Icon name="github" size={19} />
                    <input
                      ref={inputRef}
                      id="repo-url"
                      type="url"
                      autoCapitalize="none"
                      spellCheck={false}
                      required
                      maxLength={1000}
                      placeholder="https://github.com/owner/repo"
                      value={url}
                      readOnly={busy}
                      onChange={(e) => {
                        setUrl(e.target.value);
                        setError("");
                        setCreatedId("");
                      }}
                    />
                  </div>
                  <div className="branch-select-wrap" style={{ marginTop: 0 }}>
                    <Icon name="branch" size={15} />
                    <input
                      type="text"
                      aria-label={vi ? "Nhánh (tùy chọn)" : "Branch (optional)"}
                      placeholder={vi ? "Nhánh (mặc định: main)" : "Branch (default: main)"}
                      value={branch}
                      readOnly={busy}
                      maxLength={120}
                      onChange={(e) => setBranch(e.target.value)}
                      style={{
                        border: "none",
                        background: "transparent",
                        outline: "none",
                        fontSize: "14px",
                        width: "160px",
                        color: "inherit",
                      }}
                    />
                  </div>
                </>
              ) : (
                <>
                  <input
                    ref={zipInputRef}
                    type="file"
                    accept=".zip"
                    hidden
                    disabled={busy}
                    onChange={(e) => {
                      const file = e.target.files?.[0] || null;
                      setZipFile(file);
                      setError("");
                    }}
                  />
                  <button
                    type="button"
                    disabled={busy}
                    className="zip-upload-area"
                    onClick={() => zipInputRef.current?.click()}
                    onDragOver={(e) => e.preventDefault()}
                    onDrop={(e) => {
                      e.preventDefault();
                      if (busy) return;
                      const file = e.dataTransfer.files?.[0];
                      if (file && file.name.toLowerCase().endsWith(".zip")) {
                        setZipFile(file);
                        setError("");
                      } else if (file) {
                        setError(vi ? "Chỉ hỗ trợ tệp định dạng .zip" : "Only .zip files are supported.");
                      }
                    }}
                  >
                    <Icon name="folder" size={24} />
                    <span>
                      {zipFile
                        ? `${zipFile.name} (${(zipFile.size / 1024 / 1024).toFixed(2)} MB)`
                        : (vi ? "Kéo thả tệp .zip vào đây hoặc nhấn để chọn tệp" : "Drop a .zip archive here or click to browse")}
                    </span>
                  </button>
                </>
              )}
              <button className="primary" type="submit" disabled={busy || (importMode === "url" && !!trimmedUrl && !urlValid)}>
                {busy ? (vi ? "Đang khởi tạo phân tích..." : t.btnAnalyzing) : (vi ? "Bắt đầu phân tích" : "Start Analysis")}
                {busy ? <span className="spinner" /> : <Icon name="arrow" size={16} />}
              </button>
            </form>

            {importMode === "url" && trimmedUrl && (
              <div className={`url-validation-hint ${urlValid ? "ok" : "bad"}`} aria-live="polite">
                {urlValid
                  ? (vi ? "✓ Đường dẫn GitHub hợp lệ, sẵn sàng phân tích." : "✓ Valid GitHub repository URL.")
                  : (vi ? "Định dạng hợp lệ: https://github.com/owner/repo" : "Expected format: https://github.com/owner/repo")}
              </div>
            )}

            <div style={{ marginTop: "14px", fontSize: "14px", color: "var(--muted)" }}>
              {vi ? "Chưa có kho mã? " : "No repository handy? "}
              <Link
                href="/library"
                style={{
                  color: "var(--brand)",
                  fontWeight: 600,
                  textDecoration: "underline",
                  textUnderlineOffset: "3px",
                }}
              >
                {vi ? "Xem dự án mẫu →" : "View sample project →"}
              </Link>
            </div>

            {error && (
              <div className="notice error" role="alert">
                {error} {createdId && <Link href={"/repos/" + createdId}>{t.openToRetry}</Link>}
              </div>
            )}
          </div>
          <PyramidArchitecture phase={pyramidPhase} locale={locale} />
        </div>
      </section>

      {/* 4-Step Visual Inspection Process Banner */}
      <section className="workflow-band">
        <div className="wrap">
          <div className="workflow-header">
            <span className="workflow-sub">
              <Icon name="compass" size={14} />
              {vi ? "QUY TRÌNH PHÂN TÍCH 4 GIAI ĐOẠN" : "4-STAGE ANALYSIS WORKFLOW"}
            </span>
            <h2>{vi ? "Chức năng & Quy trình hoạt động của hệ thống" : "Platform Capabilities & Workflow"}</h2>
            <p className="muted">
              {vi
                ? "Từ tiếp nhận kho mã đến tổng quan kiến trúc, kiểm định kỹ thuật và xuất báo cáo chuyên sâu."
                : "From repository ingestion to architecture synthesis, static auditing, and .docx reporting."}
            </p>
          </div>

          <CardGrid className="workflow-grid">
            {steps.map((s) => (
              <div key={s.num} className="workflow-card">
                <div className="workflow-card-top">
                  <span className="workflow-num">{s.num}</span>
                  <span className="workflow-icon">
                    <Icon name={s.icon} size={20} />
                  </span>
                </div>
                <h3>{s.title}</h3>
                <p>{s.desc}</p>
              </div>
            ))}
          </CardGrid>
        </div>
      </section>
    </>
  );
}
