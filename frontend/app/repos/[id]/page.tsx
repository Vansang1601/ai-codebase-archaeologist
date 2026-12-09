"use client";

import Link from "next/link";
import ArchitectureFigure from "../../components/ArchitectureFigure";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, saveRepoShareToken, type JobInfo, type Repo, type SourceLocation } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import { Ask, Contributors, Files, Graph, Timeline } from "../../components/RepoPanels";
import ProjectSummary from "../../components/ProjectSummary";
import Icon, { type IconName } from "../../components/Icon";
import ReportExportModal from "../../components/ReportExportModal";
import FeatureEvidencePanel from "../../components/FeatureEvidencePanel";
import DiscoveryStudio from "../../components/DiscoveryStudio";
import EssentialToolkitPanel from "../../components/EssentialToolkitPanel";
import { useChat } from "../../components/ChatProvider";
import { messageOf } from "../../components/WorkspaceUI";

type MainTab = "overview" | "toolkit" | "features" | "code" | "ai";
type CodeSubTab = "ide" | "graph" | "contributors" | "discovery";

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

function mapInitialTab(raw: string | null): { main: MainTab; sub: CodeSubTab; toolkitMode?: "onboarding" | "security" } {
  switch ((raw || "").toLowerCase()) {
    case "toolkit":
    case "onboarding":
      return { main: "toolkit", sub: "ide", toolkitMode: "onboarding" };
    case "security":
    case "secrets":
      return { main: "toolkit", sub: "ide", toolkitMode: "security" };
    case "features":
      return { main: "features", sub: "ide" };
    case "code":
    case "timeline":
      return { main: "code", sub: "ide" };
    case "dependencies":
    case "graph":
      return { main: "code", sub: "graph" };
    case "discovery":
      return { main: "code", sub: "discovery" };
    case "ai":
    case "ask":
      return { main: "ai", sub: "ide" };
    default:
      return { main: "overview", sub: "ide" };
  }
}

