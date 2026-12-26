"use client";

import SourceReader from "./SourceReader";
import CardGrid from "./CardGrid";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, type AskResult, type Contributor, type CoveragePack, type DocsDriftPack, type FileDetail, type SourceLocation, type Repo } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import FileTree from "./FileTree";
import FileMap from "./FileMap";
import DependencyMap from "./DependencyMap";
export { DependencyMap as Graph };
import Icon from "./Icon";
import CodeEditPanel from "./CodeEdit";
import ProjectSummary from "./ProjectSummary";
import { messageOf, ReadView, Status, useRead } from "./WorkspaceUI";

function sourceUrl(repo: Repo, sha: string, path: string, start?: number | null, end?: number | null) {
  const file = path.split("/").map(encodeURIComponent).join("/");
  const lines = start ? "#L" + start + (end && end > start ? "-L" + end : "") : "";
  return (
    "https://github.com/" +
    encodeURIComponent(repo.owner) +
    "/" +
    encodeURIComponent(repo.name) +
    "/blob/" +
    encodeURIComponent(sha) +
    "/" +
    file +
    lines
  );
}

function avatarColor(name: string) {
  let h = 0;
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `hsl(${h} 55% 42%)`;
}

function avatarInitials(name: string) {
  return name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
}

export function Overview({
  repo,
  location,
  onOpen,
  cited = [],
  editedFiles = {},
  onApplyEdit,
}: {
  repo: Repo;
  location?: SourceLocation | null;
  onOpen?: (source: SourceLocation) => void;
  cited?: SourceLocation[];
  editedFiles?: Record<string, string>;
  onApplyEdit?: (path: string, content: string) => void;
}) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const s = repo.snapshot!;
  const [zipBusy, setZipBusy] = useState(false);
  const [zipErr, setZipErr] = useState("");
  const editedCount = Object.keys(editedFiles).length;
  const metrics = [
    { name: t.statFiles, key: "file_count" as const, icon: "file" as const },
    { name: t.statSymbols, key: "symbol_count" as const, icon: "code" as const },
    { name: t.statDeps, key: "dependency_count" as const, icon: "graph" as const },
    { name: t.statChunks, key: "chunk_count" as const, icon: "layers" as const },
  ];

  async function handleDownloadZip() {
    if (zipBusy) return;
    setZipBusy(true);
    setZipErr("");
    try {
      await api.downloadEditedZip(repo.id, editedFiles, repo.name,s.commit_sha);
    } catch (e) {
      setZipErr(messageOf(e, locale));
    } finally {
      setZipBusy(false);
    }
  }

  return (
    <div className="overview-combined">
      <section className="panel">
        <ProjectSummary key={locale + s.commit_sha} repo={repo} onOpen={onOpen} />
        <details className="folder-disclosure revision-folder">
          <summary><Icon name="commit" size={18} />{vi ? "Số liệu phiên bản" : "Revision statistics"}</summary>
          <dl className="metrics" style={{ marginTop: 22 }}>
            {metrics.map(({ name, key, icon }) => {
              const values = (repo.snapshot_history || []).map((point) => point[key] ?? 0);
              const min = Math.min(...values),
                max = Math.max(...values);
              const points = values
                .map((v, i) =>
                  [
                    2 + (i * 106) / (values.length - 1),
                    max === min ? 15 : 27 - ((v - min) * 24) / (max - min),
                  ].join(","),
                )
                .join(" ");
              return (
                <div key={name} className="metric-card-tech">
                  <div className="metric-card-head">
                    <dt>{name}</dt>
                    <span className="metric-icon-badge" aria-hidden="true">
                      <Icon name={icon} size={15} />
                    </span>
                  </div>
                  <dd>{(s[key] ?? 0).toLocaleString(vi ? "vi-VN" : "en-US")}</dd>
                  {values.length >= 2 ? (
                    <svg
                      viewBox="0 0 110 30"
                      className="spark spark-animated"
                      role="img"
                      aria-label={name + " · " + values.join(" → ")}
                    >
                      <title>{values.join(" → ")}</title>
                      <polyline points={points} />
                    </svg>
                  ) : (
                    <div className="metric-pulse-bar" aria-hidden="true"><span /></div>
                  )}
                </div>
              );
            })}
          </dl>
          <p className="metric-note">
            {(repo.snapshot_history?.length || 0) > 1
              ? (vi ? "Xu hướng qua các phiên bản đã phân tích" : "Trend across indexed revisions") +
                " · " +
                repo.snapshot_history!.length
              : vi
                ? "Xu hướng biến động sẽ hiển thị từ lần phân tích thứ hai."
                : "Revision trends appear after a second indexed revision."}
          </p>
          <dl className="facts">
            <div>
              <dt>{t.factSha}</dt>
              <dd>
                <code>{s.commit_sha}</code>
              </dd>
            </div>
            <div>
              <dt>{t.factBranch}</dt>
              <dd>{s.branch || t.factBranchUnknown}</dd>
            </div>
          </dl>
        </details>
      </section>

      {onOpen && (
        <Files
          repo={repo}
          location={location ?? null}
          onOpen={onOpen}
          cited={cited}
          editedFiles={editedFiles}
          onApplyEdit={onApplyEdit}
          downloadAction={<>
            <button
              type="button"
              className="export-docx-btn"
              disabled={zipBusy}
              onClick={handleDownloadZip}
              title={vi ? "Tải các tệp đã lập chỉ mục (gồm các tệp đã chỉnh sửa)" : "Download indexed files (.zip with edits)"}
            >
              {zipBusy ? <span className="spinner" /> : <Icon name="folder" size={15} />}
              {editedCount > 0
                ? (vi ? `Tải dự án đã sửa (${editedCount} tệp) .zip` : `Download edited (${editedCount}) .zip`)
                : (vi ? "Tải mã nguồn .zip" : "Download .zip")}
            </button>
            {zipErr && <span className="notice error" role="alert">{zipErr}</span>}
          </>}
        />
      )}
    </div>
  );
}

