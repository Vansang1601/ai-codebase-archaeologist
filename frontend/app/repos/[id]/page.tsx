"use client";

import Link from "next/link";
import ArchitectureFigure from "../../components/ArchitectureFigure";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, saveRepoShareToken, type JobInfo, type Repo, type SourceLocation } from "../../../lib/api";
import { useI18n } from "../../../lib/i18n";
import { Contributors, Files, Timeline } from "../../components/RepoPanels";
import LearningPanel from "../../components/LearningPanel";
import Icon, { type IconName } from "../../components/Icon";
import ReportExportModal from "../../components/ReportExportModal";
import ErdStudio from "../../components/ErdStudio";
import { useChat } from "../../components/ChatProvider";
import { messageOf } from "../../components/WorkspaceUI";

type MainTab = "overview" | "features" | "architecture" | "reading" | "code" | "graph" | "erd" | "discovery" | "findings" | "handoff" | "report";
type CodeSubTab = "ide" | "contributors";

const ANALYSIS_STAGES = [
  { key: "cloning", en: "Clone & Fetch", vi: "Tải mã nguồn", tier: 0 },
  { key: "scanning", en: "Scan Tree", vi: "Quét cấu trúc cây", tier: 1 },
  { key: "parsing", en: "Parse AST", vi: "Phân tích cú pháp AST", tier: 2 },
  { key: "indexing", en: "Dependency Graph", vi: "Lập đồ thị phụ thuộc", tier: 3 },
  { key: "history_mapping", en: "Git History", vi: "Ánh xạ lịch sử Git", tier: 4 },
  { key: "findings", en: "Synthesize & Audit", vi: "Tổng hợp & Kiểm định", tier: 5 },
] as const;

function stageIndexFromPhase(phase?: string): number {
  if (!phase || ["queued", "claimed", "recovered", "extracting"].includes(phase)) return 0;
  if (phase === "filtering" || phase === "inserting") return 1;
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
    case "reading":return {main:"reading",sub:"ide"};
    case "architecture":return {main:"architecture",sub:"ide"};
    case "handoff":return {main:"handoff",sub:"ide"};
    case "plan":
    case "toolkit":
    case "onboarding":
      return { main: "discovery", sub: "ide", toolkitMode: "onboarding" };
    case "security":
    case "secrets":
      return { main: "findings", sub: "ide", toolkitMode: "security" };
    case "features":
      return { main: "features", sub: "ide" };
    case "code":
    case "timeline":
      return { main: "code", sub: "ide" };
    case "dependencies":case "graph":return {main:"graph",sub:"ide"};
    case "discovery": case "impact": return {main:"discovery", sub:"ide"};
    case "erd":
    case "schema":
      return { main: "erd", sub: "ide" };
    case "findings":
      return { main: "findings", sub: "ide" };
    default:
      return { main: "overview", sub: "ide" };
  }
}

