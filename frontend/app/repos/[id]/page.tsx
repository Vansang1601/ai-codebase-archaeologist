"use client";

import Link from "next/link";
import ArchitectureFigure from "../../components/ArchitectureFigure";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, type JobInfo, type SourceLocation, type Repo } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import { Findings, Overview, Timeline, Ask, Contributors, Graph } from "../../components/RepoPanels";
import Icon from "../../components/Icon";
import ReportExportModal from "../../components/ReportExportModal";
import FeatureEvidencePanel from "../../components/FeatureEvidencePanel";
import DiscoveryStudio from "../../components/DiscoveryStudio";
import { useChat } from "../../components/ChatProvider";
import { messageOf, Status } from "../../components/WorkspaceUI";


const ANALYSIS_STAGES = [
  { key: "cloning", en: "Clone & Fetch", vi: "Tải mã nguồn", tier: 0 },
  { key: "scanning", en: "Scan Tree", vi: "Quét cấu trúc cây", tier: 1 },
  { key: "parsing", en: "Parse AST", vi: "Phân tích cú pháp AST", tier: 2 },
  { key: "indexing", en: "Dependency Graph", vi: "Lập đồ thị phụ thuộc", tier: 3 },
  { key: "history_mapping", en: "Git History", vi: "Ánh xạ lịch sử Git", tier: 4 },
  { key: "findings", en: "Synthesize & Audit", vi: "Tổng hợp & Kiểm định", tier: 5 },
] as const;

function stageIndexFromPhase(phase?: string): number {
  if (!phase || phase === "queued" || phase === "claimed") return 0;
  const idx = ANALYSIS_STAGES.findIndex((s) => s.key === phase);
  if (idx >= 0) return idx;
  if (phase === "completed" || phase === "snapshot_reused") return 5;
  return 0;
}