function SourceFile({
  id,
  repoName,
  location,
  onOpen,
  editedFiles,
  onApplyEdit,
}: {
  id: string;
  repoName: string;
  location: SourceLocation;
  onOpen: (source: SourceLocation) => void;
  editedFiles?: Record<string, string>;
  onApplyEdit?: (path: string, content: string) => void;
}) {
  const {locale}=useI18n();
  const { path, commit_sha } = location;
  const read = useRead(useCallback(() => api.file(id, path, commit_sha), [id, path, commit_sha]));
  return (
    <ReadView read={read}>
      {(file) => {
        const currentFile = editedFiles?.[file.path] !== undefined
          ? { ...file, content: editedFiles[file.path] }
          : file;
        return (
          <div className="file-view">
            <SourceReader key={id+file.commit_sha+file.path} repoId={id} modified={currentFile!==file}
              file={currentFile}
              location={location}

            />
            <details className="editor-fold"><summary>{locale==="vi"?"Mở xưởng sửa mã":"Open change editor"}</summary>
            <CodeEditPanel
              key={`${path}:${commit_sha}:${location.line_start}:${location.line_end}`}
              id={id}
              repoName={repoName}
              file={currentFile}
              location={location}
              editedFiles={editedFiles}
              onApplyEdit={onApplyEdit}
            />
            </details>
          </div>
        );
      }}
    </ReadView>
  );
}

