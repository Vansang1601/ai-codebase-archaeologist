"use client";
import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api, type Repo } from "../../lib/api";
import type { Candidate, ResearchResult, SplitPreviewResult } from "../../lib/research";
import { useI18n } from "../../lib/i18n";
import { messageOf } from "../components/WorkspaceUI";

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

  const [studyName, setStudyName] = useState("Archaeologist-AI-v1-Flask-Click");
  const [repos, setRepos] = useState<Repo[]>([]);
  const [slots, setSlots] = useState([
    { id: "", name: "Flask" },
    { id: "", name: "Click" },
  ]);
  const [data, setData] = useState<ResearchResult[]>([]);
  const [rows, setRows] = useState<Candidate[]>([]);
  const [selected, setSelected] = useState(0);
  const [taskFilter, setTaskFilter] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [signed, setSigned] = useState(false);
  const [loaded, setLoaded] = useState(false);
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
          if (alive) setRepos(r.filter((x) => x.snapshot && !x.deleted_at));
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

  function slot(i: number, k: "id" | "name", v: string) {
    setSlots((p) => p.map((x, j) => (i === j ? { ...x, [k]: v } : x)));
    setRows([]);
    setData([]);
    setSplitResult(null);
    setSelected(0);
  }

  async function collect() {
    setBusy(true);
    setError("");
    setRows([]);
    setData([]);
    setSplitResult(null);
    try {
      if (slots[0].id === slots[1].id) {
        throw new Error(t("Chọn hai repository khác nhau.", "Select two different repositories."));
      }
      const results = await Promise.all(
        slots.map((s) => {
          const repo = repos.find((r) => r.id === s.id);
          if (!repo?.snapshot || !s.name.trim()) {
            throw new Error(t("Thiếu tên hoặc snapshot.", "Missing name or snapshot."));
          }
          return api.researchCandidates(repo.id, repo.snapshot.commit_sha, s.name.trim());
        })
      );
      setData(results);
      setRows(results.flatMap((r) => r.candidates));
      setSelected(0);
    } catch (e) {
      setError(messageOf(e, locale));
    } finally {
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

  return (
    <section className="wrap resource-page research-workspace">
      <div className="research-head">
        <p className="arc-kicker">RESEARCH WORKBENCH / 01</p>
        <h1>{t("Phòng nghiên cứu AI", "AI Research Workbench")}</h1>
        <p>
          {t(
            "Hai kho mã. Hai đầu vào (Mã nguồn + Tài liệu mô tả). Một mô hình LLM (Qwen3-4B QLoRA). Dữ liệu thật, SHA cố định và kiểm duyệt thủ công.",
            "Two repositories. Two input sources (Source Code + Description). One LLM (Qwen3-4B QLoRA). Real snapshots and human-reviewed answers."
          )}
        </p>
      </div>

      {!loaded ? (
        <p>{t("Đang kiểm tra tài khoản…", "Checking account…")}</p>
      ) : !signed ? (
        <div className="panel">
          <h2>{t("Đăng nhập để chuẩn bị dữ liệu", "Sign in to prepare data")}</h2>
          <Link className="primary" href="/login">
            {t("Đăng nhập", "Sign in")}
          </Link>
        </div>
      ) : (
        <>
          <div className="panel" style={{ marginBottom: 16 }}>
            <label>
              {t("Tên đợt nghiên cứu / thí nghiệm", "Study / Experiment Name")}
              <input value={studyName} maxLength={120} onChange={(e) => setStudyName(e.target.value)} />
            </label>
          </div>

          <div className="research-slots">
            {slots.map((s, i) => {
              const chosen = repos.find((r) => r.id === s.id);
              return (
                <article className="panel" key={i}>
                  <p className="arc-kicker">REPOSITORY 0{i + 1}</p>
                  <label>
                    {t("Tên nghiên cứu", "Study name")}
                    <input
                      value={s.name}
                      maxLength={120}
                      onChange={(e) => slot(i, "name", e.target.value)}
                      disabled={busy}
                    />
                  </label>
                  <label>
                    {t("Kho mã đã phân tích", "Indexed repository")}
                    <select value={s.id} onChange={(e) => slot(i, "id", e.target.value)} disabled={busy}>
                      <option value="">{t("Chọn repository", "Select repository")}</option>
                      {repos.map((r) => (
                        <option key={r.id} value={r.id}>
                          {r.display_name || `${r.owner}/${r.name}`} · {r.snapshot?.commit_sha.slice(0, 8)}
                        </option>
                      ))}
                    </select>
                  </label>
                  {chosen && (
                    <small>
                      {chosen.canonical_url} · SHA <code>{chosen.snapshot?.commit_sha.slice(0, 12)}</code>
                    </small>
                  )}
                </article>
              );
            })}
          </div>

          <div className="research-actions">
            <button
              className="primary"
              disabled={busy || slots.some((s) => !s.id || !s.name.trim())}
              onClick={collect}
            >
              {busy ? t("Đang thu thập…", "Collecting…") : t("Tạo mẫu từ hai kho mã", "Prepare both repositories")}
            </button>
            <Link className="quiet" href="/#analyze">
              {t("Phân tích kho mã mới", "Analyze new repository")}
            </Link>
          </div>

          {error && (
            <p role="alert" className="notice error">
              {error}
            </p>
          )}

          {data.length > 0 && (
            <div className="research-stats">
              {data.map((d) => (
                <article key={d.repository} className="panel">
                  <strong>{d.project_name}</strong>
                  <p>
                    <code>{d.commit_sha.slice(0, 12)}</code> · {d.candidates.length} {t("mẫu", "candidates")}
                  </p>
                  <small>
                    {t("Mô tả:", "Description:")} {d.description_files.join(", ")}
                  </small>
                  <p>
                    {t("Tệp giấy phép:", "License files:")} {d.license_files.join(", ") || t("chưa tìm thấy", "not found")}
                  </p>
                </article>
              ))}
            </div>
          )}

          {row && (
            <div className="panel research-review">
              <div className="research-actions">
                <h2>
                  {t("Kiểm duyệt dữ liệu", "Review dataset")} · {approved.length}/{rows.length}
                </h2>
                <button
                  className="quiet"
                  disabled={!two}
                  onClick={() => downloadJsonl("reviewed-two-repositories.jsonl", approved)}
                >
                  {t("Xuất JSONL đã duyệt", "Export reviewed JSONL")}
                </button>
                <button className="primary" disabled={!two || busy} onClick={buildSplits}>
                  {t("Chia Train / Val / Test", "Build Train / Val / Test Splits")}
                </button>
              </div>

              {splitResult && (
                <div className="panel" style={{ marginTop: 12, marginBottom: 12 }}>
                  <strong>{t("Tập dữ liệu đã chia (không rò rỉ file)", "Disjoint Dataset Splits Ready")}</strong>
                  <p className="muted">
                    Train: {splitResult.splits.train.length} · Validation: {splitResult.splits.validation.length} · Test:{" "}
                    {splitResult.splits.test.length}
                  </p>
                  <div className="research-actions">
                    <button className="quiet" onClick={() => downloadJsonl("train.jsonl", splitResult.splits.train)}>
                      train.jsonl
                    </button>
                    <button
                      className="quiet"
                      onClick={() => downloadJsonl("validation.jsonl", splitResult.splits.validation)}
                    >
                      validation.jsonl
                    </button>
                    <button className="quiet" onClick={() => downloadJsonl("test.jsonl", splitResult.splits.test)}>
                      test.jsonl
                    </button>
                  </div>
                </div>
              )}

              <p className="muted">
                {t(
                  "Chỉ xuất khi cả hai kho có mẫu được duyệt (>=3 tệp nguồn mỗi kho để chia split). Mẫu chưa duyệt không phải ground truth.",
                  "Export requires reviewed examples from both repositories (>=3 source files per repo for splits). Unreviewed candidates are not ground truth."
                )}
              </p>

              <div className="research-actions">
                <label>
                  {t("Lọc loại mẫu", "Task filter")}
                  <select
                    value={taskFilter}
                    onChange={(e) => {
                      setTaskFilter(e.target.value);
                      setSelected(0);
                    }}
                  >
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
                        {x.reviewed ? "✓ " : ""}
                        {x.project_name} · {x.task_type || "code"} · {x.group}
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              <div className="research-pair">
                {(
                  [
                    [row.input.source_code, "INPUT 01 / SOURCE CODE"],
                    [row.input.description, "INPUT 02 / DESCRIPTION"],
                  ] as const
                ).map(([v, title]) => (
                  <article key={title}>
                    <small>{title}</small>
                    <strong>
                      {v.path}:{v.line_start}–{v.line_end}
                    </strong>
                    <pre>{v.content}</pre>
                  </article>
                ))}
              </div>

              <label>
                {t("Yêu cầu phân tích", "Instruction")}
                <textarea rows={3} value={row.instruction} onChange={(e) => change({ instruction: e.target.value })} />
              </label>
              <label>
                {t("Đáp án chuẩn (có [E1], [E2] khi phù hợp)", "Reference answer (cite [E1], [E2] where supported)")}
                <textarea rows={6} value={row.answer} onChange={(e) => change({ answer: e.target.value })} />
              </label>
              <label>
                {t("Giấy phép đã kiểm tra (SPDX hoặc điều khoản)", "Verified license / terms")}
                <input value={row.license} onChange={(e) => change({ license: e.target.value })} />
              </label>
              <div className="research-actions">
                <button
                  className="primary"
                  disabled={!row.answer.trim() || !row.license.trim() || !/\[E1\]/.test(row.answer)}
                  onClick={approve}
                >
                  {row.reviewed
                    ? t("Bỏ duyệt", "Unapprove")
                    : t("Tôi đã kiểm chứng và có quyền sử dụng", "I verified evidence and usage rights")}
                </button>
                <button className="quiet" disabled={selected === 0} onClick={() => setSelected((s) => s - 1)}>
                  ←
                </button>
                <button
                  className="quiet"
                  disabled={selected >= visibleRows.length - 1}
                  onClick={() => setSelected((s) => s + 1)}
                >
                  →
                </button>
              </div>
            </div>
          )}

          <div className="panel" style={{ marginTop: 20 }}>
            <p className="arc-kicker">TRAINING & EVALUATION REGISTRY</p>
            <h2>{t("Cấu hình QLoRA & Kết quả thực nghiệm", "QLoRA Configuration & Experiment Results")}</h2>
            <p className="muted">
              {t(
                "Thông số khởi đầu cho Qwen/Qwen3-4B (NF4 4-bit, LoRA r=16, alpha=32, lr=1e-4, batch=1, grad_accum=8, seed=42 -> Ollama archaeologist-ai:v1). Không tạo metric giả; nhập log thật từ train_lora.py và evaluate_model.py để xem.",
                "Baseline config for Qwen/Qwen3-4B (NF4 4-bit, LoRA r=16, alpha=32, lr=1e-4, batch=1, grad_accum=8, seed=42 -> Ollama archaeologist-ai:v1). No simulated metrics; import real logs from train_lora.py and evaluate_model.py."
              )}
            </p>
            <div className="research-actions">
              <label className="quiet">
                {t("Nhập training_log.json", "Import training_log.json")}
                <input
                  type="file"
                  accept=".json"
                  onChange={(e) => void handleImportArtifact(e.target.files?.[0] || null, "train_log")}
                />
              </label>
              <label className="quiet">
                {t("Nhập eval_compare.json", "Import eval_compare.json")}
                <input
                  type="file"
                  accept=".json"
                  onChange={(e) => void handleImportArtifact(e.target.files?.[0] || null, "eval")}
                />
              </label>
            </div>
            {importError && <p className="notice error">{importError}</p>}
            {trainLog && (
              <div style={{ marginTop: 12 }}>
                <strong>
                  {t("Log huấn luyện thực tế", "Real Training Log")} · Peak VRAM: {trainLog.peak_vram_mb ?? "N/A"} MB
                </strong>
                <pre>{JSON.stringify(trainLog.log_history?.slice(-8) || trainLog.stats, null, 2)}</pre>
              </div>
            )}
            {evalSummary.length > 0 && (
              <div style={{ marginTop: 12 }}>
                <strong>{t("So sánh mô hình trước & sau Fine-tuning", "Before vs After Fine-Tuning Comparison")}</strong>
                <table>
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
                      <tr key={r.model}>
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
        </>
      )}
    </section>
  );
}
