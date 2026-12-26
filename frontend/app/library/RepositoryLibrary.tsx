"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, setToken, type Repo } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon from "../components/Icon";
import { Status } from "../components/WorkspaceUI";

type LibTab = "all" | "running" | "queued" | "completed" | "stopped" | "trash";

function effectiveState(r: Repo): "running" | "queued" | "completed" | "stopped" {
  const st = (r.active_job?.status || r.status || "").toLowerCase();
  if (st === "running") return "running";
  if (st === "queued") return "queued";
  if (st === "failed" || st === "cancelled" || st === "partial") return "stopped";
  return "completed";
}

export default function RepositoryLibrary() {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const router = useRouter();

  const [destination,setDestination]=useState("");
  useEffect(()=>{const tab=new URLSearchParams(window.location.search).get("tab"); if(tab==="toolkit"||tab==="overview")setDestination("&tab="+tab)},[]);
  const [rows, setRows] = useState<Repo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [unauthorized, setUnauthorized] = useState(false);

  const [tab, setTab] = useState<LibTab>("all");
  const [query, setQuery] = useState("");
  const [langFilter, setLangFilter] = useState("all");
  const [sortBy, setSortBy] = useState<"newest" | "name">("newest");
  const [viewMode, setViewMode] = useState<"list" | "grid">("grid");

  const [busyId, setBusyId] = useState<string | null>(null);
  const [cancelTarget, setCancelTarget] = useState<{ repo: Repo; jobId: string } | null>(null);
  const [tagTarget, setTagTarget] = useState<Repo | null>(null);
  const [tagInput, setTagInput] = useState("");
  const [toast, setToast] = useState("");

  function showToast(msg: string) {
    setToast(msg);
    setTimeout(() => setToast((cur) => (cur === msg ? "" : cur)), 3200);
  }

  const loadRepos = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const data = await api.repos(true);
      setRows(data);
      setError("");
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setUnauthorized(true);
        setToken(null);
        router.replace("/login");
        return;
      }
      setError(err instanceof Error ? err.message : "Không tải được thư viện");
    } finally {
      if (!silent) setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    void loadRepos(false);
  }, [loadRepos]);

  // Tự động làm mới nhẹ mỗi 3s khi có dự án đang chạy hoặc đang chờ
  useEffect(() => {
    const hasActive = rows.some((r) => !r.deleted_at && (effectiveState(r) === "running" || effectiveState(r) === "queued"));
    if (!hasActive) return;
    const timer = setInterval(() => void loadRepos(true), 3000);
    return () => clearInterval(timer);
  }, [rows, loadRepos]);

  const activeRows = useMemo(() => rows.filter((r) => !r.deleted_at), [rows]);
  const trashRows = useMemo(() => rows.filter((r) => !!r.deleted_at), [rows]);

  const counts = useMemo(() => ({
    all: activeRows.length,
    running: activeRows.filter((r) => effectiveState(r) === "running").length,
    queued: activeRows.filter((r) => effectiveState(r) === "queued").length,
    completed: activeRows.filter((r) => effectiveState(r) === "completed").length,
    stopped: activeRows.filter((r) => effectiveState(r) === "stopped").length,
    trash: trashRows.length,
  }), [activeRows, trashRows]);

  const languages = useMemo(() => {
    const s = new Set<string>();
    for (const r of activeRows) {
      if (r.primary_language) s.add(r.primary_language);
    }
    return Array.from(s).sort();
  }, [activeRows]);

  const filtered = useMemo(() => {
    const base = tab === "trash" ? trashRows : activeRows.filter((r) => (tab === "all" ? true : effectiveState(r) === tab));
    const q = query.trim().toLowerCase();
    const list = base.filter((r) => {
      if (q) {
        const hay = `${r.display_name || ""} ${r.owner}/${r.name} ${(r.tags || []).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (langFilter !== "all" && r.primary_language !== langFilter) return false;
      return true;
    });
    if (sortBy === "name") {
      return [...list].sort((a, b) =>
        `${a.display_name || a.name}`.localeCompare(`${b.display_name || b.name}`)
      );
    }
    return list;
  }, [tab, trashRows, activeRows, query, langFilter, sortBy]);

  async function handleSoftDelete(repo: Repo) {
    setBusyId(repo.id);
    try {
      const res = await api.deleteRepo(repo.id);
      showToast(vi ? `Đã chuyển "${repo.name}" vào Thùng rác (giữ ${res.retention_days ?? 30} ngày).` : `Moved "${repo.name}" to Trash.`);
      await loadRepos(true);
    } finally {
      setBusyId(null);
    }
  }

  async function handleRestore(repo: Repo) {
    setBusyId(repo.id);
    try {
      await api.restoreRepo(repo.id);
      showToast(vi ? `Đã khôi phục "${repo.name}".` : `Restored "${repo.name}".`);
      await loadRepos(true);
    } finally {
      setBusyId(null);
    }
  }

  async function handlePermanentDelete(repo: Repo) {
    if (!confirm(vi ? `Xóa vĩnh viễn "${repo.owner}/${repo.name}"? Hành động này không thể hoàn tác.` : `Permanently delete "${repo.owner}/${repo.name}"?`)) {
      return;
    }
    setBusyId(repo.id);
    try {
      await api.permanentDeleteRepo(repo.id);
      showToast(vi ? `Đã xóa vĩnh viễn "${repo.name}".` : `Permanently deleted "${repo.name}".`);
      await loadRepos(true);
    } finally {
      setBusyId(null);
    }
  }

  async function handleEmptyTrash() {
    if (!confirm(vi ? `Dọn sạch toàn bộ ${trashRows.length} dự án trong Thùng rác?` : `Empty all ${trashRows.length} repositories in Trash?`)) {
      return;
    }
    setBusyId("empty-trash");
    try {
      await api.emptyTrash();
      showToast(vi ? "Đã dọn sạch Thùng rác." : "Trash emptied.");
      await loadRepos(true);
    } finally {
      setBusyId(null);
    }
  }

  async function handleCancelChoice(mode: "keep" | "abort") {
    if (!cancelTarget) return;
    setBusyId(cancelTarget.repo.id);
    try {
      await api.cancelJob(cancelTarget.jobId, mode);
      showToast(
        mode === "keep"
          ? (vi ? "Đã dừng phân tích và giữ kết quả hiện có." : "Analysis stopped; partial results kept.")
          : (vi ? "Đã dừng và hủy tác vụ phân tích." : "Analysis aborted.")
      );
      setCancelTarget(null);
      await loadRepos(true);
    } finally {
      setBusyId(null);
    }
  }

  async function handleResume(repo: Repo) {
    setBusyId(repo.id);
    try {
      const job = await api.resumeRepo(repo.id);
      showToast(vi ? `Đã đưa "${repo.name}" vào hàng đợi tiếp tục phân tích.` : `Re-queued "${repo.name}".`);
      router.push(`/repos/${repo.id}?job=${encodeURIComponent(job.id)}`);
    } finally {
      setBusyId(null);
    }
  }

  async function handleSaveTags(e: React.FormEvent) {
    e.preventDefault();
    if (!tagTarget) return;
    const tags = tagInput.split(",").map((s) => s.trim()).filter(Boolean);
    setBusyId(tagTarget.id);
    try {
      await api.updateRepoTags(tagTarget.id, tags);
      setTagTarget(null);
      showToast(vi ? "Đã cập nhật thẻ dự án." : "Tags updated.");
      await loadRepos(true);
    } finally {
      setBusyId(null);
    }
  }

  if (unauthorized) return null;

  const tabs: Array<{ key: LibTab; label: string; count: number }> = [
    { key: "all", label: vi ? "Tất cả" : "All", count: counts.all },
    { key: "running", label: vi ? "Đang phân tích" : "Running", count: counts.running },
    { key: "queued", label: vi ? "Hàng đợi" : "Queued", count: counts.queued },
    { key: "completed", label: vi ? "Hoàn thành" : "Completed", count: counts.completed },
    { key: "stopped", label: vi ? "Đã dừng / Thất bại" : "Stopped / Failed", count: counts.stopped },
    { key: "trash", label: vi ? "Thùng rác" : "Trash", count: counts.trash },
  ];

  return (
    <section className="wrap resource-page" aria-labelledby="library-title">
      <header className="resource-head">
        <h1 id="library-title">{t.libraryTitle}</h1>
        <p>{vi ? "Quản lý dự án đã phân tích, theo dõi hàng đợi, gắn thẻ và khôi phục từ Thùng rác." : "Manage analyzed projects, monitor queue status, tag repositories, and restore from Trash."}</p>
      </header>

      <div className="lib-tabs" role="tablist" aria-label={vi ? "Lọc theo trạng thái" : "Library tabs"}>
        {tabs.map((tb) => (
          <button
            key={tb.key}
            type="button"
            role="tab"
            aria-selected={tab === tb.key}
            className={`lib-tab${tab === tb.key ? " active" : ""}`}
            onClick={() => setTab(tb.key)}
          >
            <span>{tb.label}</span>
            <span className="lib-tab-count">{tb.count}</span>
          </button>
        ))}
      </div>

      <div className="lib-toolbar">
        <label className="repo-filter" style={{ flex: 1, minWidth: 220 }}>
          <Icon name="search" size={16} />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={vi ? "Tìm theo tên kho, chủ sở hữu hoặc thẻ…" : "Search by owner, repo, or tag…"}
          />
        </label>

        {tab !== "trash" && (
          <select
            className="lib-select"
            value={langFilter}
            onChange={(e) => setLangFilter(e.target.value)}
            aria-label={vi ? "Lọc ngôn ngữ" : "Filter language"}
          >
            <option value="all">{vi ? "Tất cả ngôn ngữ" : "All languages"}</option>
            {languages.map((lg) => (
              <option key={lg} value={lg}>{lg}</option>
            ))}
          </select>
        )}

        <select
          className="lib-select"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as "newest" | "name")}
          aria-label={vi ? "Sắp xếp" : "Sort by"}
        >
          <option value="newest">{vi ? "Mới nhất" : "Newest"}</option>
          <option value="name">{vi ? "Tên A–Z" : "Name A–Z"}</option>
        </select>

        <div className="lib-view-toggle">
          <button
            type="button"
            className={`quiet small${viewMode === "list" ? " active-view" : ""}`}
            onClick={() => setViewMode("list")}
            title={vi ? "Dạng danh sách" : "List view"}
          >
            ☰
          </button>
          <button
            type="button"
            className={`quiet small${viewMode === "grid" ? " active-view" : ""}`}
            onClick={() => setViewMode("grid")}
            title={vi ? "Dạng lưới" : "Grid view"}
          >
            ⊞
          </button>
        </div>

        <button className="quiet small" disabled={loading} onClick={() => void loadRepos(false)}>
          <Icon name="refresh" size={15} />
          {t.btnRefresh}
        </button>

        {tab === "trash" && trashRows.length > 0 && (
          <button
            type="button"
            className="quiet small"
            style={{ color: "var(--error)", borderColor: "var(--error)" }}
            disabled={busyId === "empty-trash"}
            onClick={handleEmptyTrash}
          >
            {vi ? "Dọn thùng rác" : "Empty Trash"}
          </button>
        )}
      </div>

      {error && <p className="notice error">{error}</p>}

      {loading ? (
        <div className="repo-list" style={{ marginTop: 14 }}>
          {[1, 2, 3].map((i) => (
            <div key={i} className="skeleton-card">
              <div className="skeleton-line" style={{ width: "45%" }} />
              <div className="skeleton-line" style={{ width: "70%" }} />
            </div>
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="empty-state" style={{ marginTop: 16 }}>
          <Icon name="repository" size={28} />
          <h3>{tab === "trash" ? (vi ? "Thùng rác đang trống" : "Trash is empty") : (vi ? "Chưa có kho mã nào ở mục này" : "No repositories here")}</h3>
          <p>{tab === "trash" ? (vi ? "Các dự án đã xóa sẽ được giữ ở đây trước khi tự động xóa vĩnh viễn." : "Deleted projects stay here before permanent purge.") : t.emptyLibraryDesc}</p>
          {tab !== "trash" && (
            <Link className="text-action" href="/#analyze">
              {vi ? "Thêm kho GitHub mới" : "Add a GitHub repository"}
            </Link>
          )}
        </div>
      ) : (
        <div className={viewMode === "grid" ? "lib-grid" : "repo-list"} style={{ marginTop: 14 }}>
          {filtered.map((r) => {
            const state = effectiveState(r);
            const job = r.active_job;
            const isTrash = tab === "trash";
            return (
              <div key={r.id} className={`lib-card${viewMode === "grid" ? " grid" : ""}`}>
                <Link href={`/repos/${r.id}?from=library${destination}`} className="lib-card-main">
                  <span className="repo-symbol"><Icon name="repository" size={20} /></span>
                  <div className="row-details">
                    <strong style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <span>{r.display_name || r.name}</span>
                      {r.display_name && r.display_name !== r.name && (
                        <span style={{ fontWeight: 400, fontSize: 12.5, color: "var(--muted)" }}>
                          {r.owner} / {r.name}
                        </span>
                      )}
                      {(!r.display_name || r.display_name === r.name) && (
                        <span style={{ fontWeight: 400, fontSize: 12.5, color: "var(--muted)" }}>
                          · {r.owner}
                        </span>
                      )}
                      {r.snapshot && (
                        <span className="lib-tag-chip" title={vi ? "Nhánh và phiên bản commit đang lập chỉ mục" : "Indexed branch and commit SHA"}>
                          {r.snapshot.branch || "main"} · {r.snapshot.commit_sha.slice(0, 7)}
                        </span>
                      )}
                    </strong>
                    <small>
                      {isTrash ? (
                        <span style={{ color: "var(--warning)" }}>
                          {vi
                            ? `Còn ${r.days_remaining ?? 30} ngày sẽ bị xóa vĩnh viễn`
                            : `${r.days_remaining ?? 30} days until permanent deletion`}
                        </span>
                      ) : state === "queued" && job?.queue_position ? (
                        <>
                          {vi
                            ? `Đang chờ #${job.queue_position} · ước lượng ~${job.estimated_wait_seconds ?? 25}s`
                            : `Queued #${job.queue_position} · est ~${job.estimated_wait_seconds ?? 25}s`}
                        </>
                      ) : state === "running" && job ? (
                        <>
                          {vi
                            ? `Đang chạy (${job.progress}%) · ${job.phase}${job.current_file ? ` · ${job.current_file}` : ""}`
                            : `Running (${job.progress}%) · ${job.phase}`}
                        </>
                      ) : r.snapshot ? (
                        <>
                          <Icon name="commit" size={13} />
                          {r.snapshot.commit_sha.slice(0, 7)} · {r.snapshot.file_count} {t.filesUnit} · {r.snapshot.symbol_count} symbols
                          {r.primary_language ? ` · ${r.primary_language}` : ""}
                        </>
                      ) : (
                        t.noSnapshot
                      )}
                    </small>
                    {r.tags && r.tags.length > 0 && (
                      <div className="lib-tags-row">
                        {r.tags.map((tg) => (
                          <span key={tg} className="lib-tag-chip">{tg}</span>
                        ))}
                      </div>
                    )}
                  </div>
                  <Status value={job?.status === "cancelled" ? "cancelled" : r.status} />
                </Link>

                <div className="lib-card-actions">
                  {!isTrash && (
                    <>
                      <button
                        type="button"
                        className="quiet small"
                        onClick={() => {
                          setTagTarget(r);
                          setTagInput((r.tags || []).join(", "));
                        }}
                        title={vi ? "Gắn thẻ" : "Edit tags"}
                      >
                        {vi ? "+ Thẻ" : "+ Tag"}
                      </button>

                      {(state === "running" || state === "queued") && job && (
                        <button
                          type="button"
                          className="quiet small"
                          style={{ color: "var(--warning)" }}
                          onClick={() => setCancelTarget({ repo: r, jobId: job.id })}
                        >
                          {vi ? "Dừng phân tích" : "Stop"}
                        </button>
                      )}

                      {state === "stopped" && (
                        <button
                          type="button"
                          className="quiet small"
                          disabled={busyId === r.id}
                          onClick={() => void handleResume(r)}
                        >
                          {vi ? "Tiếp tục" : "Resume"}
                        </button>
                      )}

                      <button
                        type="button"
                        className="icon-button"
                        title={vi ? "Chuyển vào Thùng rác" : "Move to Trash"}
                        disabled={busyId === r.id}
                        onClick={() => void handleSoftDelete(r)}
                      >
                        {busyId === r.id ? <span className="spinner" /> : "🗑"}
                      </button>
                    </>
                  )}

                  {isTrash && (
                    <>
                      <button
                        type="button"
                        className="quiet small"
                        disabled={busyId === r.id}
                        onClick={() => void handleRestore(r)}
                      >
                        {vi ? "Khôi phục" : "Restore"}
                      </button>
                      <button
                        type="button"
                        className="quiet small"
                        style={{ color: "var(--error)" }}
                        disabled={busyId === r.id}
                        onClick={() => void handlePermanentDelete(r)}
                      >
                        {vi ? "Xóa vĩnh viễn" : "Delete forever"}
                      </button>
                    </>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Hộp thoại Dừng phân tích 2 lựa chọn */}
      {cancelTarget && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label={vi ? "Xác nhận dừng phân tích" : "Confirm stop analysis"}>
          <div className="modal-card">
            <h3>{vi ? "Bạn có chắc chắn muốn dừng?" : "Are you sure you want to stop?"}</h3>
            <p className="muted" style={{ marginTop: 6 }}>
              {vi
                ? `Dự án ${cancelTarget.repo.owner}/${cancelTarget.repo.name} đang được xử lý. Chọn cách dừng:`
                : `Repository ${cancelTarget.repo.owner}/${cancelTarget.repo.name} is active. Choose how to stop:`}
            </p>
            <div className="modal-actions-col">
              <button
                type="button"
                className="primary"
                disabled={busyId === cancelTarget.repo.id}
                onClick={() => void handleCancelChoice("keep")}
              >
                {vi ? "Dừng và giữ kết quả đã có (đánh dấu chưa hoàn tất)" : "Stop and keep partial results"}
              </button>
              <button
                type="button"
                className="quiet"
                style={{ color: "var(--error)", borderColor: "var(--error)" }}
                disabled={busyId === cancelTarget.repo.id}
                onClick={() => void handleCancelChoice("abort")}
              >
                {vi ? "Dừng và hủy toàn bộ" : "Stop and abort completely"}
              </button>
              <button type="button" className="text-action" onClick={() => setCancelTarget(null)}>
                {vi ? "Quay lại" : "Cancel"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Hộp thoại Gắn thẻ */}
      {tagTarget && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-label={vi ? "Gắn thẻ dự án" : "Tag repository"}>
          <form className="modal-card" onSubmit={handleSaveTags}>
            <h3>{vi ? `Gắn thẻ cho ${tagTarget.name}` : `Tags for ${tagTarget.name}`}</h3>
            <p className="muted" style={{ marginTop: 4, fontSize: 13 }}>
              {vi ? "Nhập các thẻ cách nhau bởi dấu phẩy (vd: backend, đồ-án, ưu-tiên)" : "Comma-separated tags"}
            </p>
            <input
              type="text"
              value={tagInput}
              onChange={(e) => setTagInput(e.target.value)}
              placeholder="frontend, ai, v2"
              style={{ marginTop: 10 }}
              autoFocus
            />
            <div style={{ display: "flex", gap: 8, marginTop: 14, justifyContent: "flex-end" }}>
              <button type="button" className="quiet small" onClick={() => setTagTarget(null)}>
                {vi ? "Đóng" : "Close"}
              </button>
              <button type="submit" className="primary" disabled={busyId === tagTarget.id}>
                {vi ? "Lưu thẻ" : "Save tags"}
              </button>
            </div>
          </form>
        </div>
      )}

      {toast && <div className="toast-banner" role="status">{toast}</div>}
    </section>
  );
}