export function Files({
  repo,
  location,
  onOpen,
  cited,
  editedFiles = {},
  onApplyEdit,
  downloadAction,
}: {
  downloadAction?: React.ReactNode;
  repo: Repo;
  location: SourceLocation | null;
  onOpen: (source: SourceLocation) => void;
  cited: SourceLocation[];
  editedFiles?: Record<string, string>;
  onApplyEdit?: (path: string, content: string) => void;
}) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const sha = repo.snapshot!.commit_sha;
  const read = useRead(useCallback(() => api.files(repo.id, sha), [repo.id, sha]));
  const [query, setQuery] = useState("");
  const [langFilter, setLangFilter] = useState("all");
  const [pillarFilter, setPillarFilter] = useState("all");
  const [searchHits,setSearchHits]=useState<SourceLocation[]>([]);
  const [searchHint,setSearchHint]=useState("");
  useEffect(()=>{setSearchHits([]);setSearchHint("")},[query,sha]);
  const [compare,setCompare]=useState(location?.compare_path || "");
  useEffect(() => {
    if (location?.compare_path !== undefined) {
      setCompare(location.compare_path || "");
    }
  }, [location?.compare_path, location?.path]);
  const [openTabs, setOpenTabs] = useState<string[]>([]);
  const filterRef = useRef<HTMLInputElement>(null);
  const path = location?.path || "";
  const setPath = (p: string) => {
    setOpenTabs((prev) => (prev.includes(p) ? prev : [...prev, p]));
    onOpen({ path: p, commit_sha: repo.snapshot!.commit_sha });
  };

  useEffect(() => {
    if (path) setOpenTabs((prev) => (prev.includes(path) ? prev : [...prev, path]));
  }, [path]);

  // Focus the source search from the keyboard.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && ["k", "p"].includes(e.key.toLowerCase())) {
        e.preventDefault();
        filterRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <section className="panel">
      <div className="source-heading"><h2>{t.filesHeading}</h2>{downloadAction}</div>
      <ReadView read={read}>
        {(files) => {
          if (!files.length) return <p className="notice">{t.filesEmpty}</p>;
          const langs = Array.from(new Set(files.map((f) => f.language).filter((l) => l && l !== "unknown"))).sort();
          const matches = files.filter((f) => {
            const matchText = f.path.toLowerCase().includes(query.trim().toLowerCase());
            const matchLang = langFilter === "all" || f.language === langFilter;
            const low = f.path.toLowerCase();
            const matchPillar =
              pillarFilter === "all" ||
              (pillarFilter === "ui" && (/\.(jsp|vue|svelte|jsx|htm)$/.test(low) || low.includes("frontend/") || low.endsWith(".tsx") || low.endsWith(".jsx") || low.endsWith(".html"))) ||
              (pillarFilter === "api" && (/(servlet|controller)\./.test(low) || low.includes("router") || low.includes("route") || low.includes("main.py") || low.includes("api"))) ||
              (pillarFilter === "db" && (low.includes("model") || low.includes("schema") || low.includes("migration") || low.endsWith(".sql"))) ||
              (pillarFilter === "sec" && (low.includes("auth") || low.includes("security") || low.includes("test") || low.includes("config")));
            return matchText && matchLang && matchPillar;
          });
          return (
            <>
              <p className="muted">
                {t.filesCountText} {files.length.toLocaleString(vi ? "vi-VN" : "en-US")}{" "}
                {repo.snapshot && repo.snapshot.file_count > files.length
                  ? ` / ${repo.snapshot.file_count.toLocaleString(vi ? "vi-VN" : "en-US")} ${t.filesCountTotal}`
                  : t.filesCountTotal}
                .
              </p>
              <div className="explorer">
                <aside>
                  <label htmlFor="file-filter">{t.filesFilterLabel} (Ctrl/⌘+K)</label>
                  <input
                    ref={filterRef}
                    type="search"
                    id="file-filter"
                    value={query}
                    placeholder={t.filesFilterPlaceholder}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                  <button type="button" className="quiet small" disabled={query.trim().length<2} onClick={async()=>{
                    const text=query.trim();
                    try{
                      const result=await api.searchSource(repo.id,sha,text);
                      if(filterRef.current?.value.trim()!==text)return;
                      setSearchHits(result.hits);
                      setSearchHint(result.hits.length+(result.more?"+":"")+(vi?" kết quả":" matches"));
                    }catch(err){setSearchHint(messageOf(err))}
                  }}>{vi?"Tìm trong mã":"Search contents"}</button>
                  <small role="status">{searchHint}</small>
                  {searchHits.map(hit=><button className="quiet lesson-link" key={hit.path+":"+hit.line_start} onClick={()=>onOpen(hit)}>{hit.path}:{hit.line_start}</button>)}
                  <select
                    aria-label={vi ? "Lọc theo mục phân tích" : "Filter by analysis pillar"}
                    value={pillarFilter}
                    onChange={(e) => setPillarFilter(e.target.value)}
                    style={{ marginTop: 6, width: "100%", padding: "6px 8px", borderRadius: 6, border: "1px solid var(--rule)", background: "var(--surface)", color: "var(--text)", fontSize: 13 }}
                  >
                    <option value="all">{vi ? "Mọi mục phân tích" : "All pillars"}</option>
                    <option value="ui">{vi ? "1. Giao diện & UI" : "1. Frontend & UI"}</option>
                    <option value="api">{vi ? "2. API & Backend" : "2. API & Backend"}</option>
                    <option value="db">{vi ? "3. Cơ sở dữ liệu" : "3. Database & Models"}</option>
                    <option value="sec">{vi ? "4. Bảo mật & Test" : "4. Security & Tests"}</option>
                  </select>
                  {langs.length > 1 && (
                    <select
                      aria-label={vi ? "Lọc theo ngôn ngữ" : "Filter by language"}
                      value={langFilter}
                      onChange={(e) => setLangFilter(e.target.value)}
                      style={{ marginTop: 6, width: "100%", padding: "6px 8px", borderRadius: 6, border: "1px solid var(--rule)", background: "var(--surface)", color: "var(--text)", fontSize: 13 }}
                    >
                      <option value="all">{vi ? "Tất cả ngôn ngữ" : "All languages"}</option>
                      {langs.map((l) => (
                        <option key={l} value={l}>{l}</option>
                      ))}
                    </select>
                  )}
                  <FileTree
                    files={matches}
                    active={path}
                    cited={cited}
                    sha={repo.snapshot!.commit_sha}
                    filtering={Boolean(query.trim() || langFilter !== "all")}
                    open={setPath}
                  />
                </aside>
                <div>
                  {openTabs.length > 0 && (
                    <div className="reader-tabs" role="tablist" aria-label={vi ? "Tệp đang mở" : "Open file tabs"}>
                      {openTabs.map((tb) => (
                        <div key={tb} className={`reader-tab${tb === path ? " active" : ""}`}>
                          <button type="button" onClick={() => setPath(tb)} title={tb}>
                            {tb.split("/").pop()}
                          </button>
                          <button
                            type="button"
                            className="reader-tab-close"
                            onClick={() => {const next=openTabs.filter(x=>x!==tb);setOpenTabs(next);if(tb===path&&next.length)setPath(next[next.length-1])}} disabled={tb===path&&openTabs.length===1}
                            aria-label={vi ? "Đóng thẻ" : "Close tab"}
                          >
                            ×
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                  {location && <label>{vi?"Xem song song":"Compare with"} <select value={compare} onChange={e=>setCompare(e.target.value)}><option value="">{vi?"Một tệp":"Single file"}</option>{files.map(f=><option key={f.path} value={f.path}>{f.path}</option>)}</select></label>}
                  <div className={compare?"compare-files":""}>
                  {location ? (
                    <SourceFile
                      key={location.commit_sha + path}
                      id={repo.id}
                      repoName={repo.name}
                      location={location}
                      onOpen={onOpen}
                      editedFiles={editedFiles}
                      onApplyEdit={onApplyEdit}
                    />
                  ) : (
                    <p className="notice">{t.filesPrompt}</p>
                  )}
                  {location && compare && <SourceFile key={compare} id={repo.id} repoName={repo.name} location={{path:compare,commit_sha:location.commit_sha}} onOpen={onOpen} editedFiles={editedFiles} onApplyEdit={onApplyEdit}/>}
                  </div>
                  <details><summary>Dung lượng tệp</summary><FileMap files={matches} active={path} open={setPath}/></details>
                </div>
              </div>
            </>
          );
        }}
      </ReadView>
    </section>
  );
}

export function Ask({
  repo,
  onOpen,
}: {
  repo: Repo;
  onOpen?: (location: SourceLocation) => void;
}) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [qaHistory, setQaHistory] = useState<Array<{ id: string; question: string; createdAt: string; result: AskResult }>>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activePreset, setActivePreset] = useState<string | null>(null);
  const [driftData, setDriftData] = useState<DocsDriftPack | null>(null);
  const [covData, setCovData] = useState<CoveragePack | null>(null);
  const [labBusy, setLabBusy] = useState<"drift" | "coverage" | null>(null);
  const [labErr, setLabErr] = useState("");

  useEffect(()=>{
    let active=true;
    setQaHistory([]);
    api.chatHistory(repo.id,repo.snapshot?.commit_sha).then(({messages})=>{
      if(!active)return;
      // Dùng chung một lịch sử & bộ dẫn chứng cho cả Hỏi đáp trong dự án và khung chat Archie cạnh mã
      const bySession = new Map<string, typeof messages>();
      for (const m of messages) {
        const sid = m.session_id || "default";
        const arr = bySession.get(sid) || [];
        arr.push(m);
        bySession.set(sid, arr);
      }
      const pairs: Array<{ id: string; question: string; createdAt: string; result: AskResult }> = [];
      for (const rows of bySession.values()) {
        for (let i = 1; i < rows.length; i++) {
          const m = rows[i];
          const prev = rows[i - 1];
          if (m.role === "assistant" && prev.role === "user") {
            pairs.push({
              question: prev.content,
              id: m.id,
              createdAt: m.created_at ? new Date(m.created_at).toLocaleString() : "",
              result: { answer: m.content, grounded: m.provenance === "grounded", evidence: m.evidence || [] },
            });
          }
        }
      }
      setQaHistory(pairs.reverse());
    }).catch(()=>{if(active)setError("Không tải được lịch sử")});
    return ()=>{active=false};
  },[repo.id,repo.snapshot?.commit_sha]);

  async function runDriftCheck() {
    if (labBusy) return;
    setLabBusy("drift");
    setLabErr("");
    try {
      const res = await api.docsDrift(repo.id, vi ? "vi" : "en");
      setDriftData(res);
    } catch (err) {
      setLabErr(messageOf(err));
    } finally {
      setLabBusy(null);
    }
  }

  async function runCoverageCheck() {
    if (labBusy) return;
    setLabBusy("coverage");
    setLabErr("");
    try {
      const res = await api.coverage(repo.id, vi ? "vi" : "en");
      setCovData(res);
    } catch (err) {
      setLabErr(messageOf(err));
    } finally {
      setLabBusy(null);
    }
  }

  const presets = [
    {
      id: "blueprint",
      label: vi ? "Giải mã Dự án (Làm gì & Cho ai)" : "Project Blueprint",
      prompt: vi
        ? "Tôi là người mới lần đầu tiếp nhận dự án này. Hãy giải thích cụ thể: trang web/dự án này làm về lĩnh vực gì, dành cho đối tượng người dùng nào, có những nghiệp vụ cốt lõi nào và tệp mã nguồn nào chứng minh điều đó?"
        : "I am onboarding to this codebase for the first time. Explain specifically what domain this project serves, who its users are, its core business workflows, and which source files prove it.",
    },
    {
      id: "domain",
      label: vi ? "Bản đồ Dữ liệu & Nghiệp vụ" : "Data & Domain Model",
      prompt: vi
        ? "Hệ thống này quản lý những bảng dữ liệu / đối tượng (entity/model) nào? Liệt kê các bảng/lớp dữ liệu chính và giải thích cách chúng liên kết với nhau qua mã nguồn."
        : "What database tables and domain entities does this system manage? List primary models and explain how they relate in code.",
    },
    {
      id: "reading",
      label: vi ? "Lộ trình Đọc Code (5 tệp đầu)" : "5-File Reading Order",
      prompt: vi
        ? "Nếu tôi chỉ có 15 phút để hiểu 80% cách hoạt động của dự án này, tôi nên đọc 5 tệp mã nguồn nào theo thứ tự từ 1 đến 5 và mỗi tệp chịu trách nhiệm gì?"
        : "If I have 15 minutes to understand 80% of this project, which 5 source files should I read in order and what does each do?",
    },
    {
      id: "security",
      label: vi ? "Rủi ro Sửa đổi & Bảo mật" : "Risks & Security Audit",
      prompt: vi
        ? "Chỉ ra những tệp trọng yếu có nguy cơ gây lỗi dây chuyền khi sửa đổi và các điểm rủi ro bảo mật/xác thực cần lưu ý (kèm đường dẫn và dòng code cụ thể)."
        : "Identify high-risk files with the largest blast radius when modified and any security or authentication risks with exact file/line citations.",
    },
    {
      id: "provenance",
      label: vi ? "Lịch sử & Quyết định Thiết kế" : "History & Design Rationale",
      prompt: vi
        ? "Tóm tắt cấu trúc kiến trúc, công nghệ chính và quá trình phát triển qua các commit/tác giả của dự án này."
        : "Summarize architectural decisions, core technologies, and evolution across commits/contributors.",
    },
  ];

  async function executeInspection(promptText: string) {
    const cleanQ = promptText.trim();
    if (busy || cleanQ.length < 2) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const res = await api.ask(repo.id, cleanQ, undefined,repo.snapshot?.commit_sha);
      setResult(res);
      const entry = {
        id: `${Date.now()}`,
        question: cleanQ,
        createdAt: new Date().toLocaleTimeString(vi ? "vi-VN" : "en-US", { hour: "2-digit", minute: "2-digit" }),
        result: res,
      };
      setQaHistory((prev) => {
        const next = [entry, ...prev].slice(0, 25);
        return next;
      });
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  async function clearQaHistory(){
    if(!confirm(vi?"Xóa lịch sử hỏi đáp của phiên bản này?":"Clear Q&A for this revision?"))return;
    try{await api.clearChatHistory(repo.id,repo.snapshot?.commit_sha,"workspace-qa");setQaHistory([]);setResult(null)}
    catch(e){setError(messageOf(e))}
  }

  function handleSelectPreset(preset: (typeof presets)[0]) {
    setActivePreset(preset.id);
    setQuestion(preset.prompt);
    setResult(null);
    setError("");
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    executeInspection(question);
  }

  return (
    <section className="panel inspector-panel">
      <div className="inspector-head">
        <div className="inspector-title-row">
          <span className="inspector-badge">
            <Icon name="inspect" size={14} />
            {vi ? "PHÒNG NGHIÊN CỨU & GIẢI MÃ MÃ NGUỒN" : "CODEBASE COMPREHENSION LAB"}
          </span>
          <span className="inspector-tag">
            {vi ? "Mọi kết luận đều đối chiếu bằng chứng mã nguồn" : "Evidence-Grounded Verification"}
          </span>
        </div>
        <h2>{vi ? "Hỏi Archie về dự án" : "Understand & Audit an Unfamiliar Codebase"}</h2>
        <p className="muted">
          {vi
            ? "Dùng để tìm hiểu nhanh một dự án mới từ con số 0: đặt câu hỏi có dẫn chứng dòng code, đối chiếu xem tài liệu README có khớp với code thật không (Docs Drift) và kiểm tra mức độ phủ của quá trình quét."
            : "Built for researching an unfamiliar project from scratch: run cited code queries, detect discrepancies between README docs and real code (Docs Drift), and verify AST scan coverage."}
        </p>
      </div>

      {/* Instant Research Verification Tools (No LLM wait required) */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          gap: 12,
          marginBottom: 16,
        }}
      >
        <div
          style={{
            padding: "14px 16px",
            borderRadius: 12,
            background: "var(--jewel-glass-soft)",
            border: "1px solid var(--jewel-border)",
            display: "grid",
            gap: 8,
            alignContent: "space-between",
          }}
        >
          <div>
            <strong style={{ fontSize: 14.5, color: "var(--jewel-mint)", display: "block", marginBottom: 4 }}>
              {vi ? "1. Đối chiếu Tài liệu vs Mã nguồn (Docs Drift)" : "1. Code-vs-Docs Drift Check"}
            </strong>
            <span style={{ fontSize: 13, color: "var(--muted)" }}>
              {vi
                ? "Tự động kiểm tra xem README mô tả những đường dẫn/chức năng nào mà trong code thật bị thiếu, đổi tên hoặc khác phiên bản."
                : "Checks whether README claims match actual routes and files in this snapshot."}
            </span>
          </div>
          <button
            type="button"
            className="jewel-ghost-btn"
            style={{ justifySelf: "start" }}
            onClick={runDriftCheck}
            disabled={labBusy !== null}
          >
            {labBusy === "drift"
              ? vi ? "Đang đối chiếu..." : "Checking..."
              : vi ? "Chạy đối chiếu Docs vs Code" : "Run Docs-vs-Code Check"}
          </button>
        </div>

        <div
          style={{
            padding: "14px 16px",
            borderRadius: 12,
            background: "var(--jewel-glass-soft)",
            border: "1px solid var(--jewel-border)",
            display: "grid",
            gap: 8,
            alignContent: "space-between",
          }}
        >
          <div>
            <strong style={{ fontSize: 14.5, color: "var(--jewel-aqua)", display: "block", marginBottom: 4 }}>
              {vi ? "2. Báo cáo Độ phủ Quét (Scan Coverage)" : "2. AST & Route Coverage Audit"}
            </strong>
            <span style={{ fontSize: 13, color: "var(--muted)" }}>
              {vi
                ? "Xem chính xác hệ thống đã đọc bao nhiêu tệp, phân giải được bao nhiêu import/route và vùng nào chưa thể xác minh."
                : "Inspect exact files read, import/route resolution rates, and unverified regions."}
            </span>
          </div>
          <button
            type="button"
            className="jewel-ghost-btn"
            style={{ justifySelf: "start" }}
            onClick={runCoverageCheck}
            disabled={labBusy !== null}
          >
            {labBusy === "coverage"
              ? vi ? "Đang đo độ phủ..." : "Measuring..."
              : vi ? "Xem báo cáo Độ phủ Quét" : "Run Coverage Report"}
          </button>
        </div>
      </div>

      {labErr && (
        <div className="notice error" role="alert" style={{ marginBottom: 14 }}>
          {labErr}
        </div>
      )}

      {driftData && (
        <div
          style={{
            padding: "14px 16px",
            borderRadius: 12,
            background: "var(--jewel-glass-soft)",
            border: "1px solid var(--jewel-border)",
            marginBottom: 16,
            display: "grid",
            gap: 8,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <strong style={{ fontSize: 14.5 }}>
              {vi ? "Kết quả đối chiếu Tài liệu vs Mã nguồn" : "Docs-vs-Code Drift Result"}
            </strong>
            <span className="jewel-status-pill">
              {vi ? `Độ khớp: ${driftData.consistency_score}%` : `Consistency: ${driftData.consistency_score}%`} ·{" "}
              {driftData.counts.drifts} {vi ? "điểm lệch" : "drifts"}
            </span>
          </div>
          <p className="muted" style={{ margin: 0, fontSize: 13.5 }}>{driftData.notice}</p>
          {driftData.drifts.length > 0 && (
            <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6, fontSize: 13 }}>
              {driftData.drifts.slice(0, 8).map((d, i) => (
                <li key={i}>
                  <strong>[{d.severity.toUpperCase()}]</strong> <code>{d.claim}</code> — {d.detail}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {covData && (
        <div
          style={{
            padding: "14px 16px",
            borderRadius: 12,
            background: "var(--jewel-glass-soft)",
            border: "1px solid var(--jewel-border)",
            marginBottom: 16,
            display: "grid",
            gap: 8,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
            <strong style={{ fontSize: 14.5 }}>
              {vi ? "Báo cáo Độ phủ Quét & Phân giải AST" : "Scan & AST Coverage Report"}
            </strong>
            <span className="jewel-status-pill">
              {covData.files_read}/{covData.files_total} {vi ? "tệp đã đọc" : "files read"} ·{" "}
              {covData.routes.total} {vi ? "route" : "routes"}
            </span>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 14, fontSize: 13, color: "var(--muted)" }}>
            <span>
              {vi ? "Import nội bộ đã nối:" : "Resolved local imports:"}{" "}
              <strong>{covData.imports.local_resolved}/{covData.imports.local_total}</strong>
            </span>
            <span>
              {vi ? "Route có Frontend gọi:" : "Frontend-linked routes:"}{" "}
              <strong>{covData.routes.matched_frontend}/{covData.routes.total}</strong>
            </span>
            <span>
              {vi ? "Route nối tới DB/Model:" : "DB-linked routes:"}{" "}
              <strong>{covData.routes.db_linked}/{covData.routes.total}</strong>
            </span>
          </div>
          {covData.languages.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
              {covData.languages.slice(0, 6).map((lg) => (
                <span key={lg.language} className="jewel-tech-chip" style={{ fontSize: 12 }}>
                  {lg.language}: {lg.files} ({lg.ast_mode})
                </span>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Preset Research Modes */}
      <div className="inspector-presets-wrap">
        <span className="presets-label">
          <Icon name="file" size={13} />
          {vi ? "Câu hỏi gợi ý" : "Suggested questions"}
        </span>
        <div className="inspector-presets">
          {presets.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`preset-chip${activePreset === p.id ? " active" : ""}`}
              onClick={() => handleSelectPreset(p)}
              disabled={busy}
            >
              <Icon name={p.id === "blueprint" ? "overview" : p.id === "domain" ? "layers" : p.id === "reading" ? "file" : p.id === "security" ? "shieldAlert" : "clock"} size={15} />
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Custom Inspection Form */}
      <form onSubmit={handleSubmit} className="form-stack inspector-form">
        <label htmlFor="inspector-input" className="inspector-input-label">
          <Icon name="inspect" size={14} />
          {vi ? "Đặt câu hỏi trực tiếp về dự án này:" : "Ask a question about this codebase:"}
        </label>
        <div className="inspector-input-box">
          <textarea
            id="inspector-input"
            rows={3}
            minLength={2}
            maxLength={2000}
            required
            readOnly={busy}
            value={question}
            onChange={(e) => {
              setQuestion(e.target.value);
              setError("");
            }}
            placeholder={
              vi
                ? "Ví dụ: Chức năng đặt hàng/giỏ hàng xử lý ở tệp nào và lưu vào những bảng nào trong CSDL?"
                : "e.g., Which files handle checkout/orders and which database tables do they write to?"
            }
          />
          <button
            type="submit"
            className="primary inspector-submit-btn"
            disabled={busy || question.trim().length < 2}
          >
            {busy ? (
              <>
                <span className="spinner" />
                {vi ? "Đang phân tích..." : "Inspecting..."}
              </>
            ) : (
              <>
                <Icon name="search" size={15} />
                {vi ? "Thực thi phân tích" : "Run Inspection"}
              </>
            )}
          </button>
        </div>
      </form>

      {error && (
        <div className="notice error" role="alert">
          {error}
        </div>
      )}

      {/* Persistent Q&A History for this Repository */}
      {qaHistory.length > 0 && (
        <div
          style={{
            marginTop: 12,
            marginBottom: 14,
            padding: "12px 14px",
            borderRadius: 12,
            background: "var(--jewel-glass-soft)",
            border: "1px solid var(--jewel-border)",
            display: "grid",
            gap: 8,
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <strong style={{ fontSize: 13.5, color: "var(--jewel-mint)" }}>
              {vi ? `Lịch sử hỏi đáp (${qaHistory.length})` : `Q&A History (${qaHistory.length})`}
            </strong>
            <button
              type="button"
              className="jewel-ghost-btn"
              style={{ padding: "3px 9px", fontSize: 12 }}
              onClick={clearQaHistory}
            >
              {vi ? "Xóa lịch sử" : "Clear history"}
            </button>
          </div>
          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
            {qaHistory.slice(0, 8).map((item) => (
              <button
                key={item.id}
                type="button"
                className="jewel-subtab"
                aria-pressed={result === item.result}
                style={{ fontSize: 12.5, padding: "5px 10px", maxWidth: 320, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                onClick={() => {
                  setQuestion(item.question);
                  setResult(item.result);
                }}
                title={item.question}
              >
                <span className="muted" style={{ marginRight: 6 }}>{item.createdAt}</span>
                {item.question}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Inspection Dossier Results */}
      {result && (
        <div className="inspector-dossier" aria-live="polite">
          <div className="dossier-header">
            <div className="dossier-status">
              <span className={`status-pill ${result.grounded ? "grounded" : "ungrounded"}`}>
                <Icon name={result.grounded ? "check" : "audit"} size={13} />
                {result.grounded
                  ? (vi ? "CÓ DẪN CHỨNG MÃ NGUỒN" : "SOURCE EVIDENCE AVAILABLE")
                  : (vi ? "CẦN KIỂM TRA / AI CHƯA KHẢ DỤNG" : "REVIEW REQUIRED / AI UNAVAILABLE")}
              </span>
              {result.evidence.length > 0 && (
                <span className="evidence-count">
                  {result.evidence.length} {vi ? "bằng chứng đối chiếu" : "cited evidences"}
                </span>
              )}
            </div>
            {repo.snapshot && (
              <span className="dossier-sha">
                <Icon name="commit" size={12} />
                <code>{repo.snapshot.commit_sha.slice(0, 8)}</code>
              </span>
            )}
          </div>

          <div className="dossier-content">
            <h3 className="dossier-heading">
              {vi ? "Kết quả Giám định Kỹ thuật:" : "Technical Inspection Findings:"}
            </h3>
            <div className="dossier-answer">{result.answer}</div>
          </div>

          {result.warnings && result.warnings.length > 0 && (
            <div className="dossier-warnings">
              {result.warnings.map((w, i) => (
                <p className="notice caution" key={i}>
                  {w}
                </p>
              ))}
            </div>
          )}

          {/* Evidence Citations Table / Grid */}
          {result.evidence.length > 0 && (
            <div className="dossier-evidences">
              <h4>{vi ? "Hồ sơ Bằng chứng Đối chiếu (Citing Evidences):" : "Verified Code Evidences:"}</h4>
              <CardGrid className="evidence-grid">
                {result.evidence.map((e, i) => (
                  <div key={i} className="evidence-card">
                    <div className="evidence-card-head">
                      <span className="evidence-index">[E{i + 1}]</span>
                      <strong className="evidence-path">{e.path}</strong>
                      <span className="evidence-score" title={t.scoreLabel}>
                        {e.score.toFixed(3)}
                      </span>
                    </div>

                    <div className="evidence-meta">
                      <span className="evidence-lines">
                        {vi ? "Dòng" : "Lines"} L{e.line_start}–L{e.line_end}
                      </span>
                      {e.symbol_name && (
                        <span className="evidence-symbol">
                          <code>{e.symbol_name}</code>
                        </span>
                      )}
                    </div>

                    <div className="evidence-actions">
                      {onOpen && (
                        <button
                          type="button"
                          className="quiet small"
                          onClick={() =>
                            onOpen({
                              path: e.path,
                              commit_sha: e.commit_sha,
                              line_start: e.line_start,
                              line_end: e.line_end,
                            })
                          }
                          title={vi ? "Mở trong trình duyệt tệp" : "Open in File Reader"}
                        >
                          <Icon name="file" size={13} />
                          {vi ? "Mở & chỉnh sửa tại dòng" : "Inspect & edit lines"}
                        </button>
                      )}
                      <a
                        className="quiet small external-link"
                        href={sourceUrl(repo, e.commit_sha, e.path, e.line_start, e.line_end)}
                        target="_blank"
                        rel="noreferrer"
                        title={vi ? "Xem trên GitHub" : "View on GitHub"}
                      >
                        <Icon name="github" size={13} />
                        GitHub
                      </a>
                    </div>
                  </div>
                ))}
              </CardGrid>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export const CodeInspector = Ask;

export function Timeline({ repo }: { repo: Repo }) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [branch, setBranch] = useState("");
  const [branches, setBranches] = useState<string[]>([]);
  const [syncing, setSyncing] = useState(false);
  const [syncErr, setSyncErr] = useState("");
  const [expandedDiff, setExpandedDiff] = useState<string | null>(null);
  const read = useRead(useCallback(() => api.timeline(repo.id), [repo.id]));

  // Load available branches
  useEffect(() => {
    api.branches(repo.id)
      .then((r) => setBranches(r.branches || []))
      .catch(() => {});
  }, [repo.id]);

  async function switchBranch(ref: string) {
    if (syncing || !ref) return;
    setBranch(ref);
    setSyncing(true);
    setSyncErr("");
    try {
      const next = await api.sync(repo.id, ref);
      window.location.assign(`/repos/${repo.id}?job=${encodeURIComponent(next.id)}`);
    } catch (e) {
      setSyncErr(messageOf(e));
      setSyncing(false);
    }
  }

  return (
    <section className="panel">
      <h2>{t.timelineHeading}</h2>
      <p className="muted">{t.timelineSubhead}</p>

      {/* Branch selector */}
      {branches.length > 0 && (
        <div className="branch-select-wrap">
          <Icon name="branch" size={14} />
          <select
            value={branch}
            onChange={(e) => switchBranch(e.target.value)}
            disabled={syncing}
            aria-label={vi ? "Chọn nhánh" : "Select branch"}
          >
            <option value="">{vi ? "— Nhánh hiện tại —" : "— Current branch —"}</option>
            {branches.map((b) => (
              <option key={b} value={b}>{b}</option>
            ))}
          </select>
          {syncing && <span className="spinner" />}
          {syncErr && <span className="notice error" style={{ marginLeft: 8, fontSize: 12 }}>{syncErr}</span>}
        </div>
      )}

      <ReadView read={read}>
        {(rows) => {
          if (!rows.length) return <p className="notice">
            {/^(zip|folder|snippet):\/\//.test(repo.canonical_url)
              ? (vi ? "Nguồn tải lên chưa có lịch sử Git đã lập chỉ mục. Kết nối repository GitHub để xem commit và PR."
                : "The uploaded source has no indexed Git history. Connect its GitHub repository to view commits and pull requests.")
              : t.timelineEmpty}
          </p>;

          // Group commits by date
          const groups: { day: string; commits: typeof rows }[] = [];
          for (const c of rows) {
            const day = c.committed_at
              ? new Date(c.committed_at).toLocaleDateString(vi ? "vi-VN" : "en-US", { year: "numeric", month: "long", day: "numeric" })
              : (vi ? "Không rõ ngày" : "Unknown date");
            const last = groups[groups.length - 1];
            if (last?.day === day) last.commits.push(c);
            else groups.push({ day, commits: [c] });
          }

          return (
            <div className="github-timeline">
              {groups.map(({ day, commits }) => (
                <div key={day} className="timeline-day-group">
                  <div className="timeline-day-label">
                    <Icon name="clock" size={13} />
                    {day} · <span style={{ opacity: 0.6 }}>{commits.length} commit{commits.length > 1 ? "s" : ""}</span>
                  </div>
                  <div className="timeline-commits">
                    {commits.map((commit) => {
                      const isExpanded = expandedDiff === commit.sha;
                      const color = avatarColor(commit.author_name);
                      const ghUrl = `${repo.canonical_url}/commit/${commit.sha}`;
                      return (
                        <div key={commit.sha} className={`timeline-commit-row${isExpanded ? " expanded" : ""}`}>
                          <div
                            className="timeline-avatar"
                            style={{ background: color }}
                            title={commit.author_name}
                          >
                            {avatarInitials(commit.author_name)}
                          </div>
                          <div className="timeline-commit-body">
                            <div className="timeline-commit-main">
                              <span className="timeline-commit-msg" title={commit.message}>
                                {commit.message.length > 80 ? commit.message.slice(0, 77) + "…" : commit.message}
                              </span>
                              <div className="timeline-commit-meta">
                                <strong>{commit.author_name}</strong>
                                {commit.committed_at && (
                                  <span className="timeline-commit-time">
                                    · {new Date(commit.committed_at).toLocaleTimeString(vi ? "vi-VN" : "en-US", { hour: "2-digit", minute: "2-digit" })}
                                  </span>
                                )}
                                {commit.additions != null && (
                                  <span className="timeline-stat-add">+{commit.additions}</span>
                                )}
                                {commit.deletions != null && (
                                  <span className="timeline-stat-del">−{commit.deletions}</span>
                                )}
                              </div>
                            </div>
                            <div className="timeline-commit-actions">
                              <code className="timeline-sha">{commit.short_sha}</code>
                              <a
                                className="quiet small external-link"
                                href={ghUrl}
                                target="_blank"
                                rel="noreferrer"
                                title={vi ? "Xem trên GitHub" : "View on GitHub"}
                              >
                                <Icon name="github" size={13} />
                              </a>
                              <button
                                type="button"
                                className={`timeline-diff-btn quiet small${isExpanded ? " active" : ""}`}
                                onClick={() => setExpandedDiff(isExpanded ? null : commit.sha)}
                                title={vi ? "Xem diff" : "View diff"}
                              >
                                <Icon name="audit" size={13} />
                                {isExpanded ? (vi ? "Đóng" : "Close") : "Diff"}
                              </button>
                            </div>
                          </div>
                          {isExpanded && (
                            <div className="timeline-diff-panel">
                              <p className="muted" style={{ fontSize: 13, padding: "10px 14px" }}>
                                {vi
                                  ? <>Xem diff đầy đủ trên <a href={ghUrl} target="_blank" rel="noreferrer">GitHub →</a></>
                                  : <>View full diff on <a href={ghUrl} target="_blank" rel="noreferrer">GitHub →</a></>
                                }
                              </p>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          );
        }}
      </ReadView>
    </section>
  );
}

// ─── Contributors ─────────────────────────────────────────────────────────────
export function Contributors({ repo }: { repo: Repo }) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const read = useRead(useCallback(() => api.contributors(repo.id), [repo.id]));

  return (
    <section className="panel contributors-section">
      <h2>{vi ? "Người trước đã làm gì" : "Contributor History"}</h2>
      <p className="muted">
        {vi
          ? "Tóm tắt đóng góp theo từng tác giả trong lịch sử commit."
          : "Per-author contribution summary from commit history."}
      </p>
      <ReadView read={read}>
        {(contribs: Contributor[]) => {
          if (!contribs.length)
            return <p className="notice">{vi ? "Chưa có dữ liệu tác giả." : "No contributor data yet."}</p>;
          return (
            <div className="contributors-grid">
              {contribs.map((c) => (
                <div key={c.name} className="contributor-card">
                  <div
                    className="contributor-avatar"
                    style={{ background: avatarColor(c.name) }}
                  >
                    {avatarInitials(c.name)}
                  </div>
                  <div className="contributor-info">
                    <strong className="contributor-name">{c.name}</strong>
                    <div className="contributor-stats">
                      <span className="contributor-commits">
                        🔖 {c.commits} commit{c.commits !== 1 ? "s" : ""}
                      </span>
                      <span className="timeline-stat-add">+{c.additions ?? 0}</span>
                      <span className="timeline-stat-del">−{c.deletions ?? 0}</span>
                    </div>
                    {c.first_commit && (
                      <div className="contributor-dates">
                        <small>
                          {vi ? "Lần đầu: " : "First: "}
                          {new Date(c.first_commit).toLocaleDateString(vi ? "vi-VN" : "en-US")}
                          {c.last_commit && c.last_commit !== c.first_commit && (
                            <> · {vi ? "Gần nhất: " : "Last: "}{new Date(c.last_commit).toLocaleDateString(vi ? "vi-VN" : "en-US")}</>
                          )}
                        </small>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          );
        }}
      </ReadView>
    </section>
  );
}

export function Findings({ repo, onOpen }: { repo: Repo; onOpen: (location: SourceLocation) => void }) {
  const { t, locale } = useI18n();
  const read = useRead(useCallback(() => api.findings(repo.id, repo.snapshot?.commit_sha), [repo.id,repo.snapshot?.commit_sha]));
  const order = { high: 0, medium: 1, info: 2 };
  const [severity, setSeverity] = useState("all");
  const [filter, setFilter] = useState("");
  const [driftData, setDriftData] = useState<DocsDriftPack | null>(null);
  const [covData, setCovData] = useState<CoveragePack | null>(null);
  const [diagBusy, setDiagBusy] = useState<"drift" | "coverage" | null>(null);
  const [diagErr, setDiagErr] = useState("");
  const vi = locale === "vi";
  const advice: Record<string,string> = {
    large_file: vi ? "Xem trách nhiệm của tệp và chia theo chức năng nếu hợp lý; thêm test trước khi tách." : "Review responsibilities and split by cohesion if appropriate; add tests first.",
    large_symbol: vi ? "Xác định các bước độc lập, tách hàm nhỏ và kiểm tra hành vi." : "Identify independent steps, extract smaller functions and verify behavior.",
    high_out_coupling: vi ? "Kiểm tra ranh giới module và giảm các phụ thuộc không cần thiết." : "Review module boundaries and unnecessary dependencies.",
    dependency_cycle: vi ? "Xem đường dẫn vòng lặp, cân nhắc tách interface hoặc đảo chiều phụ thuộc." : "Inspect the cycle; consider extracting an interface or inverting a dependency."
  };

  async function runDiag(kind: "drift" | "coverage") {
    setDiagBusy(kind);
    setDiagErr("");
    try {
      if (kind === "drift") {
        setDriftData(await api.docsDrift(repo.id, locale, repo.snapshot?.commit_sha));
      } else {
        setCovData(await api.coverage(repo.id, locale, repo.snapshot?.commit_sha));
      }
    } catch (e) {
      setDiagErr(messageOf(e, locale));
    } finally {
      setDiagBusy(null);
    }
  }

  return (
    <section className="panel" style={{ display: "grid", gap: 14 }}>
      <div>
        <h2 style={{ margin: "0 0 4px" }}>{t.findingsHeading}</h2>
        <p className="muted" style={{ margin: 0 }}>{t.findingsSubhead}</p>
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        <button type="button" className="quiet" disabled={diagBusy === "drift"} onClick={() => void runDiag("drift")}>
          {diagBusy === "drift"
            ? (vi ? "Đang đối chiếu README vs Code…" : "Checking docs drift…")
            : (vi ? "Đối chiếu Tài liệu vs Mã nguồn (Docs Drift)" : "Check Docs vs Code Drift")}
        </button>
        <button type="button" className="quiet" disabled={diagBusy === "coverage"} onClick={() => void runDiag("coverage")}>
          {diagBusy === "coverage"
            ? (vi ? "Đang tải độ phủ quét…" : "Loading scan coverage…")
            : (vi ? "Xem Báo cáo Độ phủ Quét" : "View Scan Coverage Report")}
        </button>
      </div>

      {diagErr && <p className="notice error" role="alert" style={{ margin: 0 }}>{diagErr}</p>}

      {driftData && (
        <div className="notice" style={{ margin: 0, display: "grid", gap: 6 }}>
          <strong>
            {vi ? "Kết quả đối chiếu Tài liệu vs Mã nguồn:" : "Docs vs Code Drift:"}{" "}
            {driftData.consistency_score}% ({driftData.counts.drifts} {vi ? "điểm lệch" : "drifts"})
          </strong>
          {driftData.notice && <small className="muted">{driftData.notice}</small>}
          {driftData.drifts.length > 0 && (
            <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 4, fontSize: 13.5 }}>
              {driftData.drifts.slice(0, 8).map((d) => (
                <li key={d.id}>
                  <strong>[{d.severity.toUpperCase()}] {d.claim}</strong> — {d.detail}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

      {covData && (
        <div className="notice" style={{ margin: 0, display: "grid", gap: 6 }}>
          <strong>
            {vi ? "Báo cáo Độ phủ Quét:" : "Scan Coverage Report:"}{" "}
            {covData.files_read}/{covData.files_total} {vi ? "tệp đã đọc" : "files read"} · {covData.routes.total} {vi ? "tuyến" : "routes"}
          </strong>
          <small className="muted">
            {vi ? "Import nội bộ đã phân giải:" : "Resolved local imports:"} {covData.imports.local_resolved}/{covData.imports.local_total} ·{" "}
            {covData.languages.map((l) => `${l.language}: ${l.files} (${l.ast_mode})`).join(" · ")}
          </small>
        </div>
      )}

      <p className="notice" style={{ margin: 0 }}>{vi ? "Đây là dấu hiệu phân tích tĩnh, không phải kết luận chắc chắn về lỗi." : "These are static-analysis signals, not confirmed defects."}</p>
      <div className="graph-tools"><label>{vi?"Mức độ":"Severity"} <select value={severity} onChange={e=>setSeverity(e.target.value)}><option value="all">{vi?"Tất cả":"All"}</option><option value="high">{vi?"Cao":"High"}</option><option value="medium">{vi?"Vừa":"Medium"}</option><option value="info">{vi?"Thông tin":"Info"}</option></select></label><input type="search" aria-label={vi?"Tìm dấu hiệu":"Search findings"} placeholder={vi?"Tìm theo tệp hoặc tên":"Filter by file or title"} value={filter} onChange={e=>setFilter(e.target.value)}/></div>
      <ReadView read={read}>
        {(rows) =>
          rows.some(f=>(severity==="all"||f.severity===severity)&&`${f.title} ${f.evidence_path||""}`.toLowerCase().includes(filter.toLowerCase())) ? (
            <ul className="findings">
              {[...rows]
                .filter(f=>(severity==="all"||f.severity===severity)&&`${f.title} ${f.evidence_path||""}`.toLowerCase().includes(filter.toLowerCase()))
                .sort((a, b) => order[a.severity] - order[b.severity])
                .map((f) => (
                  <li key={f.id}>
                    <span className="depth" data-depth={3 - order[f.severity]}>
                      <span aria-hidden="true">
                        <i />
                        <i />
                        <i />
                      </span>
                      {(t.status as Record<string, string>)[f.severity] || f.severity}
                    </span>
                    <h3>{vi ? (({large_file:"Tệp lớn",large_symbol:"Hàm/lớp lớn",high_out_coupling:"Nhiều phụ thuộc",dependency_cycle:"Vòng phụ thuộc"} as Record<string,string>)[f.kind] || f.title) : f.title}</h3>
                    {vi && f.evidence_path && <code>{f.evidence_path}</code>}
                    <p>{vi && f.kind === "large_file" ? `Tệp có ${f.meta.line_count} dòng. Kích thước không tự chứng minh thiết kế kém.` : vi && f.kind === "large_symbol" ? `Ký hiệu ${f.meta.symbol} có ${f.meta.lines} dòng.` : vi && f.kind === "high_out_coupling" ? `Có ${f.meta.out_degree} phụ thuộc đi (ngưỡng ${f.meta.threshold}).` : f.description}</p>
                    {advice[f.kind] && <p className="finding-advice"><strong>{vi?"Hướng xử lý: ":"Suggested review: "}</strong>{advice[f.kind]}</p>}
                    {f.excerpt?.length > 0 && (
                      <pre className="snippet">
                        {f.excerpt
                          .map((line, i) => String((f.line_start || 1) + i).padStart(3) + "  " + line)
                          .join("\n")}
                      </pre>
                    )}
                    {f.evidence_path && (
                      <button
                        className="quiet small"
                        onClick={() =>
                          onOpen({
                            path: f.evidence_path!,
                            commit_sha: f.commit_sha,
                            line_start: f.line_start,
                            line_end: f.line_end,
                          })
                        }
                      >
                        <Icon name="file" size={14} />
                        {locale === "vi" ? "Mở trong trình duyệt tệp" : "Open in file explorer"}
                      </button>
                    )}
                    {f.evidence_path && (
                      <a
                        className="finding-link"
                        href={sourceUrl(repo, f.commit_sha, f.evidence_path, f.line_start, f.line_end)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {f.evidence_path}
                        {f.line_start ? " · L" + f.line_start + "–L" + (f.line_end || f.line_start) : ""}
                      </a>
                    )}
                  </li>
                ))}
            </ul>
          ) : (
            <p className="notice">{t.findingsEmpty}</p>
          )
        }
      </ReadView>
    </section>
  );
}