function Workspace({ id }: { id: string }) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [analysisName,setAnalysisName]=useState("");
  const [repo, setRepo] = useState<Repo | null>(null);
  const [job, setJob] = useState<JobInfo | null>(null);
  const [tab, setTab] = useState<MainTab>("overview");
  const [codeSubtab, setCodeSubtab] = useState<CodeSubTab>("ide");
  const [reportOpen, setReportOpen] = useState(false);
  const [timelineRequest, setTimelineRequest] = useState(0);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const chat = useChat();
  const { setOpen: setChatOpen, setWorkspace, pending, setPending } = chat;
  const [location, setLocation] = useState<SourceLocation | null>(null);
  const [cited, setCited] = useState<SourceLocation[]>([]);
  const [editedFiles, setEditedFiles] = useState<Record<string, string>>({});
  const streamingJob = useRef("");
  const [zipBusy, setZipBusy] = useState(false);
  const [zipErr, setZipErr] = useState("");
  const [shareOpen, setShareOpen] = useState(false);
  const [shareBusy, setShareBusy] = useState(false);
  const [shareCopied, setShareCopied] = useState(false);

  useEffect(() => {
    setEditedFiles({});
  }, [id, repo?.snapshot?.commit_sha]);

  const navigateWorkspace = useCallback((target: string) => {
    if (target === "report") {
      setReportOpen(true);
      return;
    }
    if (target === "ai" || target === "ask") {
      setChatOpen(true);
      return;
    }
    const mapped = mapInitialTab(target);
    window.scrollTo({top:0,behavior:"instant"});
    setTab(mapped.main);
    const url=new URL(window.location.href);
    url.searchParams.set("tab",mapped.main);
    window.history.replaceState(window.history.state,"",url);
    setCodeSubtab(mapped.sub);
    if (target === "timeline") setTimelineRequest((value) => value + 1);
  }, [setChatOpen]);

  // Honor ?tab=, persist ?share= token on mount, and listen for topbar tab jumps
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const shareTok = params.get("share");
    if (shareTok) {
      saveRepoShareToken(id, shareTok);
    }
    navigateWorkspace(params.get("tab") ?? "overview");
    const onTabEvent = (ev: Event) => {
      const next = (ev as CustomEvent<string>).detail;
      if (typeof next === "string" && next) navigateWorkspace(next);
    };
    window.addEventListener("arch-workspace-tab", onTabEvent);
    return () => window.removeEventListener("arch-workspace-tab", onTabEvent);
  }, [id, navigateWorkspace]);

  useEffect(() => {
    if (timelineRequest && tab === "code" && codeSubtab === "ide") {
      document.getElementById("repo-timeline")?.setAttribute("open","");
      document.getElementById("repo-timeline")?.scrollIntoView({ block: "start" });
    }
  }, [timelineRequest, tab, codeSubtab, repo?.snapshot?.id]);

  const handleApplyEdit = useCallback(
    (path: string, content: string) => {
      setEditedFiles((prev) => {
        const next = { ...prev, [path]: content };
        return next;
      });
    },
    []
  );

  useEffect(()=>{
    const impact=(ev:Event)=>{
      const {repoId,selected}=(ev as CustomEvent<{repoId:string;selected:SourceLocation}>).detail;
      if(repoId!==id || selected.commit_sha!==repo?.snapshot?.commit_sha)return;
      setLocation(selected);
      navigateWorkspace("discovery");
    };
    window.addEventListener("arch-impact",impact);
    return ()=>window.removeEventListener("arch-impact",impact);
  },[id,repo?.snapshot?.commit_sha,navigateWorkspace]);
  const openSource = useCallback(
    (source: SourceLocation) => {
      if(source.commit_sha!==repo?.snapshot?.commit_sha)return;
      setLocation(prev => {
        if (prev && prev.path && prev.path !== source.path) {
          fileHistoryRef.current = [...fileHistoryRef.current.slice(-19), prev];
        }
        return source;
      });
      navigateWorkspace("code");
      setCodeSubtab("ide");
      setChatOpen(false);
      if (typeof window !== "undefined") {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
    },
    [setChatOpen,repo?.snapshot?.commit_sha,navigateWorkspace]
  );

  const fileHistoryRef = useRef<SourceLocation[]>([]);
  useEffect(() => {
    const onBack = (ev: Event) => {
      const detail = (ev as CustomEvent<{ repoId?: string }>).detail;
      if (detail?.repoId && detail.repoId !== id) return;
      const prev = fileHistoryRef.current.pop();
      if (prev) {
        setLocation(prev);
        navigateWorkspace("code");
        setCodeSubtab("ide");
      }
    };
    window.addEventListener("arch-file-back", onBack);
    return () => window.removeEventListener("arch-file-back", onBack);
  }, [id, navigateWorkspace]);

  useEffect(()=>{
    setLocation(previous=>previous?.commit_sha===repo?.snapshot?.commit_sha?previous:null);
    setCited(prev=>prev.filter(item=>item.commit_sha===repo?.snapshot?.commit_sha));
  },[repo?.snapshot?.commit_sha,id]);

  // Share this page's repository with the site-wide chat so citations open here.
  useEffect(() => {
    if (!repo?.snapshot) return;
    setWorkspace({ repo, source: location, onOpenSource: openSource, onCitations: setCited, onNavigateTab: navigateWorkspace });
    return () => setWorkspace(null);
  }, [repo, location, openSource, setWorkspace, navigateWorkspace]);

  // A citation opened from the chat on another page lands here already selected.
  useEffect(() => {
    if (!pending || pending.repoId !== id || !repo?.snapshot) return;
    if(pending.source.commit_sha!==repo.snapshot.commit_sha){setPending(null);setZipErr(vi?"Mã đã đổi phiên bản. Hãy chọn lại dòng.":"Revision changed. Select the source again.");return}
    setLocation(pending.source);
    setCited(pending.cited);
    setTab("code");
    setCodeSubtab("ide");
    setPending(null);
  }, [pending, id, repo, setPending,vi]);

  const [revision, setRevision] = useState(0);
  const [sending, setSending] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [showCancelModal, setShowCancelModal] = useState(false);
  const [cancelBusy, setCancelBusy] = useState(false);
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

  const navItems: Array<{id:MainTab;label:string;icon:IconName;group?:string}> = [
    {id:"overview", label:vi?"Tổng quan":"Overview", icon:"overview", group:vi?"Khám phá dự án":"Explore"},
    {id:"features", label:vi?"Phân tích chức năng":"Features", icon:"layers"},
    {id:"architecture", label:vi?"Kiến trúc hệ thống":"Architecture", icon:"graph"},
    {id:"reading", label:vi?"Lộ trình đọc mã":"Reading plan", icon:"file"},
    {id:"code", label:vi?"Trình đọc mã nguồn":"Source reader", icon:"code", group:vi?"Mã nguồn":"Source"},
    {id:"graph", label:vi?"Sơ đồ phụ thuộc":"Dependencies", icon:"graph"},
    {id:"erd", label:vi?"Cơ sở dữ liệu (ERD)":"Database (ERD)", icon:"layers"},
    {id:"discovery", label:vi?"Phân tích tác động":"Impact", icon:"inspect", group:vi?"Phân tích nâng cao":"Advanced"},
    {id:"findings", label:vi?"Chất lượng mã":"Code quality", icon:"shield"},
    {id:"handoff", label:vi?"Ghi chú":"Notes", icon:"file", group:vi?"Tài liệu":"Documents"},
    {id:"report", label:vi?"Xuất báo cáo":"Export", icon:"file"},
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
          timer = setTimeout(refresh, streamingJob.current === related?.id ? 30000 : 3000);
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
    es.onopen = () => { streamingJob.current=job.id; };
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
    es.onerror = () => { streamingJob.current=""; es.close(); };
    return () => { streamingJob.current=""; es.close(); };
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
      await api.downloadEditedZip(repo.id, editedFiles, repo.name,repo.snapshot?.commit_sha);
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
                <span className="jewel-sb-kicker">{analysisName || repo.display_name || repo.name}</span>
              )}
              <button
                type="button"
                className="arc-sidebar-toggle"
                onClick={() => setSidebarCollapsed((v) => !v)}
                title={vi ? "Thu gọn / mở rộng thanh bên" : "Collapse / expand sidebar"}
                aria-label={vi ? (sidebarCollapsed ? "Mở rộng thanh điều hướng" : "Thu gọn thanh điều hướng") : (sidebarCollapsed ? "Expand project navigation" : "Collapse project navigation")}
                aria-expanded={!sidebarCollapsed}
              >
                <Icon name="sidebar" size={17}/>
              </button>
            </div>

            <nav className="jewel-sb-nav" aria-label={vi ? "Các màn hình dự án" : "Workspace views"}>
              {navItems.map(item => <div className="nav-entry" key={item.id}>
                {item.group && !sidebarCollapsed && <h2>{item.group}</h2>}
                <button type="button" className="jewel-sb-item" data-tab={item.id}
                  aria-current={tab === item.id ? "page" : undefined} title={item.label}
                  onClick={() => navigateWorkspace(item.id)}>
                  <Icon name={item.icon} size={17}/><span>{item.label}</span>
                </button>
              </div>)}
            </nav>
            <button type="button" className="jewel-sb-item jewel-sb-ask" data-ask-archie
              title={vi ? "Mở trợ lý AI Archie để hỏi về dự án này" : "Open Archie AI to ask about this project"}
              onClick={() => setChatOpen(true)}>
              <Icon name="sparkles" size={17}/><span>{vi ? "Hỏi AI Archie" : "Ask Archie AI"}</span>
            </button>
          </div>

          {!sidebarCollapsed && (
            <div className="jewel-sb-version">
              <span className="jewel-sb-version-title">{vi ? "PHIÊN BẢN ĐANG XEM" : "ACTIVE SNAPSHOT"}</span>
              <span className="jewel-sb-version-repo" title={`${repo.owner}/${repo.name}`}>
                {analysisName || repo.display_name || repo.name}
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
        <div className="workspace-content" style={{ minWidth: 0 }}>
          {/* Compact Breadcrumb & Actions Strip */}
          <div className="jewel-ws-topbar">
            <div className="jewel-breadcrumb">
              <Link href="/library" style={{ color: "var(--muted)", textDecoration: "none" }}>
                {vi ? "Thư viện" : "Library"}
              </Link>
              <span>/</span>
              <strong>{activeNav.label}</strong>
              <span>/</span>
              <span>{analysisName || repo.display_name || repo.name}</span>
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

              {!repo.is_shared_view && repo.canonical_url?.startsWith("http") && (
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


              {repo.snapshot && <ReportExportModal repoId={id} commitSha={repo.snapshot.commit_sha} open={reportOpen} onClose={() => setReportOpen(false)} />}

                {!repo.is_shared_view && <details className="repo-actions"><summary aria-label="Thao tác khác">•••</summary>
                  <button type="button" disabled={deleting || busy} onClick={handleDeleteRepo}>{vi?"Xóa kho":"Delete"}</button>
                </details>}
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
                        style={{ color: "var(--danger, #b91c1c)" }}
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

          {repo.snapshot ? (
            <>
              <LearningPanel key={repo.snapshot.id} view={tab} repo={repo} location={location}
                  onOpen={openSource} onNavigateTab={navigateWorkspace} onName={setAnalysisName}/>
              {tab === "erd" && (
                <ErdStudio key={repo.snapshot.id} repo={repo} onOpen={openSource} />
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
                      {vi ? "Đọc mã" : "Source reader and commit history"}
                    </button>
                    <button
                      type="button"
                      className="jewel-subtab"
                      aria-pressed={codeSubtab === "contributors"}
                      onClick={() => setCodeSubtab("contributors")}
                    >
                      {vi ? "Tác giả" : "Contributors"}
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
                      <details id="repo-timeline" className="jewel-ide-history"><summary>{vi?"Lịch sử phiên bản":"Commit history"}</summary>
                        <Timeline repo={repo} />
                      </details>
                    </div>
                  )}

                  {codeSubtab === "contributors" && <Contributors key={repo.snapshot.id} repo={repo} />}
                </div>
              )}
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