function Workspace({ id }: { id: string }) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [repo, setRepo] = useState<Repo | null>(null);
  const [job, setJob] = useState<JobInfo | null>(null);
  const [tab, setTab] = useState<MainTab>("overview");
  const [toolkitMode, setToolkitMode] = useState<"onboarding" | "security">("onboarding");
  const [codeSubtab, setCodeSubtab] = useState<CodeSubTab>("ide");
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const chat = useChat();
  const { setOpen: setChatOpen, setWorkspace, pending, setPending } = chat;
  const [location, setLocation] = useState<SourceLocation | null>(null);
  const [cited, setCited] = useState<SourceLocation[]>([]);
  const [editedFiles, setEditedFiles] = useState<Record<string, string>>({});
  const [zipBusy, setZipBusy] = useState(false);
  const [zipErr, setZipErr] = useState("");
  const [shareOpen, setShareOpen] = useState(false);
  const [shareBusy, setShareBusy] = useState(false);
  const [shareCopied, setShareCopied] = useState(false);

  useEffect(() => {
    try {
      const raw = localStorage.getItem(`arch_edits_${id}`);
      if (raw) setEditedFiles(JSON.parse(raw));
    } catch {}
  }, [id]);

  // Honor ?tab= and persist ?share= token on mount
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const shareTok = params.get("share");
    if (shareTok) {
      saveRepoShareToken(id, shareTok);
    }
    const mapped = mapInitialTab(params.get("tab"));
    setTab(mapped.main);
    setCodeSubtab(mapped.sub);
    if (mapped.toolkitMode) setToolkitMode(mapped.toolkitMode);
  }, [id]);

  const handleApplyEdit = useCallback(
    (path: string, content: string) => {
      setEditedFiles((prev) => {
        const next = { ...prev, [path]: content };
        try {
          localStorage.setItem(`arch_edits_${id}`, JSON.stringify(next));
        } catch {}
        return next;
      });
    },
    [id]
  );

  const openSource = useCallback(
    (source: SourceLocation) => {
      setLocation(source);
      setTab("code");
      setCodeSubtab("ide");
      setChatOpen(false);
      if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    },
    [setChatOpen]
  );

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
    setTab("code");
    setCodeSubtab("ide");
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

  const navItems: Array<{ id: MainTab; label: string; icon: IconName }> = [
    { id: "overview", label: vi ? "Tổng quan" : "Overview", icon: "overview" },
    { id: "toolkit", label: vi ? "Tiếp quản & Bảo mật" : "Onboarding & Security", icon: "shield" },
    { id: "features", label: vi ? "Chức năng & Luồng" : "Features & Flows", icon: "layers" },
    { id: "code", label: vi ? "Mã nguồn & lịch sử" : "Code & History", icon: "code" },
    { id: "ai", label: vi ? "Hỏi đáp & Giám định AI" : "AI Q&A Inspector", icon: "sparkles" },
  ];

  useEffect(() => {
    let current = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const params = new URLSearchParams(window.location.search);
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
      } catch {}
    });
    es.onerror = () => es.close();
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
    if (
      !confirm(
        vi
          ? `Bạn có chắc muốn xóa kho "${repo?.owner}/${repo?.name}" và toàn bộ dữ liệu phân tích?`
          : `Are you sure you want to delete "${repo?.owner}/${repo?.name}" and all indexed analysis?`
      )
    ) {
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

  async function handleDownloadZip() {
    if (!repo || zipBusy) return;
    setZipBusy(true);
    setZipErr("");
    try {
      await api.downloadEditedZip(repo.id, editedFiles, repo.name);
    } catch (e) {
      setZipErr(messageOf(e, locale));
    } finally {
      setZipBusy(false);
    }
  }

  async function handleEnableShare(rotate = false) {
    if (!repo || shareBusy) return;
    setShareBusy(true);
    try {
      const res = await api.enableShare(repo.id, rotate);
      setRepo((prev) => (prev ? { ...prev, share_enabled: res.share_enabled, share_token: res.share_token } : prev));
    } catch (e) {
      setError(messageOf(e, locale));
    } finally {
      setShareBusy(false);
    }
  }

  async function handleRevokeShare() {
    if (!repo || shareBusy) return;
    setShareBusy(true);
    try {
      await api.revokeShare(repo.id);
      setRepo((prev) => (prev ? { ...prev, share_enabled: false, share_token: null } : prev));
    } catch (e) {
      setError(messageOf(e, locale));
    } finally {
      setShareBusy(false);
    }
  }

  const shareUrl =
    repo?.share_token && typeof window !== "undefined"
      ? `${window.location.origin}/repos/${repo.id}?share=${encodeURIComponent(repo.share_token)}`
      : "";

  function copyShareLink() {
    if (!shareUrl) return;
    navigator.clipboard.writeText(shareUrl).catch(() => {});
    setShareCopied(true);
    setTimeout(() => setShareCopied(false), 2000);
  }

  const errorBox = error && (
    <div className="notice error" role="alert">
      {error}{" "}
      <button className="text-action" onClick={() => setRevision((v) => v + 1)}>
        {vi ? "Thử lại" : "Retry"}
      </button>
    </div>
  );

  if (!repo) {
    return (
      <section className="jewel-workspace-shell">
        <Link className="crumb" href="/library">
          <Icon name="back" size={15} />
          {t.navLibrary}
        </Link>
        {errorBox || (
          <p className="notice" role="status" style={{ marginTop: 14 }}>
            {t.connecting}
          </p>
        )}
      </section>
    );
  }

  const busy = sending || ongoing(job?.status) || ongoing(repo.status);
  const phaseLabel = job ? (t.phases as Record<string, string>)[job.phase] || job.phase : "";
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
          ? vi
            ? "Đang đo tốc độ..."
            : "Estimating..."
          : "";

  const activeNav = navItems.find((n) => n.id === tab) || navItems[0];
  const editedCount = Object.keys(editedFiles).length;
  const branchName = repo.snapshot?.branch || "main";
  const shortSha = repo.snapshot?.commit_sha ? repo.snapshot.commit_sha.slice(0, 7) : "—";
  const versionStatusLabel = ongoing(job?.status)
    ? vi
      ? "Đang quét..."
      : "Scanning..."
    : repo.status === "ready" || repo.status === "completed"
      ? vi
        ? "Đã lập chỉ mục"
        : "Indexed snapshot"
      : repo.status;

  return (
    <div className="jewel-workspace-shell">
      <div className={`jewel-ws-grid${sidebarCollapsed ? " is-collapsed" : ""}`}>
        {/* Left Fixed-Width Glass Sidebar (256px) — Image 2 */}
        <aside className="jewel-sidebar" aria-label={vi ? "Điều hướng dự án" : "Project navigation"}>
          <div>
            <div className="jewel-sb-head">
              {!sidebarCollapsed && (
                <span className="jewel-sb-kicker">{vi ? "KHÁM PHÁ DỰ ÁN" : "EXPLORE PROJECT"}</span>
              )}
              <button
                type="button"
                className="arc-sidebar-toggle"
                onClick={() => setSidebarCollapsed((v) => !v)}
                title={vi ? "Thu gọn / mở rộng thanh bên" : "Collapse / expand sidebar"}
                aria-expanded={!sidebarCollapsed}
              >
                {sidebarCollapsed ? "»" : "«"}
              </button>
            </div>

            <nav className="jewel-sb-nav" aria-label={vi ? "Các màn hình dự án" : "Workspace views"}>
              {navItems.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  className="jewel-sb-item"
                  aria-current={tab === item.id ? "page" : undefined}
                  onClick={() => setTab(item.id)}
                  title={item.label}
                >
                  <Icon name={item.icon} size={17} />
                  {!sidebarCollapsed && <span>{item.label}</span>}
                </button>
              ))}
            </nav>
          </div>

          {!sidebarCollapsed && (
            <div className="jewel-sb-version">
              <span className="jewel-sb-version-title">{vi ? "PHIÊN BẢN ĐANG XEM" : "ACTIVE SNAPSHOT"}</span>
              <span className="jewel-sb-version-repo" title={`${repo.owner}/${repo.name}`}>
                {repo.owner}/{repo.name}
              </span>
              <span className="jewel-sb-version-sha">
                {branchName} · {shortSha}
              </span>
              <span className="jewel-sb-version-status">
                <span className="jewel-dot" aria-hidden="true" />
                {versionStatusLabel}
              </span>
            </div>
          )}
        </aside>

        {/* Right Main Content Column */}
        <div style={{ minWidth: 0 }}>
          {/* Compact Breadcrumb & Actions Strip */}
          <div className="jewel-ws-topbar">
            <div className="jewel-breadcrumb">
              <Link href="/library" style={{ color: "var(--muted)", textDecoration: "none" }}>
                {vi ? "Dự án" : "Projects"}
              </Link>
              <span>›</span>
              <strong>{activeNav.label}</strong>
              <span>/</span>
              <span>{repo.display_name || repo.name}</span>
            </div>

            <div className="jewel-ws-actions">
              {repo.is_shared_view && (
                <span className="jewel-status-pill" title={vi ? "Link chia sẻ chỉ đọc" : "Read-only shared view"}>
                  <span className="jewel-dot" aria-hidden="true" />
                  {vi ? "Đang xem chung (Chỉ đọc)" : "Shared Read-only"}
                </span>
              )}

              {!repo.is_shared_view && ongoing(job?.status) && job ? (
                <button
                  type="button"
                  className="jewel-ghost-btn"
                  style={{ color: "var(--jewel-gold)", borderColor: "rgba(252, 211, 77, 0.45)" }}
                  onClick={() => setShowCancelModal(true)}
                >
                  {vi ? "Dừng phân tích" : "Stop analysis"}
                </button>
              ) : !repo.is_shared_view &&
                (job?.status === "cancelled" ||
                  repo.status === "partial" ||
                  repo.status === "cancelled" ||
                  repo.status === "failed") ? (
                <button type="button" className="jewel-cta-btn jewel-scan-cta" disabled={sending} onClick={handleResume}>
                  {vi ? "Tiếp tục phân tích" : "Resume analysis"}
                </button>
              ) : null}

              {!repo.is_shared_view && (
                <button type="button" className="jewel-ghost-btn" disabled={busy} onClick={sync}>
                  <Icon name="refresh" size={14} />
                  {busy ? t.btnResyncing : t.btnResync}
                </button>
              )}

              {repo.is_owner && (
                <button
                  type="button"
                  className="jewel-ghost-btn"
                  style={{ borderColor: repo.share_enabled ? "rgba(46, 229, 157, 0.55)" : undefined }}
                  onClick={() => setShareOpen(true)}
                  title={vi ? "Tạo link chia sẻ cho thành viên nhóm" : "Share project with team"}
                >
                  <Icon name="globe" size={14} />
                  {repo.share_enabled ? (vi ? "Đang chia sẻ" : "Shared") : vi ? "Chia sẻ nhóm" : "Share"}
                </button>
              )}

              {repo.snapshot && (
                <button
                  type="button"
                  className="jewel-ghost-btn"
                  onClick={() => setReportOpen(true)}
                  title={vi ? "Xuất báo cáo & Xem trước A4" : "Export report & A4 preview"}
                >
                  <Icon name="file" size={14} />
                  {vi ? "Xuất báo cáo" : "Export report"}
                </button>
              )}

              <ReportExportModal repoId={id} open={reportOpen} onClose={() => setReportOpen(false)} />

              {!repo.is_shared_view && (
                <button
                  type="button"
                  className="jewel-ghost-btn"
                  style={{ color: "#FDA4AF" }}
                  disabled={deleting || busy}
                  onClick={handleDeleteRepo}
                >
                  {deleting ? <span className="spinner" /> : vi ? "Xóa kho" : "Delete"}
                </button>
              )}
            </div>
          </div>

          {errorBox}

          {/* Live Worker Analysis Progress Panel */}
          {job && (ongoing(job.status) || job.status === "failed" || job.status === "cancelled") && (
            <div className="job-section" style={{ marginBottom: 18 }}>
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
                        ? vi
                          ? `Đang chờ hàng đợi #${job.queue_position} (~${job.estimated_wait_seconds ?? 25}s)`
                          : `Queued #${job.queue_position}`
                        : job.status === "cancelled"
                          ? vi
                            ? "Đã dừng phân tích"
                            : "Analysis stopped"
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
                        <strong>
                          {filesProcessed ?? 0}/{filesTotal}
                        </strong>{" "}
                        {vi ? "tệp" : "files"}
                      </span>
                    ) : null}
                    <span className="job-metric-chip accent">
                      <strong>{job.progress}%</strong>
                    </span>
                  </div>
                </div>

                <div
                  className={`job-progress-track${ongoing(job.status) ? " is-running" : ""}`}
                  role="progressbar"
                  aria-valuenow={job.progress}
                  aria-valuemin={0}
                  aria-valuemax={100}
                  aria-label={vi ? "Tiến độ phân tích" : "Indexing progress"}
                >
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

                {job.logs && job.logs.length > 0 && <pre className="job-logs-box">{job.logs.slice(-6).join("\n")}</pre>}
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

          {job?.phase === "snapshot_reused" && (
            <p className="notice" role="status" style={{ marginBottom: 14 }}>
              {vi
                ? "Commit này đã được phân tích. Đang hiển thị kết quả đã lưu."
                : "This commit has already been indexed. Showing its saved results."}
            </p>
          )}

          {shareOpen && (
            <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label={vi ? "Chia sẻ kết quả phân tích" : "Share project analysis"}>
              <div className="modal-card" style={{ maxWidth: 520, display: "grid", gap: 12 }}>
                <h3 style={{ margin: 0 }}>{vi ? "Chia sẻ dự án cho thành viên nhóm" : "Share Project Analysis"}</h3>
                <p className="muted" style={{ margin: 0, fontSize: 14 }}>
                  {vi
                    ? "Bất kỳ thành viên hoặc giảng viên nào có đường link này đều xem được Tổng quan, Tiếp quản, Bảo mật, Luồng E2E và Mã nguồn ở chế độ Chỉ đọc (không bị lỗi 403 và không cần quét lại)."
                    : "Anyone with this link can inspect Overview, Onboarding, Security, E2E Flows, and Source Code in read-only mode without 403 errors."}
                </p>

                {repo.share_enabled && shareUrl ? (
                  <div style={{ display: "grid", gap: 10 }}>
                    <div
                      style={{
                        padding: "10px 12px",
                        borderRadius: 10,
                        background: "var(--jewel-glass-soft)",
                        border: "1px solid var(--jewel-border)",
                        fontFamily: "var(--mono)",
                        fontSize: 12.5,
                        wordBreak: "break-all",
                        color: "var(--jewel-aqua)",
                      }}
                    >
                      {shareUrl}
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <button type="button" className="primary" onClick={copyShareLink}>
                        {shareCopied ? (vi ? "Đã chép link ✓" : "Copied ✓") : vi ? "Sao chép link cho thành viên" : "Copy share link"}
                      </button>
                      <button type="button" className="quiet" disabled={shareBusy} onClick={() => void handleEnableShare(true)}>
                        {vi ? "Đổi link mới" : "Rotate link"}
                      </button>
                      <button
                        type="button"
                        className="quiet"
                        style={{ color: "#FDA4AF" }}
                        disabled={shareBusy}
                        onClick={() => void handleRevokeShare()}
                      >
                        {vi ? "Tắt chia sẻ" : "Revoke link"}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div>
                    <button type="button" className="primary" disabled={shareBusy} onClick={() => void handleEnableShare(false)}>
                      {shareBusy ? (vi ? "Đang tạo..." : "Creating...") : vi ? "Bật link chia sẻ xem chung" : "Enable Read-only Share Link"}
                    </button>
                  </div>
                )}

                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <button type="button" className="text-action" onClick={() => setShareOpen(false)}>
                    {vi ? "Đóng" : "Close"}
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* Main 5-Tab Views */}
          {repo.snapshot ? (
            <>
              {tab === "overview" && (
                <ProjectSummary
                  key={locale + repo.snapshot.commit_sha}
                  repo={repo}
                  onOpen={openSource}
                  onSwitchTab={(next) => {
                    if (next === "security") {
                      setToolkitMode("security");
                      setTab("toolkit");
                    } else if (next === "onboarding") {
                      setToolkitMode("onboarding");
                      setTab("toolkit");
                    } else {
                      setTab(next as MainTab);
                    }
                  }}
                />
              )}

              {tab === "toolkit" && (
                <EssentialToolkitPanel
                  key={`${repo.snapshot.id}-${toolkitMode}`}
                  repo={repo}
                  initialMode={toolkitMode}
                  onOpen={openSource}
                />
              )}

              {tab === "features" && (
                <FeatureEvidencePanel key={repo.snapshot.id} repo={repo} onOpen={openSource} />
              )}

              {tab === "code" && (
                <div>
                  <div className="jewel-subtabs" role="tablist" aria-label={vi ? "Chế độ mã nguồn" : "Code views"}>
                    <button
                      type="button"
                      className="jewel-subtab"
                      aria-pressed={codeSubtab === "ide"}
                      onClick={() => setCodeSubtab("ide")}
                    >
                      {vi ? "IDE 3 cột & Lịch sử Commit" : "3-Col IDE & Commit History"}
                    </button>
                    <button
                      type="button"
                      className="jewel-subtab"
                      aria-pressed={codeSubtab === "graph"}
                      onClick={() => setCodeSubtab("graph")}
                    >
                      {vi ? "Đồ thị Phụ thuộc" : "Dependency Graph"}
                    </button>
                    <button
                      type="button"
                      className="jewel-subtab"
                      aria-pressed={codeSubtab === "contributors"}
                      onClick={() => setCodeSubtab("contributors")}
                    >
                      {vi ? "Đóng góp Tác giả" : "Contributors"}
                    </button>
                    <button
                      type="button"
                      className="jewel-subtab"
                      aria-pressed={codeSubtab === "discovery"}
                      onClick={() => setCodeSubtab("discovery")}
                    >
                      {vi ? "Kiểm định & Thử nghiệm" : "Change Lab & Quality"}
                    </button>
                  </div>

                  {codeSubtab === "ide" && (
                    <div className="jewel-ide-3col">
                      <Files
                        key={repo.snapshot.id}
                        repo={repo}
                        location={location}
                        onOpen={openSource}
                        cited={cited}
                        editedFiles={editedFiles}
                        onApplyEdit={handleApplyEdit}
                        downloadAction={
                          <>
                            <button
                              type="button"
                              className="jewel-ghost-btn"
                              disabled={zipBusy}
                              onClick={handleDownloadZip}
                            >
                              {zipBusy ? <span className="spinner" /> : <Icon name="folder" size={14} />}
                              {editedCount > 0
                                ? vi
                                  ? `Tải bản đã sửa (${editedCount} tệp) .zip`
                                  : `Download edited (${editedCount}) .zip`
                                : vi
                                  ? "Tải mã nguồn .zip"
                                  : "Download .zip"}
                            </button>
                            {zipErr && (
                              <span className="notice error" role="alert">
                                {zipErr}
                              </span>
                            )}
                          </>
                        }
                      />
                      <div className="jewel-ide-history">
                        <Timeline repo={repo} />
                      </div>
                    </div>
                  )}

                  {codeSubtab === "graph" && <Graph key={repo.snapshot.id} repo={repo} onOpen={openSource} />}
                  {codeSubtab === "contributors" && <Contributors key={repo.snapshot.id} repo={repo} />}
                  {codeSubtab === "discovery" && <DiscoveryStudio key={repo.snapshot.id} repo={repo} onOpen={openSource} />}
                </div>
              )}

              {/* Keep AI Ask mounted so inspection answers & citations persist across tab jumps */}
              <div hidden={tab !== "ai"}>
                <div className="jewel-overview-stack">
                  <section className="jewel-card" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 12 }}>
                    <div>
                      <strong style={{ fontSize: 16, display: "block", marginBottom: 3 }}>
                        {vi ? "Muốn chấm điểm kiến trúc (0–100), soi điểm nóng hay so sánh nhiều dự án?" : "Want 0–100 Architecture Scoring, Hotspots & Cross-Repo Benchmarks?"}
                      </strong>
                      <span className="muted" style={{ fontSize: 14 }}>
                        {vi
                          ? "Mục này dùng để Hỏi đáp & Giám định trực tiếp trên dự án đang mở. Hãy sang Trung tâm Nghiên cứu AI để chạy kiểm toán định lượng và phòng thí nghiệm QLoRA."
                          : "This tab runs grounded Q&A on the active repo. Visit the AI Research Center for deep scoring, cross-repo comparison, and QLoRA training."}
                      </span>
                    </div>
                    <Link href="/research" className="jewel-cta-btn jewel-scan-cta">
                      <Icon name="audit" size={15} />
                      {vi ? "Mở Trung tâm Nghiên cứu AI →" : "Open AI Research Center →"}
                    </Link>
                  </section>
                  <Ask key={repo.snapshot.id} repo={repo} onOpen={openSource} />
                </div>
              </div>
            </>
          ) : (
            <div className="jewel-card">
              <h2>{t.noSnapshotTitle}</h2>
              <p className="muted">{busy ? phaseLabel : t.noSnapshotDesc}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

export default function RepoPage() {
  const { id } = useParams<{ id: string }>();
  return <Workspace key={id} id={id} />;
}
