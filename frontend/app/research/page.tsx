"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, type DeepAuditResult, type Repo } from "../../lib/api";
import type { Candidate, ResearchResult, SplitPreviewResult } from "../../lib/research";
import { useI18n } from "../../lib/i18n";
import Icon from "../components/Icon";
import { messageOf } from "../components/WorkspaceUI";

type StudioMode = "audit" | "benchmark" | "qlora";

type EvalRow = {
  id?: string;
  model: string;
  seconds?: number;
  citation_ids_valid?: boolean;
  citation_id_recall?: number;
  error?: string | null;
};

type TrainLog = {
  stats?: Record<string, number>;
  peak_vram_mb?: number;
  log_history?: Array<{ epoch?: number; loss?: number; eval_loss?: number }>;
};

export default function ResearchPage() {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const t = (a: string, b: string) => (vi ? a : b);

  const [mode, setMode] = useState<StudioMode>("audit");
  const [repos, setRepos] = useState<Repo[]>([]);
  const [signed, setSigned] = useState(false);
  const [loaded, setLoaded] = useState(false);

  // Mode 1: Deep Architecture & Risk Audit
  const [auditRepoId, setAuditRepoId] = useState("");
  const [auditData, setAuditData] = useState<DeepAuditResult | null>(null);
  const [auditBusy, setAuditBusy] = useState(false);
  const [auditError, setAuditError] = useState("");

  // Mode 2: Cross-Repo Architecture Benchmark
  const [benchIds, setBenchIds] = useState<string[]>([]);
  const [benchResults, setBenchResults] = useState<DeepAuditResult[]>([]);
  const [benchBusy, setBenchBusy] = useState(false);
  const [benchError, setBenchError] = useState("");

  // Mode 3: QLoRA Dataset & Evaluation Workbench (preserved 100%)
  const [studyName, setStudyName] = useState("Archaeologist-AI-v1");
  const [taskFocus, setTaskFocus] = useState<"multi_task" | "code_and_description">("multi_task");
  const [slots, setSlots] = useState<Array<{ mode: "git" | "existing"; id: string; url: string; name: string }>>([
    { mode: "existing", id: "", url: "", name: "" },
    { mode: "existing", id: "", url: "", name: "" },
  ]);
  const [collectStatus, setCollectStatus] = useState("");
  const [data, setData] = useState<ResearchResult[]>([]);
  const [rows, setRows] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState(0);
  const [taskFilter, setTaskFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [splitResult, setSplitResult] = useState<SplitPreviewResult | null>(null);
  const [trainLog, setTrainLog] = useState<TrainLog | null>(null);
  const [evalRows, setEvalRows] = useState<EvalRow[]>([]);
  const [importError, setImportError] = useState("");

  useEffect(() => {
    let alive = true;
    api
      .me()
      .then(() => {
        if (!alive) return;
        setSigned(true);
        return api.repos().then((r) => {
          if (!alive) return;
          const ready = r.filter((x) => x.snapshot && !x.deleted_at);
          setRepos(ready);
          if (ready.length > 0) {
            setAuditRepoId((cur) => cur || ready[0].id);
            setBenchIds((cur) => (cur.length ? cur : ready.slice(0, 3).map((x) => x.id)));
            setSlots((prev) =>
              prev.map((sl, idx) => {
                const candidate = ready[idx];
                if (!candidate || sl.id || sl.url) return sl;
                return { mode: "existing", id: candidate.id, url: "", name: candidate.display_name || candidate.name };
              })
            );
          }
        });
      })
      .catch(() => {
        if (alive) setSigned(false);
      })
      .finally(() => {
        if (alive) setLoaded(true);
      });
    return () => {
      alive = false;
    };
  }, []);

  // Auto-run Deep Audit when auditRepoId changes
  useEffect(() => {
    let alive = true;
    if (!signed || !auditRepoId) return;
    setAuditBusy(true);
    setAuditError("");
    api
      .deepAudit(auditRepoId, locale)
      .then((res) => {
        if (alive) setAuditData(res);
      })
      .catch((e) => {
        if (alive) setAuditError(messageOf(e, locale));
      })
      .finally(() => {
        if (alive) setAuditBusy(false);
      });
    return () => {
      alive = false;
    };
  }, [signed, auditRepoId, locale]);

  async function runBenchmark() {
    if (benchIds.length < 2) {
      setBenchError(t("Hãy chọn ít nhất 2 dự án để so sánh định lượng.", "Select at least 2 repositories to compare."));
      return;
    }
    setBenchBusy(true);
    setBenchError("");
    try {
      const res = await Promise.all(benchIds.map((rid) => api.deepAudit(rid, locale)));
      setBenchResults(res);
    } catch (e) {
      setBenchError(messageOf(e, locale));
    } finally {
      setBenchBusy(false);
    }
  }

  function toggleBenchRepo(id: string) {
    setBenchIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(0, 5)));
  }

  // QLoRA helpers
  function inferRepoLabel(gitUrl: string) {
    const clean = gitUrl.trim().replace(/\.git$/i, "").replace(/\/+$/, "");
    const seg = clean.split("/").pop() || "";
    return seg.replace(/[^a-zA-Z0-9._-]/g, "");
  }

  function slot(i: number, k: "mode" | "id" | "url" | "name", v: string) {
    setSlots((p) =>
      p.map((x, j) => {
        if (i !== j) return x;
        if (k === "mode") return { ...x, mode: v as "git" | "existing" };
        if (k === "id") {
          const picked = repos.find((r) => r.id === v);
          return { ...x, id: v, name: picked ? picked.display_name || picked.name : x.name };
        }
        if (k === "url") {
          const inferred = inferRepoLabel(v);
          return { ...x, url: v, name: inferred || x.name };
        }
        return { ...x, [k]: v };
      })
    );
    setRows([]);
    setData([]);
    setSplitResult(null);
    setSelected(0);
  }

  async function resolveSlotRepo(s: { mode: "git" | "existing"; id: string; url: string; name: string }, index: number): Promise<Repo> {
    if (s.mode === "existing") {
      const repo = repos.find((r) => r.id === s.id);
      if (!repo?.snapshot) {
        throw new Error(t(`Kho mã 0${index + 1} chưa có snapshot sẵn sàng.`, `Repository 0${index + 1} has no ready snapshot.`));
      }
      return repo;
    }
    const rawUrl = s.url.trim();
    if (!/^https:\/\/github\.com\/[^/\s]+\/[^/\s]+/i.test(rawUrl)) {
      throw new Error(t(`Kho mã 0${index + 1}: URL GitHub chưa hợp lệ.`, `Repository 0${index + 1}: invalid GitHub URL.`));
    }
    const norm = rawUrl.replace(/\.git$/i, "").replace(/\/+$/, "").toLowerCase();
    const existing = repos.find((r) => r.canonical_url.replace(/\.git$/i, "").replace(/\/+$/, "").toLowerCase() === norm && r.snapshot);
    if (existing) return existing;

    setCollectStatus(t(`Đang clone & phân tích Kho mã 0${index + 1} (${s.name.trim()})…`, `Cloning & indexing Repository 0${index + 1}…`));
    const created = await api.createRepo(rawUrl);
    if (created.snapshot) return created;
    const jobId = created.active_job?.id;
    if (jobId) {
      for (let step = 0; step < 120; step++) {
        await new Promise((res) => setTimeout(res, 1500));
        const job = await api.job(jobId);
        setCollectStatus(
          t(
            `Đang xử lý Kho mã 0${index + 1}: ${job.phase || job.status} (${job.progress || 0}%)…`,
            `Indexing Repository 0${index + 1}: ${job.phase || job.status} (${job.progress || 0}%)…`
          )
        );
        if (job.status === "completed") break;
        if (job.status === "failed" || job.status === "cancelled") {
          throw new Error(job.error || t("Phân tích kho mã thất bại.", "Repository analysis failed."));
        }
      }
    }
    const readyRepo = await api.repo(created.id);
    if (!readyRepo.snapshot) {
      throw new Error(t(`Kho mã 0${index + 1} chưa hoàn tất snapshot.`, `Repository 0${index + 1} snapshot is not ready.`));
    }
    return readyRepo;
  }

  async function collect() {
    setBusy(true);
    setError("");
    setCollectStatus("");
    setRows([]);
    setData([]);
    setSplitResult(null);
    try {
      const resolvedRepos = await Promise.all(slots.map((s, idx) => resolveSlotRepo(s, idx)));
      if (resolvedRepos[0].id === resolvedRepos[1].id) {
        throw new Error(t("Hãy chọn 2 kho mã khác nhau.", "Provide two distinct repositories."));
      }
      setRepos(await api.repos().then((r) => r.filter((x) => x.snapshot && !x.deleted_at)));
      setCollectStatus(t("Đang trích xuất cặp Mã nguồn + Tài liệu README…", "Extracting code + README pairs…"));
      const results = await Promise.all(
        resolvedRepos.map((repo, idx) => api.researchCandidates(repo.id, repo.snapshot!.commit_sha, slots[idx].name.trim(), taskFocus))
      );
      setData(results);
      setRows(results.flatMap((r) => r.candidates));
      setSelected(0);
    } catch (e) {
      setError(messageOf(e, locale));
    } finally {
      setCollectStatus("");
      setBusy(false);
    }
  }

  const visibleRows = useMemo(
    () => (taskFilter === "all" ? rows : rows.filter((r) => (r.task_type || "code_and_description") === taskFilter)),
    [rows, taskFilter]
  );
  const row = visibleRows[selected] || rows[selected];
  const approved = rows.filter((x) => x.reviewed);
  const two = new Set(approved.map((x) => x.repository)).size === 2;

  function change(p: Partial<Candidate>) {
    if (!row) return;
    setRows((r) => r.map((x) => (x.id === row.id ? { ...x, ...p, reviewed: false } : x)));
    setSplitResult(null);
  }

  function approve() {
    if (!row?.answer.trim() || !row.license.trim() || !/\[E1\]/.test(row.answer)) return;
    setRows((r) => r.map((x) => (x.id === row.id ? { ...x, reviewed: !x.reviewed } : x)));
    setSplitResult(null);
  }

  function downloadJsonl(filename: string, items: Candidate[]) {
    const a = document.createElement("a");
    const url = URL.createObjectURL(
      new Blob([items.map((x) => JSON.stringify(x)).join("\n") + "\n"], { type: "application/x-ndjson" })
    );
    a.href = url;
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function buildSplits() {
    setBusy(true);
    setError("");
    try {
      const res = await api.researchSplitPreview(approved);
      setSplitResult(res);
    } catch (e) {
      setError(messageOf(e, locale));
    } finally {
      setBusy(false);
    }
  }

  async function handleImportArtifact(file: File | null, kind: "train_log" | "eval") {
    if (!file) return;
    setImportError("");
    try {
      const parsed = JSON.parse(await file.text());
      if (kind === "train_log") {
        setTrainLog(parsed as TrainLog);
      } else if (Array.isArray(parsed)) {
        setEvalRows(parsed as EvalRow[]);
      } else {
        throw new Error("Expected JSON array from evaluate_model.py");
      }
    } catch (e) {
      setImportError(messageOf(e, locale));
    }
  }

  const evalSummary = useMemo(() => {
    const byModel: Record<string, { count: number; valid: number; recallSum: number; secSum: number }> = {};
    for (const r of evalRows) {
      const m = r.model || "unknown";
      const cur = (byModel[m] ||= { count: 0, valid: 0, recallSum: 0, secSum: 0 });
      cur.count += 1;
      if (r.citation_ids_valid) cur.valid += 1;
      cur.recallSum += r.citation_id_recall || 0;
      cur.secSum += r.seconds || 0;
    }
    return Object.entries(byModel).map(([model, s]) => ({
      model,
      count: s.count,
      citationValidRate: s.count ? Math.round((s.valid / s.count) * 1000) / 10 : 0,
      meanCitationRecall: s.count ? Math.round((s.recallSum / s.count) * 1000) / 10 : 0,
      meanSeconds: s.count ? Math.round((s.secSum / s.count) * 100) / 100 : 0,
    }));
  }, [evalRows]);

  const gradeColor = (grade: string) =>
    grade === "A" ? "var(--jewel-mint)" : grade === "B" ? "var(--jewel-aqua)" : grade === "C" ? "var(--jewel-gold)" : "#FDA4AF";

  return (
    <section className="wrap resource-page research-workspace" style={{ display: "grid", gap: 24 }}>
      {/* Clean Hero Explaining Exact Purpose of AI Research Center */}
      <header className="resource-head" style={{ marginBottom: 0 }}>
        <h1>{t("Trung tâm Nghiên cứu & Kiểm toán Mã nguồn AI", "AI Codebase Research & Audit Center")}</h1>
        <p>
          {t(
            "Không gian nghiên cứu chuyên sâu cấp hệ thống: chấm điểm sức khỏe kiến trúc (0–100), tính toán phạm vi ảnh hưởng (Blast Radius), phát hiện vòng lặp phụ thuộc / tệp phình to, so sánh định lượng đa dự án và chuẩn bị dữ liệu huấn luyện QLoRA.",
            "System-level engineering research: 0–100 architecture health scoring, Blast Radius hotspot mapping, circular import & god-file detection, multi-repo benchmarks, and QLoRA dataset generation."
          )}
        </p>

        {/* 3 Clear Research Mode Tabs */}
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 12, marginTop: 22 }}>
          {(
            [
              {
                id: "audit" as const,
                num: "01",
                title: t("Kiểm toán & Chấm điểm Sâu", "Deep Architecture Audit"),
                desc: t("Chấm điểm 0–100, soi điểm nóng rủi ro, vòng lặp phụ thuộc, God Files & Bus Factor.", "Score 0–100, Blast Radius hotspots, cycles, God Files & Bus Factor."),
              },
              {
                id: "benchmark" as const,
                num: "02",
                title: t("So sánh Định lượng Đa dự án", "Cross-Repo Benchmark"),
                desc: t("Đặt 2–5 dự án cạnh nhau để so sánh chất lượng kiến trúc, mật độ phụ thuộc & kiểm thử.", "Compare 2–5 repos side-by-side on score, coupling, test coverage & risk."),
              },
              {
                id: "qlora" as const,
                num: "03",
                title: t("Huấn luyện LLM (QLoRA Lab)", "QLoRA Fine-Tuning Lab"),
                desc: t("Tạo tập dữ liệu JSONL có dẫn chứng [E1]/[E2] để tinh chỉnh & đánh giá mô hình AI.", "Generate verified JSONL datasets and evaluate Base vs Fine-tuned LLMs."),
              },
            ]
          ).map((tab) => {
            const active = mode === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setMode(tab.id)}
                style={{
                  textAlign: "left",
                  padding: "16px 18px",
                  borderRadius: 14,
                  cursor: "pointer",
                  background: active
                    ? "linear-gradient(135deg, rgba(46, 229, 157, 0.2) 0%, rgba(34, 211, 238, 0.12) 100%)"
                    : "var(--jewel-glass-soft)",
                  border: active ? "1px solid rgba(46, 229, 157, 0.6)" : "1px solid var(--jewel-border)",
                  boxShadow: active ? "0 8px 26px rgba(46, 229, 157, 0.18)" : "none",
                  display: "grid",
                  gap: 6,
                }}
              >
                <span style={{ fontSize: 12, fontWeight: 800, color: active ? "var(--jewel-mint)" : "var(--muted)" }}>
                  CHẾ ĐỘ {tab.num}
                </span>
                <strong style={{ fontSize: 16.5, color: "var(--text)" }}>{tab.title}</strong>
                <span style={{ fontSize: 13.5, lineHeight: 1.5, color: "var(--muted)" }}>{tab.desc}</span>
              </button>
            );
          })}
        </div>
      </header>

      {!loaded ? (
        <section className="jewel-card">
          <p className="muted" style={{ margin: 0 }}>{t("Đang kiểm tra tài khoản…", "Checking account…")}</p>
        </section>
      ) : !signed ? (
        <section className="jewel-card">
          <h2>{t("Đăng nhập để sử dụng Trung tâm Nghiên cứu AI", "Sign in to access the AI Research Center")}</h2>
          <p className="muted" style={{ margin: "8px 0 18px" }}>
            {t(
              "Đăng nhập để chạy kiểm toán kiến trúc chuyên sâu trên các dự án trong thư viện của bạn.",
              "Sign in to run deep architecture audits and cross-repo benchmarks on your analyzed repositories."
            )}
          </p>
          <Link className="jewel-cta-btn jewel-scan-cta" href="/login">
            {t("Đăng nhập ngay", "Sign in")}
          </Link>
        </section>
      ) : repos.length === 0 ? (
        <section className="jewel-card">
          <h2>{t("Chưa có dự án nào được phân tích", "No analyzed projects yet")}</h2>
          <p className="muted" style={{ margin: "8px 0 18px" }}>
            {t(
              "Hãy quay lại Trang chủ quét một kho GitHub, tệp .zip, thư mục máy tính hoặc đoạn mã nguồn trước.",
              "Go to Home to scan a GitHub repository, .zip archive, local folder, or code snippet first."
            )}
          </p>
          <Link className="jewel-cta-btn jewel-scan-cta" href="/#analyze">
            {t("Quét dự án đầu tiên →", "Analyze your first project →")}
          </Link>
        </section>
      ) : (
        <>
          {/* ================================================================
              MODE 1: DEEP ARCHITECTURE & RISK AUDIT (0–100 REAL METRICS)
             ================================================================ */}
          {mode === "audit" && (
            <div className="jewel-overview-stack">
              <section className="jewel-card" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 14 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap", flex: "1 1 320px" }}>
                  <strong style={{ fontSize: 15.5 }}>{t("Chọn dự án cần kiểm toán sâu:", "Repository to audit:")}</strong>
                  <select
                    value={auditRepoId}
                    onChange={(e) => setAuditRepoId(e.target.value)}
                    style={{
                      minWidth: 260,
                      padding: "9px 13px",
                      borderRadius: 10,
                      border: "1px solid var(--jewel-border)",
                      background: "var(--jewel-glass-soft)",
                      color: "var(--text)",
                      fontSize: 14.5,
                    }}
                  >
                    {repos.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.display_name || `${r.owner}/${r.name}`} ({r.snapshot?.file_count ?? 0} {t("tệp", "files")})
                      </option>
                    ))}
                  </select>
                </div>
                {auditRepoId && (
                  <Link href={`/repos/${auditRepoId}`} className="jewel-ghost-btn">
                    <span>{t("Mở không gian dự án", "Open workspace")}</span>
                    <Icon name="upRight" size={14} />
                  </Link>
                )}
              </section>

              {auditError && <p className="notice error" role="alert">{auditError}</p>}

              {auditBusy ? (
                <section className="jewel-card">
                  <p className="muted" style={{ margin: 0 }}>
                    {t("Đang tính toán đồ thị phụ thuộc, Blast Radius, vòng lặp và điểm sức khỏe kiến trúc…", "Computing dependency graph, Blast Radius, cycles, and health score…")}
                  </p>
                </section>
              ) : auditData ? (
                <>
                  {/* Health Score + 4 Scored Dimensions */}
                  <section className="jewel-card">
                    <div style={{ display: "grid", gridTemplateColumns: "minmax(220px, 270px) minmax(0, 1fr)", gap: 24, alignItems: "center" }}>
                      <div
                        style={{
                          padding: "24px 20px",
                          borderRadius: 16,
                          background: "var(--jewel-glass-soft)",
                          border: "1px solid var(--jewel-border)",
                          textAlign: "center",
                          display: "grid",
                          gap: 6,
                        }}
                      >
                        <span style={{ fontSize: 12, fontWeight: 700, letterSpacing: "0.08em", color: "var(--muted)" }}>
                          {t("ĐIỂM SỨC KHỎE KIẾN TRÚC", "ARCHITECTURE HEALTH SCORE")}
                        </span>
                        <div style={{ fontSize: 54, fontWeight: 800, lineHeight: 1, color: gradeColor(auditData.grade) }}>
                          {auditData.health_score}
                          <span style={{ fontSize: 22, opacity: 0.7 }}>/100</span>
                        </div>
                        <span className="jewel-status-pill" style={{ marginInline: "auto" }}>
                          {t("Xếp hạng", "Grade")}: {auditData.grade} · {auditData.display_name}
                        </span>
                        <small className="muted" style={{ marginTop: 4 }}>
                          {auditData.metrics.total_lines.toLocaleString(locale)} {t("dòng mã", "lines")} · {auditData.metrics.symbols} {t("hàm/lớp", "symbols")} · {auditData.metrics.dependencies} {t("liên kết import", "import edges")}
                        </small>
                      </div>

                      <div style={{ display: "grid", gap: 14 }}>
                        {auditData.dimensions.map((dim) => (
                          <div key={dim.id} style={{ display: "grid", gap: 6 }}>
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 10 }}>
                              <strong style={{ fontSize: 15.5, color: "var(--text)" }}>{dim.label}</strong>
                              <span style={{ fontSize: 14, color: "var(--muted)" }}>
                                {dim.detail} · <strong style={{ color: "var(--jewel-mint)" }}>{dim.score}/100</strong>
                              </span>
                            </div>
                            <div style={{ height: 10, borderRadius: 999, background: "rgba(255,255,255,0.08)", overflow: "hidden" }}>
                              <div
                                style={{
                                  width: `${dim.score}%`,
                                  height: "100%",
                                  borderRadius: 999,
                                  background:
                                    dim.score >= 75
                                      ? "linear-gradient(90deg, #10B981, #2EE59D)"
                                      : dim.score >= 55
                                        ? "linear-gradient(90deg, #0891B2, #22D3EE)"
                                        : "linear-gradient(90deg, #D97706, #FCD34D)",
                                }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </section>

                  {/* Actionable Recommendations */}
                  <section className="jewel-card">
                    <div className="jewel-card-head">
                      <div>
                        <h2>{t("Đề xuất Cải tiến Ưu tiên (Dựa trên bằng chứng thật)", "Prioritized Engineering Recommendations")}</h2>
                        <p>{t("Những điểm cần ưu tiên xử lý trước để giảm rủi ro lỗi dây chuyền và dễ bảo trì hơn.", "Actionable findings derived directly from static AST, import graph, and Git history.")}</p>
                      </div>
                    </div>
                    <div style={{ display: "grid", gap: 10 }}>
                      {auditData.recommendations.map((rec, idx) => (
                        <div
                          key={idx}
                          style={{
                            padding: "14px 18px",
                            borderRadius: 12,
                            background: "var(--jewel-glass-soft)",
                            border: "1px solid var(--jewel-border)",
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: 14,
                            flexWrap: "wrap",
                          }}
                        >
                          <div style={{ display: "grid", gap: 4, flex: "1 1 320px" }}>
                            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                              <span
                                className={`jewel-status-pill${
                                  rec.priority === "high" ? " is-warn" : rec.priority === "medium" ? " is-docs" : ""
                                }`}
                              >
                                {rec.priority === "high"
                                  ? t("Ưu tiên cao", "High priority")
                                  : rec.priority === "medium"
                                    ? t("Trung bình", "Medium")
                                    : t("Tốt", "Healthy")}
                              </span>
                              <strong style={{ fontSize: 15.5, color: "var(--text)" }}>{rec.title}</strong>
                            </div>
                            <p className="muted" style={{ margin: 0, fontSize: 14.5 }}>{rec.detail}</p>
                          </div>
                          {rec.path && (
                            <Link href={`/repos/${auditData.repository_id}?tab=code`} className="jewel-ghost-btn">
                              <code>{rec.path}</code>
                              <Icon name="upRight" size={13} />
                            </Link>
                          )}
                        </div>
                      ))}
                    </div>
                  </section>

                  {/* Hotspots & Blast Radius Table */}
                  <section className="jewel-card">
                    <div className="jewel-card-head">
                      <div>
                        <h2>{t("Bản đồ Điểm nóng & Phạm vi ảnh hưởng (Blast Radius)", "Risk Hotspots & Blast Radius Map")}</h2>
                        <p>
                          {t(
                            "Các tệp có Fan-in cao (nhiều tệp khác phụ thuộc vào) hoặc quá nhiều dòng/hàm: sửa đổi những tệp này dễ gây tác động dây chuyền lớn nhất.",
                            "Files ranked by Fan-in (dependent modules), Fan-out, size, and symbol density."
                          )}
                        </p>
                      </div>
                    </div>
                    {auditData.hotspots.length > 0 ? (
                      <div style={{ overflowX: "auto" }}>
                        <table className="jewel-feature-table">
                          <thead>
                            <tr>
                              <th>{t("TỆP MÃ NGUỒN", "SOURCE FILE")}</th>
                              <th>{t("DÒNG", "LINES")}</th>
                              <th>{t("HÀM/LỚP", "SYMBOLS")}</th>
                              <th>{t("FAN-IN (PHỤ THUỘC VÀO)", "FAN-IN")}</th>
                              <th>{t("FAN-OUT", "FAN-OUT")}</th>
                              <th>{t("RỦI RO", "RISK")}</th>
                            </tr>
                          </thead>
                          <tbody>
                            {auditData.hotspots.map((h) => (
                              <tr key={h.path} className="jewel-feature-row">
                                <td>
                                  <Link href={`/repos/${auditData.repository_id}?tab=code`} style={{ color: "var(--jewel-mint)", fontFamily: "var(--mono)", fontSize: 13.5 }}>
                                    {h.path}
                                  </Link>
                                </td>
                                <td>{h.lines}</td>
                                <td>{h.symbols}</td>
                                <td>
                                  <strong style={{ color: h.fan_in >= 5 ? "var(--jewel-gold)" : "var(--text)" }}>
                                    {h.fan_in}
                                  </strong>
                                </td>
                                <td>{h.fan_out}</td>
                                <td>
                                  <span
                                    className={`jewel-status-pill${
                                      h.risk_level === "high" ? " is-warn" : h.risk_level === "medium" ? " is-docs" : ""
                                    }`}
                                  >
                                    {h.risk_level === "high" ? t("Cao", "High") : h.risk_level === "medium" ? t("Trung bình", "Medium") : t("Thấp", "Low")} ({h.risk_score})
                                  </span>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="muted" style={{ margin: 0 }}>{t("Chưa phát hiện tệp điểm nóng rủi ro cao trong snapshot này.", "No high-risk hotspot files detected.")}</p>
                    )}
                  </section>

                  {/* Circular Dependencies + Bus Factor */}
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(320px, 1fr))", gap: 18 }}>
                    <section className="jewel-card">
                      <h2 style={{ margin: "0 0 8px", fontSize: 19 }}>{t("Vòng lặp Phụ thuộc (Circular Imports)", "Circular Dependencies")}</h2>
                      {auditData.circular_dependencies.length > 0 ? (
                        <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 8, fontSize: 14 }}>
                          {auditData.circular_dependencies.map((cyc, idx) => (
                            <li key={idx}>
                              <code style={{ color: "var(--jewel-gold)" }}>{cyc.join(" → ")}</code>
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="muted" style={{ margin: 0, fontSize: 14.5 }}>
                          {t("✓ Không phát hiện vòng lặp import trực tiếp giữa các module.", "✓ No circular import cycles detected.")}
                        </p>
                      )}
                    </section>

                    <section className="jewel-card">
                      <h2 style={{ margin: "0 0 8px", fontSize: 19 }}>{t("Phân bổ Đóng góp & Bus Factor", "Contributor Distribution & Bus Factor")}</h2>
                      {auditData.bus_factor.contributors > 0 ? (
                        <div style={{ display: "grid", gap: 8 }}>
                          <p className="muted" style={{ margin: 0, fontSize: 14.5 }}>
                            {t(
                              `Tổng ${auditData.bus_factor.contributors} tác giả · Tác giả chính (${auditData.bus_factor.top_author}) chiếm ${auditData.bus_factor.top_author_pct}% lịch sử commit.`,
                              `${auditData.bus_factor.contributors} contributors · Top author (${auditData.bus_factor.top_author}) accounts for ${auditData.bus_factor.top_author_pct}% of commits.`
                            )}
                          </p>
                          <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                            {auditData.bus_factor.top_authors.map((a) => (
                              <span key={a.name} className="jewel-tech-pill">
                                {a.name} · {a.commits} commits
                              </span>
                            ))}
                          </div>
                        </div>
                      ) : (
                        <p className="muted" style={{ margin: 0, fontSize: 14.5 }}>
                          {t("Dự án tải lên từ .zip / thư mục cục bộ không chứa lịch sử Git commit.", "No Git commit history present (uploaded archive/folder).")}
                        </p>
                      )}
                    </section>
                  </div>
                </>
              ) : null}
            </div>
          )}

          {/* ================================================================
              MODE 2: CROSS-REPO ARCHITECTURE BENCHMARK
             ================================================================ */}
          {mode === "benchmark" && (
            <div className="jewel-overview-stack">
              <section className="jewel-card">
                <div className="jewel-card-head">
                  <div>
                    <h2>{t("Chọn 2–5 dự án để so sánh định lượng", "Select 2–5 repositories to benchmark")}</h2>
                    <p>{t("So sánh trực tiếp điểm sức khỏe kiến trúc, mật độ liên kết phụ thuộc, độ phủ kiểm thử và rủi ro điểm nóng.", "Compare architecture score, coupling density, test ratio, cycles, and god files side by side.")}</p>
                  </div>
                  <button type="button" className="jewel-cta-btn jewel-scan-cta" disabled={benchBusy || benchIds.length < 2} onClick={runBenchmark}>
                    {benchBusy ? t("Đang tính toán...", "Benchmarking...") : t(`So sánh ${benchIds.length} dự án →`, `Compare ${benchIds.length} repos →`)}
                  </button>
                </div>

                <div style={{ display: "flex", flexWrap: "wrap", gap: 10 }}>
                  {repos.map((r) => {
                    const checked = benchIds.includes(r.id);
                    return (
                      <button
                        key={r.id}
                        type="button"
                        className="jewel-subtab"
                        aria-pressed={checked}
                        onClick={() => toggleBenchRepo(r.id)}
                        style={{ padding: "9px 14px", fontSize: 14 }}
                      >
                        {checked ? "✓ " : "+ "}
                        {r.display_name || `${r.owner}/${r.name}`}
                      </button>
                    );
                  })}
                </div>
                {benchError && <p className="notice error" style={{ marginTop: 12 }}>{benchError}</p>}
              </section>

              {benchResults.length > 0 && (
                <section className="jewel-card">
                  <div style={{ overflowX: "auto" }}>
                    <table className="jewel-feature-table">
                      <thead>
                        <tr>
                          <th>{t("DỰ ÁN", "PROJECT")}</th>
                          <th>{t("ĐIỂM / HẠNG", "SCORE")}</th>
                          <th>{t("TỆP / DÒNG", "FILES / LINES")}</th>
                          <th>{t("HÀM/LỚP", "SYMBOLS")}</th>
                          <th>{t("MẬT ĐỘ PHỤ THUỘC", "COUPLING")}</th>
                          <th>{t("TỶ LỆ TEST", "TEST %")}</th>
                          <th>{t("VÒNG LẶP / GOD FILES", "CYCLES / GOD")}</th>
                          <th>{t("BUS FACTOR", "BUS FACTOR")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {benchResults.map((b) => (
                          <tr key={b.repository_id} className="jewel-feature-row">
                            <td>
                              <Link href={`/repos/${b.repository_id}`} style={{ fontWeight: 700, color: "var(--text)" }}>
                                {b.display_name}
                              </Link>
                            </td>
                            <td>
                              <strong style={{ color: gradeColor(b.grade), fontSize: 16 }}>
                                {b.health_score}/100 ({b.grade})
                              </strong>
                            </td>
                            <td>
                              {b.metrics.files} / {b.metrics.total_lines.toLocaleString(locale)}
                            </td>
                            <td>{b.metrics.symbols}</td>
                            <td>{b.metrics.coupling_density}</td>
                            <td>{b.metrics.test_ratio_pct}%</td>
                            <td>
                              {b.circular_dependencies.length} / {b.god_files.length}
                            </td>
                            <td>{b.bus_factor.risk}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}
            </div>
          )}

          {/* ================================================================
              MODE 3: QLORA FINE-TUNING DATASET WORKBENCH (PRESERVED 100%)
             ================================================================ */}
          {mode === "qlora" && (
            <div className="jewel-overview-stack">
              <section className="jewel-card">
                <h2 style={{ margin: "0 0 6px" }}>{t("Phòng thí nghiệm Dữ liệu Huấn luyện QLoRA (JSONL)", "QLoRA Fine-Tuning Dataset Lab (JSONL)")}</h2>
                <p className="muted" style={{ margin: 0, fontSize: 15 }}>
                  {t(
                    "Dành cho nghiên cứu AI / đồ án: ghép tự động cặp [Mã nguồn thật] + [Tài liệu README] kèm trích dẫn [E1], [E2] từ 2 kho mã độc lập để tinh chỉnh (fine-tune Qwen3-4B) và đo độ chính xác trước/sau huấn luyện.",
                    "Pairs verified source code and README excerpts with [E1]/[E2] citations across 2 distinct repos to fine-tune and benchmark LLMs."
                  )}
                </p>
              </section>

              <div className="panel">
                <label style={{ margin: 0 }}>
                  {t("Tên đợt thí nghiệm", "Experiment Name")}
                  <input value={studyName} maxLength={120} onChange={(e) => setStudyName(e.target.value)} />
                </label>
              </div>

              <div className="research-slots">
                {slots.map((s, i) => {
                  const chosen = repos.find((r) => r.id === s.id);
                  return (
                    <article className="panel" key={i}>
                      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                        <p className="arc-kicker" style={{ margin: 0 }}>KHO MÃ ĐỐI CHỨNG 0{i + 1}</p>
                        <div className="import-tabs" role="tablist" style={{ margin: 0 }}>
                          <button
                            type="button"
                            role="tab"
                            aria-selected={s.mode === "existing"}
                            className={`import-tab${s.mode === "existing" ? " active" : ""}`}
                            onClick={() => slot(i, "mode", "existing")}
                            disabled={busy}
                          >
                            {t("Chọn kho đã lưu", "From Library")}
                          </button>
                          <button
                            type="button"
                            role="tab"
                            aria-selected={s.mode === "git"}
                            className={`import-tab${s.mode === "git" ? " active" : ""}`}
                            onClick={() => slot(i, "mode", "git")}
                            disabled={busy}
                          >
                            {t("Dán link GitHub", "GitHub URL")}
                          </button>
                        </div>
                      </div>

                      {s.mode === "git" ? (
                        <label>
                          {t("Link GitHub cần clone", "GitHub Repository URL")}
                          <input
                            type="url"
                            value={s.url}
                            placeholder={i === 0 ? "https://github.com/pallets/flask" : "https://github.com/pallets/click"}
                            onChange={(e) => slot(i, "url", e.target.value)}
                            disabled={busy}
                          />
                        </label>
                      ) : (
                        <label>
                          {t("Kho mã đã phân tích", "Indexed repository")}
                          <select value={s.id} onChange={(e) => slot(i, "id", e.target.value)} disabled={busy}>
                            <option value="">{t("— Chọn một kho mã —", "— Select repository —")}</option>
                            {repos.map((r) => (
                              <option key={r.id} value={r.id}>
                                {r.display_name || `${r.owner}/${r.name}`} · SHA {r.snapshot?.commit_sha.slice(0, 8)}
                              </option>
                            ))}
                          </select>
                        </label>
                      )}

                      <label>
                        {t("Tên dự án trong bộ dữ liệu", "Dataset label")}
                        <input value={s.name} maxLength={120} onChange={(e) => slot(i, "name", e.target.value)} disabled={busy} />
                      </label>
                      {chosen && s.mode === "existing" && (
                        <small className="muted">
                          {chosen.canonical_url} · SHA <code>{chosen.snapshot?.commit_sha.slice(0, 12)}</code>
                        </small>
                      )}
                    </article>
                  );
                })}
              </div>

              <div className="research-actions" style={{ display: "flex", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                <label style={{ display: "inline-flex", alignItems: "center", gap: 8, fontSize: 13.5 }}>
                  <span>{t("Chế độ mẫu:", "Dataset focus:")}</span>
                  <select
                    value={taskFocus}
                    onChange={(e) => setTaskFocus(e.target.value as "multi_task" | "code_and_description")}
                    disabled={busy}
                  >
                    <option value="multi_task">
                      {t("Đa tác vụ cho 1 Model toàn web (Hỏi đáp + Tiếp quản + Bảo mật + Luồng + Tác động)", "Multi-task Unified Model (Q&A + Onboarding + Security + Flow + Impact)")}
                    </option>
                    <option value="code_and_description">
                      {t("Cơ bản (Mã nguồn + Tài liệu README)", "Classic (Code + README pairs)")}
                    </option>
                  </select>
                </label>
                <button
                  className="primary"
                  disabled={busy || slots.some((s) => !s.name.trim() || (s.mode === "git" ? !s.url.trim() : !s.id))}
                  onClick={collect}
                >
                  {busy ? collectStatus || t("Đang thu thập…", "Collecting…") : t("Tạo tập mẫu huấn luyện từ 2 kho mã", "Generate Dataset Candidates")}
                </button>
              </div>

              {error && <p role="alert" className="notice error">{error}</p>}

              {data.length > 0 && (
                <div className="research-stats">
                  {data.map((d) => (
                    <article key={d.repository} className="panel">
                      <strong>{d.project_name}</strong>
                      <p>
                        <code>{d.commit_sha.slice(0, 12)}</code> · {d.candidates.length} {t("mẫu", "candidates")}
                      </p>
                      <small>{t("Mô tả:", "Docs:")} {d.description_files.join(", ")}</small>
                    </article>
                  ))}
                </div>
              )}

              {row && (
                <div className="panel research-review">
                  <div className="research-actions">
                    <h2>{t("Kiểm duyệt mẫu", "Review candidates")} · {approved.length}/{rows.length}</h2>
                    <button className="quiet" disabled={!two} onClick={() => downloadJsonl("reviewed-two-repositories.jsonl", approved)}>
                      {t("Xuất JSONL đã duyệt", "Export JSONL")}
                    </button>
                    <button className="primary" disabled={!two || busy} onClick={buildSplits}>
                      {t("Chia Train / Val / Test", "Build Train / Val / Test")}
                    </button>
                  </div>

                  {splitResult && (
                    <div className="panel" style={{ marginTop: 12, marginBottom: 12 }}>
                      <strong>{t("Tập dữ liệu đã chia (không rò rỉ file)", "Disjoint Splits Ready")}</strong>
                      <p className="muted">
                        Train: {splitResult.splits.train.length} · Validation: {splitResult.splits.validation.length} · Test: {splitResult.splits.test.length}
                      </p>
                      <div className="research-actions">
                        <button className="quiet" onClick={() => downloadJsonl("train.jsonl", splitResult.splits.train)}>train.jsonl</button>
                        <button className="quiet" onClick={() => downloadJsonl("validation.jsonl", splitResult.splits.validation)}>validation.jsonl</button>
                        <button className="quiet" onClick={() => downloadJsonl("test.jsonl", splitResult.splits.test)}>test.jsonl</button>
                      </div>
                    </div>
                  )}

                  <div className="research-actions">
                    <label>
                      {t("Lọc loại mẫu", "Task filter")}
                      <select value={taskFilter} onChange={(e) => { setTaskFilter(e.target.value); setSelected(0); }}>
                        <option value="all">{t("Tất cả", "All")}</option>
                        <option value="code_and_description">code_and_description</option>
                        <option value="readme_code_mismatch">readme_code_mismatch</option>
                        <option value="insufficient_evidence">insufficient_evidence</option>
                        <option value="prompt_injection">prompt_injection</option>
                      </select>
                    </label>
                    <label>
                      {t("Mẫu", "Candidate")}
                      <select value={selected} onChange={(e) => setSelected(Number(e.target.value))}>
                        {visibleRows.map((x, i) => (
                          <option key={x.id} value={i}>
                            {x.reviewed ? "✓ " : ""}{x.project_name} · {x.task_type || "code"} · {x.group}
                          </option>
                        ))}
                      </select>
                    </label>
                  </div>

                  <div className="research-pair">
                    {([
                      [row.input.source_code, "INPUT 01 / SOURCE CODE"],
                      [row.input.description, "INPUT 02 / DESCRIPTION"],
                    ] as const).map(([v, title]) => (
                      <article key={title}>
                        <small>{title}</small>
                        <strong>{v.path}:{v.line_start}–{v.line_end}</strong>
                        <pre>{v.content}</pre>
                      </article>
                    ))}
                  </div>

                  <label>
                    {t("Yêu cầu phân tích", "Instruction")}
                    <textarea rows={3} value={row.instruction} onChange={(e) => change({ instruction: e.target.value })} />
                  </label>
                  <label>
                    {t("Đáp án chuẩn (có [E1], [E2])", "Reference answer")}
                    <textarea rows={5} value={row.answer} onChange={(e) => change({ answer: e.target.value })} />
                  </label>
                  <label>
                    {t("Giấy phép đã kiểm tra", "Verified license")}
                    <input value={row.license} onChange={(e) => change({ license: e.target.value })} />
                  </label>
                  <div className="research-actions">
                    <button className="primary" disabled={!row.answer.trim() || !row.license.trim() || !/\[E1\]/.test(row.answer)} onClick={approve}>
                      {row.reviewed ? t("Bỏ duyệt", "Unapprove") : t("Duyệt mẫu này", "Approve candidate")}
                    </button>
                    <button className="quiet" disabled={selected === 0} onClick={() => setSelected((s) => s - 1)}>←</button>
                    <button className="quiet" disabled={selected >= visibleRows.length - 1} onClick={() => setSelected((s) => s + 1)}>→</button>
                  </div>
                </div>
              )}

              <div className="panel">
                <h2 style={{ margin: "0 0 8px" }}>{t("Nhập kết quả thực nghiệm (training_log.json / eval_compare.json)", "Import Real Experiment Logs")}</h2>
                <div className="research-actions">
                  <label className="quiet research-file-btn">
                    <Icon name="file" size={15} />
                    {t("Nhập training_log.json", "Import training_log.json")}
                    <input type="file" accept=".json" onChange={(e) => void handleImportArtifact(e.target.files?.[0] || null, "train_log")} />
                  </label>
                  <label className="quiet research-file-btn">
                    <Icon name="audit" size={15} />
                    {t("Nhập eval_compare.json", "Import eval_compare.json")}
                    <input type="file" accept=".json" onChange={(e) => void handleImportArtifact(e.target.files?.[0] || null, "eval")} />
                  </label>
                </div>
                {importError && <p className="notice error">{importError}</p>}
                {trainLog && (
                  <div style={{ marginTop: 12 }}>
                    <strong>{t("Log huấn luyện", "Training Log")} · Peak VRAM: {trainLog.peak_vram_mb ?? "N/A"} MB</strong>
                    <pre>{JSON.stringify(trainLog.log_history?.slice(-8) || trainLog.stats, null, 2)}</pre>
                  </div>
                )}
                {evalSummary.length > 0 && (
                  <div style={{ marginTop: 12, overflowX: "auto" }}>
                    <table className="jewel-feature-table">
                      <thead>
                        <tr>
                          <th>Model</th>
                          <th>Cases</th>
                          <th>Citation Valid (%)</th>
                          <th>Citation Recall (%)</th>
                          <th>Avg Latency (s)</th>
                        </tr>
                      </thead>
                      <tbody>
                        {evalSummary.map((r) => (
                          <tr key={r.model} className="jewel-feature-row">
                            <td><code>{r.model}</code></td>
                            <td>{r.count}</td>
                            <td>{r.citationValidRate}%</td>
                            <td>{r.meanCitationRecall}%</td>
                            <td>{r.meanSeconds}s</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </section>
  );
}