function formatDuration(totalSeconds: number): string {
  const s = Math.max(0, Math.floor(totalSeconds));
  const mins = Math.floor(s / 60);
  const secs = s % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

function ongoing(status?: string) {
  return status === "queued" || status === "running";
}

function Workspace({ id }: { id: string }) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [repo, setRepo] = useState<Repo | null>(null);
  const [job, setJob] = useState<JobInfo | null>(null);
  const [tab, setTab] = useState("overview");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [fromLibrary, setFromLibrary] = useState(false);
  const chat = useChat();
  const { setOpen: setChatOpen, setWorkspace, pending, setPending } = chat;
  const [location, setLocation] = useState<SourceLocation | null>(null);
  const [cited, setCited] = useState<SourceLocation[]>([]);
  const [editedFiles, setEditedFiles] = useState<Record<string, string>>({});

  useEffect(() => {
    try {
      const raw = localStorage.getItem(`arch_edits_${id}`);
      if (raw) setEditedFiles(JSON.parse(raw));
    } catch { }
  }, [id]);

  const handleApplyEdit = useCallback((path: string, content: string) => {
    setEditedFiles((prev) => {
      const next = { ...prev, [path]: content };
      try {
        localStorage.setItem(`arch_edits_${id}`, JSON.stringify(next));
      } catch { }
      return next;
    });
  }, [id]);
  const openSource = useCallback((source: SourceLocation) => {
    setLocation(source);
    setTab("overview");
    setChatOpen(false);
  }, [setChatOpen]);

  // Share this page's repository with the site-wide chat so citations open here.
  useEffect(() => {
    if (!repo?.snapshot) return;
    setWorkspace({ repo, onOpenSource: openSource, onCitations: setCited });
    return () => setWorkspace(null);
  }, [repo, openSource, setWorkspace]);

  // A citation opened from the chat on another page lands here already selected.
  useEffect(() => {
    if (!pending || pending.repoId !== id || !repo?.snapshot) return;
    setLocation(pending.source);
    setCited(pending.cited);
    setTab("overview");
    setPending(null);
  }, [pending, id, repo, setPending]);
  const [revision, setRevision] = useState(0);
  const [sending, setSending] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [showCancelModal, setShowCancelModal] = useState(false);
  const [cancelBusy, setCancelBusy] = useState(false);
  const [reportOpen, setReportOpen] = useState(false);
  const [error, setError] = useState("");
  const [liveElapsed, setLiveElapsed] = useState(0);

  const activeJobId = job?.id;
  const activeJobStatus = job?.status;
  const activeJobElapsed = job?.elapsed_seconds ?? 0;

  // Đồng bộ đồng hồ thực tế theo giây khi tiến trình đang chạy hoặc chờ
  useEffect(() => {
    if (!activeJobId) {
      setLiveElapsed(0);
      return;
    }
    setLiveElapsed(activeJobElapsed);
    if (!ongoing(activeJobStatus)) return;
    const anchor = Date.now();
    const timer = setInterval(() => {
      setLiveElapsed(activeJobElapsed + Math.floor((Date.now() - anchor) / 1000));
    }, 1000);
    return () => clearInterval(timer);
  }, [activeJobId, activeJobStatus, activeJobElapsed]);

  const HistoryAndAuthors = ({ repo: r }: { repo: Repo }) => (
    <div style={{ display: "grid", gap: 20 }}>
      <Timeline repo={r} />
      <Contributors repo={r} />
    </div>
  );

  const tabDefs = [
    { label: vi ? "Tổng quan & Mã nguồn" : "Overview & Source", id: "overview", Component: Overview, icon: "overview" },
    { label: vi ? "Bản đồ Chức năng" : "Feature Journey", id: "features", Component: FeatureEvidencePanel, icon: "inspect" },
    { label: vi ? "Phụ thuộc & Đồ thị" : "Dependencies", id: "dependencies", Component: Graph, icon: "graph" },
    { label: vi ? "Lịch sử & Tác giả" : "History & Authors", id: "timeline", Component: HistoryAndAuthors, icon: "clock" },
    { label: vi ? "Nghiên cứu & Cải tiến" : "Change Lab & Quality", id: "discovery", Component: DiscoveryStudio, icon: "audit" },
    { label: vi ? "Phân tích AI" : "AI Inspector", id: "ask", Component: Ask, icon: "inspect" },
  ] as const;

  useEffect(() => {
    let current = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const params = new URLSearchParams(window.location.search);
    setFromLibrary(params.get("from") === "library");
    let jobId = params.get("job");

    async function refresh() {
      try {
        const data = await api.repo(id);
        if (!current) return;
        setRepo(data);
        const active = jobId ? await api.job(jobId) : data.active_job;
        if (!jobId && active) jobId = active.id;
        if (!current) return;
        if (active && active.repository_id !== id) jobId = null;
        const related = active?.repository_id === id ? active : null;
        setJob(related);
        setError("");
        if (ongoing(data.status) || ongoing(related?.status)) {
          timer = setTimeout(refresh, 1800);
        }
      } catch (err) {
        if (current) setError(messageOf(err, locale));
      }
    }
    void refresh();
    return () => {
      current = false;
      clearTimeout(timer);
    };
  }, [id, revision, locale]);

  async function sync() {
    if (sending) return;
    setSending(true);
    setError("");
    try {
      const next = await api.sync(id);
      const url = new URL(window.location.href);
      url.searchParams.set("job", next.id);
      window.history.replaceState(window.history.state, "", url);
      setJob(next);
      setRevision((v) => v + 1);
    } catch (err) {
      setError(messageOf(err, locale));
    } finally {
      setSending(false);
    }
  }

  // Luồng SSE cập nhật tiến độ realtime khi job đang chạy hoặc đang chờ
  useEffect(() => {
    if (!job?.id || !ongoing(job.status)) return;
    const base = process.env.NEXT_PUBLIC_API_BASE_URL ?? "";
    const es = new EventSource(`${base}/api/jobs/${encodeURIComponent(job.id)}/stream`);
    es.addEventListener("progress", (ev) => {
      try {
        const next = JSON.parse((ev as MessageEvent).data) as JobInfo;
        setJob(next);
        if (!ongoing(next.status)) {
          es.close();
          setRevision((v) => v + 1);
        }
      } catch { }
    });
    es.onerror = () => {
      es.close();
    };
    return () => es.close();
  }, [job?.id, job?.status]);

  async function handleCancelChoice(mode: "keep" | "abort") {
    if (!job) return;
    setCancelBusy(true);
    try {
      const next = await api.cancelJob(job.id, mode);
      setJob(next);
      setShowCancelModal(false);
      setRevision((v) => v + 1);
    } catch (err) {
      setError(messageOf(err, locale));
    } finally {
      setCancelBusy(false);
    }
  }

  async function handleResume() {
    setSending(true);
    try {
      const next = await api.resumeRepo(id);
      setJob(next);
      setRevision((v) => v + 1);
    } catch (err) {
      setError(messageOf(err, locale));
    } finally {
      setSending(false);
    }
  }

  async function handleDeleteRepo() {
    if (!confirm(vi ? `Bạn có chắc muốn xóa kho "${repo?.owner}/${repo?.name}" và toàn bộ dữ liệu phân tích?` : `Are you sure you want to delete "${repo?.owner}/${repo?.name}" and all indexed analysis?`)) {
      return;
    }
    setDeleting(true);
    try {
      await api.deleteRepo(id);
      window.location.assign("/library");
    } catch (err) {
      setError(messageOf(err, locale));
      setDeleting(false);
    }
  }

  const errorBox = error && (
    <div className="notice error" role="alert">
      {error}{" "}
      <button className="text-action" onClick={() => setRevision((v) => v + 1)}>
        {vi ? "Thử lại" : "Retry"}
      </button>
    </div>
  );

  const backLink = (
    <Link className="crumb" href={fromLibrary ? "/library" : "/#analyze"}>
      <Icon name="back" size={15} />{fromLibrary ? t.navLibrary : t.navHome}
    </Link>
  );

  if (!repo) {
    return (
      <section className="wrap workspace">
        {backLink}
        {errorBox || <p className="notice" role="status">{t.connecting}</p>}
      </section>
    );
  }

  const ActivePanel = tabDefs.find(def => def.id === tab)?.Component || Overview;
  const busy = sending || ongoing(job?.status) || ongoing(repo.status);
  const phaseLabel = job ? (t.phases as Record<string, string>)[job.phase] || job.phase : "";

  // File progress pill & analysis telemetry
  const filesProcessed = job?.files_processed;
  const filesTotal = job?.files_total;
  const activeStageIdx = stageIndexFromPhase(job?.phase);
  const elapsedLabel = formatDuration(liveElapsed);
  const etaLabel = !job
    ? ""
    : job.status === "queued" && job.estimated_wait_seconds != null
      ? `~${formatDuration(job.estimated_wait_seconds)}`
      : job.status === "running" && job.progress >= 8 && job.progress < 100 && liveElapsed >= 1
        ? `~${formatDuration(Math.max(1, Math.round((liveElapsed * (100 - job.progress)) / job.progress)))}`
        : job.status === "running"
          ? (vi ? "Đang đo tốc độ..." : "Estimating...")
          : "";

  return (
    <div className="wrap workspace">
      {backLink}
      <div className="workspace-banner">
        <div className="repo-head">
          <div>
            <span className="owner"><Icon name="repository" size={17} />{repo.owner} /</span>
            <h1>{repo.name}</h1>
          </div>
          <div className="repo-actions">
            {ongoing(job?.status) && job ? (
              <button
                type="button"
                className="quiet"
                style={{ color: "var(--warning)", borderColor: "var(--warning)" }}
                onClick={() => setShowCancelModal(true)}
              >
                {vi ? "Dừng phân tích" : "Stop analysis"}
              </button>
            ) : (job?.status === "cancelled" || repo.status === "partial" || repo.status === "cancelled" || repo.status === "failed") ? (
              <button type="button" className="primary" disabled={sending} onClick={handleResume}>
                {vi ? "Tiếp tục phân tích" : "Resume analysis"}
              </button>
            ) : null}
            <button className="quiet" disabled={busy} onClick={sync} title={vi ? "Đồng bộ lại" : "Resync"}>
              <Icon name="refresh" size={15} />{busy ? t.btnResyncing : t.btnResync}
            </button>
            {/* Export report modal (DOCX, PDF, MD + A4 preview) */}
            {repo.snapshot && (
              <button
                type="button"
                className="quiet export-docx-btn"
                onClick={() => setReportOpen(true)}
                title={vi ? "Xuất báo cáo & Xem trước A4" : "Export report & A4 preview"}
              >
                <Icon name="file" size={15} /> {vi ? "Xuất báo cáo" : "Export report"}
              </button>
            )}
            <ReportExportModal repoId={id} open={reportOpen} onClose={() => setReportOpen(false)} />
            <button className="quiet danger-link" disabled={deleting || busy} onClick={handleDeleteRepo} title={vi ? "Xóa kho" : "Delete repository"}>
              {deleting ? <span className="spinner" /> : (vi ? "Xóa kho" : "Delete")}
            </button>
          </div>
        </div>

        <div className="repo-meta">
          <Status value={ongoing(job?.status) ? job!.status : repo.status} />
          {repo.snapshot && <code>SHA {repo.snapshot.commit_sha.slice(0, 12)}</code>}
        </div>
      </div>
      {errorBox}

      {job && (ongoing(job.status) || job.status === "failed" || job.status === "cancelled") && (
        <div className="job-section">
          <ArchitectureFigure locale={locale} />
          <div className="job" role="status">
            <div className="job-header-row">
              <div>
                <div className="job-eyebrow">
                  <span className={`job-status-dot${ongoing(job.status) ? " active" : ""}`} aria-hidden="true" />
                  <span>
                    {vi
                      ? `Tầng ${String(activeStageIdx + 1).padStart(2, "0")}/06 · ${ANALYSIS_STAGES[activeStageIdx]?.vi || phaseLabel}`
                      : `Layer ${String(activeStageIdx + 1).padStart(2, "0")}/06 · ${ANALYSIS_STAGES[activeStageIdx]?.en || phaseLabel}`}
                  </span>
                </div>
                <strong className="job-main-title">
                  {job.status === "queued" && job.queue_position
                    ? (vi ? `Đang chờ hàng đợi #${job.queue_position} (~${job.estimated_wait_seconds ?? 25}s)` : `Queued #${job.queue_position}`)
                    : job.status === "cancelled"
                      ? (vi ? "Đã dừng phân tích" : "Analysis stopped")
                      : phaseLabel}
                </strong>
              </div>
              <div className="job-metrics-pills">
                <span className="job-metric-chip">
                  <Icon name="clock" size={13} />
                  {vi ? "Thời gian chạy:" : "Elapsed:"} <strong>{elapsedLabel}</strong>
                </span>
                {etaLabel && (
                  <span className="job-metric-chip">
                    {vi ? "Còn lại:" : "Est. left:"} <strong>{etaLabel}</strong>
                  </span>
                )}
                {filesTotal && filesTotal > 0 ? (
                  <span className="job-metric-chip">
                    <strong>{filesProcessed ?? 0}/{filesTotal}</strong> {vi ? "tệp" : "files"}
                  </span>
                ) : null}
                <span className="job-metric-chip accent">
                  <strong>{job.progress}%</strong>
                </span>
              </div>
            </div>

            <div className={`job-progress-track${ongoing(job.status) ? " is-running" : ""}`} role="progressbar" aria-valuenow={job.progress} aria-valuemin={0} aria-valuemax={100} aria-label={vi ? "Tiến độ phân tích" : "Indexing progress"}>
              <div className="job-progress-fill" style={{ width: `${Math.min(100, Math.max(0, job.progress))}%` }} />
            </div>

            <div className="job-stages-grid">
              {ANALYSIS_STAGES.map((st, idx) => {
                const isDone = job.status === "completed" || idx < activeStageIdx;
                const isActive = ongoing(job.status) && idx === activeStageIdx;
                return (
                  <div key={st.key} className={`job-stage-step${isActive ? " active" : ""}${isDone ? " done" : ""}`}>
                    <span className="job-stage-index">{isDone ? "✓" : String(idx + 1).padStart(2, "0")}</span>
                    <span className="job-stage-name">{vi ? st.vi : st.en}</span>
                  </div>
                );
              })}
            </div>

            {job.current_file && (
              <div className="job-current-file">
                <span>{vi ? "Đang xử lý tệp:" : "Processing:"}</span>
                <code>{job.current_file}</code>
              </div>
            )}

            {job.logs && job.logs.length > 0 && (
              <pre className="job-logs-box">{job.logs.slice(-6).join("\n")}</pre>
            )}
            {job.error && <p className="notice error">{job.error}</p>}
          </div>
        </div>
      )}

      {showCancelModal && job && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label={vi ? "Xác nhận dừng phân tích" : "Confirm stop analysis"}>
          <div className="modal-card">
            <h3>{vi ? "Bạn có chắc chắn muốn dừng?" : "Are you sure you want to stop?"}</h3>
            <p className="muted" style={{ marginTop: 6 }}>
              {vi ? "Chọn cách xử lý cho dự án đang phân tích:" : "Choose how to handle the active analysis:"}
            </p>
            <div className="modal-actions-col">
              <button type="button" className="primary" disabled={cancelBusy} onClick={() => void handleCancelChoice("keep")}>
                {vi ? "Dừng và giữ kết quả đã có (đánh dấu chưa hoàn tất)" : "Stop and keep partial results"}
              </button>
              <button
                type="button"
                className="quiet"
                style={{ color: "var(--error)", borderColor: "var(--error)" }}
                disabled={cancelBusy}
                onClick={() => void handleCancelChoice("abort")}
              >
                {vi ? "Dừng và hủy toàn bộ" : "Stop and abort completely"}
              </button>
              <button type="button" className="text-action" onClick={() => setShowCancelModal(false)}>
                {vi ? "Quay lại" : "Cancel"}
              </button>
            </div>
          </div>
        </div>
      )}

      {job?.phase === "snapshot_reused" && <p className="notice" role="status">{vi ? "Commit này đã được phân tích. Đang hiển thị kết quả đã lưu." : "This commit has already been indexed. Showing its saved results."}</p>}
      {repo.snapshot ? (
        <div className={`arc-workspace-layout${sidebarCollapsed ? " is-collapsed" : ""}`}>
          <aside className="arc-sidebar" aria-label={vi ? "Điều hướng dự án" : "Project navigation"}>
            <div className="arc-sidebar-head">
              {!sidebarCollapsed && <span className="arc-sidebar-kicker">{vi ? "KHÁM PHÁ DỰ ÁN" : "WORKSPACE"}</span>}
              <button
                type="button"
                className="arc-sidebar-toggle"
                onClick={() => setSidebarCollapsed(v => !v)}
                title={vi ? "Thu gọn / mở rộng thanh bên" : "Collapse / expand sidebar"}
                aria-expanded={!sidebarCollapsed}
              >
                {sidebarCollapsed ? "»" : "«"}
              </button>
            </div>
            <nav aria-label={vi ? "Các mục phân tích" : "Analysis sections"} className="arc-sidebar-nav">
              {tabDefs.map(def => (
                <button
                  key={def.id}
                  className="arc-sidebar-link"
                  aria-current={def.id === tab ? "page" : undefined}
                  onClick={() => setTab(def.id)}
                  title={def.label}
                >
                  <Icon name={def.icon} size={17} />
                  {!sidebarCollapsed && <span>{def.label}</span>}
                </button>
              ))}
            </nav>
          </aside>
          <div className="arc-workspace-main">
            <div hidden={tab !== "ask"}><Ask key={repo.snapshot.id} repo={repo} onOpen={openSource} /></div>
            {tab !== "ask" && <ActivePanel key={repo.snapshot.id} repo={repo} location={location} onOpen={openSource} cited={cited} editedFiles={editedFiles} onApplyEdit={handleApplyEdit} />}
          </div>
        </div>
      ) : (
        <div className="panel">
          <h2>{t.noSnapshotTitle}</h2>
          <p className="muted">{busy ? phaseLabel : t.noSnapshotDesc}</p>
        </div>
      )}
    </div>
  );
}

export default function RepoPage() {
  const { id } = useParams<{ id: string }>();
  return <Workspace key={id} id={id} />;
}
