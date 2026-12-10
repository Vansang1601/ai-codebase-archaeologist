"use client";

import CardGrid from "./components/CardGrid";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, getToken, type Repo } from "../lib/api";
import { useI18n } from "../lib/i18n";
import { buildZipBlob, shouldIncludeLocalFile } from "../lib/zipBuilder";
import Icon from "./components/Icon";
import { messageOf } from "./components/WorkspaceUI";

type ImportMode = "url" | "zip" | "folder" | "snippet";

export default function HomeHero() {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const zipInputRef = useRef<HTMLInputElement>(null);
  const folderInputRef = useRef<HTMLInputElement>(null);

  const [importMode, setImportMode] = useState<ImportMode>("url");
  const [url, setUrl] = useState("");
  const [branch, setBranch] = useState("");
  const [projectName, setProjectName] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [folderFiles, setFolderFiles] = useState<File[]>([]);
  const [folderLabel, setFolderLabel] = useState("");
  const [snippetFilename, setSnippetFilename] = useState("app.py");
  const [snippetCode, setSnippetCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [busyMsg, setBusyMsg] = useState("");
  const [error, setError] = useState("");
  const [createdId, setCreatedId] = useState("");
  const [recentRepos, setRecentRepos] = useState<Repo[]>([]);

  useEffect(() => {
    let alive = true;
    if (!getToken()) return;
    api.repos(false).then(
      (list) => {
        if (alive) setRecentRepos(list.filter((r) => !r.deleted_at).slice(0, 6));
      },
      () => {}
    );
    return () => {
      alive = false;
    };
  }, []);

  // Enable directory picker attribute cleanly on folder input
  useEffect(() => {
    const el = folderInputRef.current;
    if (el) {
      el.setAttribute("webkitdirectory", "");
      el.setAttribute("directory", "");
    }
  }, [importMode]);

  const trimmedUrl = url.trim();
  const urlValid =
    !trimmedUrl ||
    /^https?:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+(\.git)?\/?$/.test(trimmedUrl) ||
    /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/.test(trimmedUrl);

  async function analyze(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setError("");
    setCreatedId("");

    if (importMode === "zip") {
      if (!getToken()) {
        setError(
          vi
            ? "Bạn cần đăng nhập tài khoản trước khi tải tệp .zip lên phân tích."
            : "Please sign in before uploading a .zip archive."
        );
        return;
      }
      if (!zipFile) {
        setError(vi ? "Vui lòng chọn tệp .zip trước khi phân tích." : "Please select a .zip archive first.");
        return;
      }
      if (zipFile.size > 100 * 1024 * 1024) {
        setError(
          vi
            ? "Tệp .zip vượt quá giới hạn 100 MB. Hãy xóa thư mục node_modules/.git/.venv/bin/obj trước khi nén."
            : "Archive exceeds 100 MB limit. Remove node_modules/.git/.venv/bin/obj before zipping."
        );
        return;
      }
      setBusy(true);
      setBusyMsg(vi ? "Đang tải lên & lập chỉ mục tệp .zip..." : "Uploading & indexing .zip...");
      try {
        const res = await api.uploadZipRepo(zipFile, {
          filename: zipFile.name,
          projectName: projectName.trim() || undefined,
          sourceMode: "zip",
        });
        setCreatedId(res.repository_id);
        router.push("/repos/" + res.repository_id + "?job=" + encodeURIComponent(res.job_id));
      } catch (err) {
        setError(messageOf(err, locale));
        setBusy(false);
      }
      return;
    }

    if (importMode === "folder") {
      if (!getToken()) {
        setError(
          vi
            ? "Bạn cần đăng nhập tài khoản trước khi tải thư mục dự án lên phân tích."
            : "Please sign in before uploading a local folder."
        );
        return;
      }
      if (!folderFiles.length) {
        setError(vi ? "Vui lòng chọn thư mục dự án từ máy tính trước." : "Please pick a local project folder first.");
        return;
      }
      setBusy(true);
      setBusyMsg(vi ? `Đang đóng gói ${folderFiles.length} tệp mã nguồn...` : `Packaging ${folderFiles.length} source files...`);
      try {
        const entries = [];
        let totalBytes = 0;
        const maxPayloadBytes = 80 * 1024 * 1024;
        for (const f of folderFiles.slice(0, 2000)) {
          if (totalBytes + f.size > maxPayloadBytes) break;
          const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name;
          const buf = new Uint8Array(await f.arrayBuffer());
          entries.push({ path: rel, data: buf });
          totalBytes += buf.byteLength;
        }
        if (!entries.length) {
          throw new Error(vi ? "Không có tệp mã nguồn phù hợp để đóng gói." : "No eligible source files to package.");
        }
        const zipBlob = buildZipBlob(entries);
        const name = projectName.trim() || folderLabel || "local-folder";
        setBusyMsg(vi ? "Đang phân tích AST & dựng đồ thị phụ thuộc..." : "Running AST & dependency indexing...");
        const res = await api.uploadZipRepo(zipBlob, {
          filename: `${name}.zip`,
          projectName: name,
          sourceMode: "folder",
        });
        setCreatedId(res.repository_id);
        router.push("/repos/" + res.repository_id + "?job=" + encodeURIComponent(res.job_id));
      } catch (err) {
        setError(messageOf(err, locale));
        setBusy(false);
      }
      return;
    }

    if (importMode === "snippet") {
      if (!getToken()) {
        setError(
          vi
            ? "Bạn cần đăng nhập tài khoản trước khi phân tích đoạn mã nguồn."
            : "Please sign in before analyzing a pasted code snippet."
        );
        return;
      }
      if (snippetCode.trim().length < 3) {
        setError(vi ? "Vui lòng dán đoạn mã nguồn vào ô bên trên để phân tích." : "Please paste a code snippet to analyze.");
        return;
      }
      setBusy(true);
      setBusyMsg(vi ? "Đang lập chỉ mục đoạn mã nguồn..." : "Indexing code snippet...");
      try {
        let fname = snippetFilename.trim() || "app.py";
        if (!fname.includes(".")) {
          const codeLow = snippetCode.toLowerCase();
          if (codeLow.includes("import react") || codeLow.includes("export default") || codeLow.includes("function ")) {
            fname += ".tsx";
          } else if (codeLow.includes("select ") && codeLow.includes(" from ")) {
            fname += ".sql";
          } else {
            fname += ".py";
          }
        }
        const name = projectName.trim() || fname.replace(/\.[^.]+$/, "") || "code-snippet";
        const encoder = new TextEncoder();
        const zipBlob = buildZipBlob([{ path: fname, data: encoder.encode(snippetCode) }]);
        const res = await api.uploadZipRepo(zipBlob, {
          filename: `${name}.zip`,
          projectName: name,
          sourceMode: "snippet",
        });
        setCreatedId(res.repository_id);
        router.push("/repos/" + res.repository_id + "?job=" + encodeURIComponent(res.job_id));
      } catch (err) {
        setError(messageOf(err, locale));
        setBusy(false);
      }
      return;
    }

    if (!url.trim()) return;
    setBusy(true);
    setBusyMsg(vi ? "Đang khởi tạo phân tích kho GitHub..." : t.btnAnalyzing);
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

  function handleFolderSelect(fileList: FileList | null) {
    if (!fileList || !fileList.length) return;
    const raw = Array.from(fileList);
    const firstRel = (raw[0] as File & { webkitRelativePath?: string }).webkitRelativePath || "";
    const rootName = firstRel.includes("/") ? firstRel.split("/")[0] : "local-folder";
    const valid = raw.filter((f) => {
      const rel = (f as File & { webkitRelativePath?: string }).webkitRelativePath || f.name;
      return shouldIncludeLocalFile(rel, f.size);
    });
    if (!valid.length) {
      setError(vi ? "Không tìm thấy tệp mã nguồn hợp lệ trong thư mục này." : "No readable source files found in this folder.");
      setFolderFiles([]);
      return;
    }
    setFolderLabel(rootName);
    if (!projectName) setProjectName(rootName);
    setFolderFiles(valid);
    setError("");
  }

  const steps = [
    {
      num: "01",
      icon: "repository" as const,
      title: vi ? "Nhập từ 4 nguồn mã linh hoạt" : "4 Flexible Code Inputs",
      desc: vi
        ? "Hỗ trợ đường dẫn GitHub, tải tệp .zip, chọn nguyên thư mục từ máy tính hoặc dán trực tiếp đoạn mã."
        : "Analyze from GitHub URL, .zip archive, local project folder, or pasted source code.",
    },
    {
      num: "02",
      icon: "layers" as const,
      title: vi ? "Quét AST & dựng đồ thị phụ thuộc" : "AST Parsing & Dependency Graph",
      desc: vi
        ? "Tự động đọc cấu trúc thư mục, trích xuất hàm/lớp, tìm màn hình/API và liên kết import giữa các tệp."
        : "Reads folder structure, extracts symbols, discovers UI/API surfaces, and links file imports.",
    },
    {
      num: "03",
      icon: "inspect" as const,
      title: vi ? "Giải thích chi tiết cả khi thiếu README" : "Deep Synthesis Even Without README",
      desc: vi
        ? "Tóm tắt mục tiêu dự án bằng tiếng Việt, liệt kê chức năng chính, luồng thực thi và lịch sử tác giả."
        : "Synthesizes project purpose, core capabilities, execution flows, and contributor history.",
    },
    {
      num: "04",
      icon: "audit" as const,
      title: vi ? "Kiểm toán AI, chỉnh sửa & xuất báo cáo" : "AI Audit, Edit & Export Reports",
      desc: vi
        ? "Chấm điểm sức khỏe kiến trúc, hỏi đáp kèm trích dẫn dòng, sửa trực tiếp và tải .zip / báo cáo .docx."
        : "Score architecture health, ask cited AI questions, edit in-browser, and export .zip / .docx.",
    },
  ];

  const modeTabs: Array<{ id: ImportMode; label: string; icon: "github" | "folder" | "layers" | "code" }> = [
    { id: "url", label: vi ? "URL GitHub" : "GitHub URL", icon: "github" },
    { id: "zip", label: vi ? "Tải tệp .zip" : "Upload .zip", icon: "layers" },
    { id: "folder", label: vi ? "Chọn thư mục" : "Local Folder", icon: "folder" },
    { id: "snippet", label: vi ? "Dán mã nguồn" : "Paste Code", icon: "code" },
  ];

  return (
    <>
      <section id="analyze" className="hero-band hero-band-illustrated">
        <div className="wrap hero-layout hero-layout-illustrated">
          <div className="hero-copy">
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

            <div className="import-tabs" role="tablist" aria-label={vi ? "Nguồn mã nguồn" : "Source input mode"} style={{ flexWrap: "wrap", gap: 6 }}>
              {modeTabs.map((mt) => (
                <button
                  key={mt.id}
                  type="button"
                  role="tab"
                  aria-selected={importMode === mt.id}
                  className={`import-tab${importMode === mt.id ? " active" : ""}`}
                  onClick={() => {
                    setImportMode(mt.id);
                    setError("");
                  }}
                >
                  <Icon name={mt.icon} size={15} />
                  {mt.label}
                </button>
              ))}
            </div>

            <form onSubmit={analyze} className="import-form">
              {importMode === "url" && (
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
                        boxShadow: "none",
                        fontSize: "14.5px",
                        padding: "6px 0",
                        width: "100%",
                        minWidth: 0,
                        flex: 1,
                        color: "inherit",
                      }}
                    />
                  </div>
                </>
              )}

              {importMode === "zip" && (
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
                      if (file && !projectName) setProjectName(file.name.replace(/\.zip$/i, ""));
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
                        if (!projectName) setProjectName(file.name.replace(/\.zip$/i, ""));
                        setError("");
                      } else if (file) {
                        setError(vi ? "Chỉ hỗ trợ tệp định dạng .zip" : "Only .zip files are supported.");
                      }
                    }}
                  >
                    <Icon name="layers" size={22} />
                    <span>
                      {zipFile
                        ? `${zipFile.name} (${(zipFile.size / 1024 / 1024).toFixed(2)} MB)`
                        : vi
                          ? "Kéo thả tệp .zip vào đây hoặc nhấn để chọn tệp"
                          : "Drop a .zip archive here or click to browse"}
                    </span>
                  </button>
                  <div className="branch-select-wrap" style={{ marginTop: 0 }}>
                    <Icon name="repository" size={15} />
                    <input
                      type="text"
                      placeholder={vi ? "Tên dự án (tùy chọn)" : "Project name (optional)"}
                      value={projectName}
                      readOnly={busy}
                      maxLength={120}
                      onChange={(e) => setProjectName(e.target.value)}
                      style={{ border: "none", background: "transparent", outline: "none", fontSize: "14.5px", padding: "6px 0", width: "100%", color: "inherit" }}
                    />
                  </div>
                </>
              )}

              {importMode === "folder" && (
                <>
                  <input
                    ref={folderInputRef}
                    type="file"
                    multiple
                    hidden
                    disabled={busy}
                    onChange={(e) => handleFolderSelect(e.target.files)}
                  />
                  <button
                    type="button"
                    disabled={busy}
                    className="zip-upload-area"
                    onClick={() => folderInputRef.current?.click()}
                  >
                    <Icon name="folder" size={22} />
                    <span>
                      {folderFiles.length > 0
                        ? vi
                          ? `Thư mục "${folderLabel}" · ${folderFiles.length} tệp mã nguồn hợp lệ (đã lọc node_modules/.git/.env)`
                          : `Folder "${folderLabel}" · ${folderFiles.length} eligible source files`
                        : vi
                          ? "Nhấn để chọn nguyên thư mục dự án trên máy tính (tự lọc node_modules, .git, .env)"
                          : "Click to select a local project folder (auto-skips node_modules, .git, .env)"}
                    </span>
                  </button>
                  <div className="branch-select-wrap" style={{ marginTop: 0 }}>
                    <Icon name="repository" size={15} />
                    <input
                      type="text"
                      placeholder={vi ? "Tên dự án (tùy chọn)" : "Project name (optional)"}
                      value={projectName}
                      readOnly={busy}
                      maxLength={120}
                      onChange={(e) => setProjectName(e.target.value)}
                      style={{ border: "none", background: "transparent", outline: "none", fontSize: "14.5px", padding: "6px 0", width: "100%", color: "inherit" }}
                    />
                  </div>
                </>
              )}

              {importMode === "snippet" && (
                <div style={{ flex: "1 1 100%", display: "grid", gap: 8 }}>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                    <input
                      type="text"
                      placeholder={vi ? "Tên dự án (vd: auth-service)" : "Project name"}
                      value={projectName}
                      readOnly={busy}
                      onChange={(e) => setProjectName(e.target.value)}
                      style={{ padding: "8px 10px", fontSize: 14 }}
                    />
                    <input
                      type="text"
                      placeholder={vi ? "Tên tệp (vd: app.py, index.ts)" : "Filename (e.g. app.py)"}
                      value={snippetFilename}
                      readOnly={busy}
                      onChange={(e) => setSnippetFilename(e.target.value)}
                      style={{ padding: "8px 10px", fontSize: 14 }}
                    />
                  </div>
                  <textarea
                    rows={4}
                    readOnly={busy}
                    value={snippetCode}
                    onChange={(e) => setSnippetCode(e.target.value)}
                    placeholder={
                      vi
                        ? "Dán mã nguồn Python / TypeScript / JavaScript / SQL / Go... vào đây để phân tích nhanh cấu trúc, chức năng và bảo mật..."
                        : "Paste Python / TypeScript / JS / SQL / Go source code here for instant analysis..."
                    }
                    style={{
                      width: "100%",
                      padding: "10px 12px",
                      fontFamily: "var(--mono)",
                      fontSize: 13,
                      borderRadius: 10,
                      resize: "vertical",
                    }}
                  />
                </div>
              )}

              <button
                className="primary"
                type="submit"
                disabled={busy || (importMode === "url" && !!trimmedUrl && !urlValid)}
              >
                {busy ? busyMsg || (vi ? "Đang phân tích..." : t.btnAnalyzing) : vi ? "Bắt đầu phân tích" : "Start Analysis"}
                {busy ? <span className="spinner" /> : <Icon name="arrow" size={16} />}
              </button>
            </form>

            {importMode === "url" && trimmedUrl && (
              <div className={`url-validation-hint ${urlValid ? "ok" : "bad"}`} aria-live="polite">
                {urlValid
                  ? vi
                    ? "✓ Đường dẫn GitHub hợp lệ, sẵn sàng phân tích."
                    : "✓ Valid GitHub repository URL."
                  : vi
                    ? "Định dạng hợp lệ: https://github.com/owner/repo"
                    : "Expected format: https://github.com/owner/repo"}
              </div>
            )}

            <div style={{ marginTop: "14px", fontSize: "15px", color: "var(--muted)" }}>
              {vi ? "Chưa có kho mã? " : "No repository handy? "}
              <Link
                href="/library"
                style={{
                  color: "var(--jewel-mint)",
                  fontWeight: 650,
                  textDecoration: "underline",
                  textUnderlineOffset: "3px",
                }}
              >
                {vi ? "Mở thư viện dự án →" : "Open project library →"}
              </Link>
            </div>

            {error && (
              <div className="notice error" role="alert">
                {error}{" "}
                {!getToken() && importMode !== "url" && (
                  <Link href="/login" style={{ color: "var(--jewel-mint)", fontWeight: 700, marginLeft: 6 }}>
                    {vi ? "Đăng nhập ngay →" : "Sign in now →"}
                  </Link>
                )}{" "}
                {createdId && <Link href={"/repos/" + createdId}>{t.openToRetry}</Link>}
              </div>
            )}
          </div>
          <div className="hero-art-spacer" aria-hidden="true" />
        </div>
      </section>

      {/* Recent Analyzed Repositories Strip */}
      {recentRepos.length > 0 && (
        <section className="home-recent-band" aria-label={vi ? "Dự án phân tích gần đây" : "Recent analyzed projects"}>
          <div className="home-recent-head">
            <div>
              <h2 style={{ margin: 0, fontSize: 22 }}>
                {vi ? "Dự án phân tích gần đây" : "Recently analyzed repositories"}
              </h2>
              <p className="muted" style={{ margin: "4px 0 0", fontSize: 15 }}>
                {vi
                  ? "Mở lại nhanh các dự án đã lập chỉ mục trong không gian làm việc của bạn."
                  : "Reopen indexed snapshots from your workspace."}
              </p>
            </div>
            <Link href="/library" className="jewel-ghost-btn">
              {vi ? "Xem tất cả" : "View all"} →
            </Link>
          </div>
          <div className="home-recent-grid">
            {recentRepos.map((r) => (
              <Link key={r.id} href={`/repos/${r.id}`} className="home-recent-card">
                <div className="home-recent-meta">
                  <span>{r.owner}</span>
                  <span className="jewel-sb-version-status" style={{ fontSize: 12.5 }}>
                    <span className="jewel-dot" aria-hidden="true" />
                    {r.status === "ready" || r.status === "completed"
                      ? vi
                        ? "Đã phân tích"
                        : "Analyzed"
                      : r.status}
                  </span>
                </div>
                <strong>{r.display_name || r.name}</strong>
                <div className="home-recent-meta">
                  <code>
                    {r.snapshot?.branch || "main"}
                    {r.snapshot?.commit_sha ? ` · ${r.snapshot.commit_sha.slice(0, 7)}` : ""}
                  </code>
                  <span>
                    {r.snapshot ? `${r.snapshot.file_count} ${vi ? "tệp" : "files"}` : vi ? "Đang chờ" : "Pending"}
                  </span>
                </div>
              </Link>
            ))}
          </div>
        </section>
      )}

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
                ? "Từ tiếp nhận mã nguồn đa định dạng đến giải mã kiến trúc, kiểm toán AI và xuất báo cáo chuyên sâu."
                : "From multi-source ingestion to architecture synthesis, deep AI auditing, and .docx reporting."}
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
