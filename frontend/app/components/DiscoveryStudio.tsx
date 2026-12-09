"use client";
import { useEffect, useState, useRef } from "react";
import { api, getToken, type AITaskResult, type Repo, type SourceLocation, type ImpactResult, type FindingItem } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { GroundedCitationText } from "./EssentialToolkitPanel";
import { messageOf } from "./WorkspaceUI";

type Note = { id: string; path: string; commit_sha: string; line_start: number; line_end: number; note: string; snippet?: string; url?: string; persisted?: boolean };
type Mode = "change" | "notes" | "improve";

export default function DiscoveryStudio({ repo, onOpen }: { repo: Repo; onOpen?: (source: SourceLocation) => void }) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const t = (a: string, b: string) => (vi ? a : b);
  const sha = repo.snapshot?.commit_sha ?? "";
  const [mode, setMode] = useState<Mode>("change");
  const [paths, setPaths] = useState<string[]>([]);
  const [target, setTarget] = useState("");
  const [depth, setDepth] = useState(2);
  const [impact, setImpact] = useState<ImpactResult | null>(null);
  const [findings, setFindings] = useState<FindingItem[]>([]);
  const [notes, setNotes] = useState<Note[]>([]);
  const [start, setStart] = useState(1);
  const [end, setEnd] = useState(1);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [findingError, setFindingError] = useState("");
  const [retry, setRetry] = useState(0);
  const [done, setDone] = useState<string[]>([]);
  const [impactAi, setImpactAi] = useState<AITaskResult | null>(null);
  const [impactAiBusy, setImpactAiBusy] = useState(false);
  const generation = useRef(0);
  const nextId = useRef(0);

  useEffect(() => {
    const gen = ++generation.current;
    setPaths([]);
    setTarget("");
    setImpact(null);
    setImpactAi(null);
    setNotes([]);
    setDone([]);
    setFindings([]);
    setError("");
    setFindingError("");
    setLoading(true);
    setBusy(false);
    setNote("");
    setStart(1);
    setEnd(1);
    if (!sha) {
      setLoading(false);
      return;
    }
    api
      .graph(repo.id, sha)
      .then((r) => {
        if (gen !== generation.current) return;
        if (r.snapshot_sha !== sha) throw new Error("Snapshot mismatch");
        setPaths([...new Set(r.all_paths)].sort());
        setLoading(false);
      })
      .catch((e) => {
        if (gen === generation.current) {
          setError(messageOf(e, locale));
          setLoading(false);
        }
      });
    api
      .findings(repo.id)
      .then((r) => {
        if (gen === generation.current) {
          setFindings(r.filter((f) => f.commit_sha === sha));
          if (r.some((f) => f.commit_sha !== sha)) {
            setFindingError(t("Phiên bản finding đã thay đổi; hãy tải lại dự án.", "Finding revision changed; reload the repository."));
          }
        }
      })
      .catch((e) => {
        if (gen === generation.current) setFindingError(messageOf(e, locale));
      });
    if (getToken()) {
      api
        .listNotes(repo.id)
        .then((rows) => {
          if (gen === generation.current) {
            setNotes(rows.map((x) => ({ ...x, persisted: true })));
          }
        })
        .catch(() => {});
    }
    return () => {
      generation.current++;
    };
  }, [repo.id, sha, retry, locale]);

  async function run() {
    if (!target || !sha || busy) return;
    const gen = generation.current;
    setBusy(true);
    setError("");
    setImpact(null);
    setDone([]);
    try {
      const r = await api.impact(repo.id, target, depth, sha);
      if (gen === generation.current) setImpact(r);
    } catch (e) {
      if (gen === generation.current) setError(messageOf(e, locale));
    } finally {
      if (gen === generation.current) setBusy(false);
    }
  }

  async function runImpactAi() {
    if (!target || !sha || impactAiBusy) return;
    setImpactAiBusy(true);
    try {
      const res = await api.aiTask(repo.id, {
        task: "impact_explain",
        target_path: target,
        lang: locale,
        commit_sha: sha,
      });
      setImpactAi(res);
    } catch (e) {
      setError(messageOf(e, locale));
    } finally {
      setImpactAiBusy(false);
    }
  }

  async function addNote(path = target, a = start, b = end, body = note) {
    if (!path || !sha || busy) return;
    const gen = generation.current;
    setBusy(true);
    setError("");
    try {
      if (getToken()) {
        const saved = await api.createNote(repo.id, { commit_sha: sha, path, line_start: a, line_end: b, note: body.slice(0, 2000) });
        if (gen === generation.current) {
          setNotes((prev) => [{ ...saved, persisted: true }, ...prev]);
          setNote("");
        }
      } else {
        const file = await api.file(repo.id, path, sha);
        if (file.commit_sha !== sha || file.path !== path || !Number.isInteger(a) || !Number.isInteger(b) || a < 1 || b < a || b > file.line_count) {
          throw new Error(t("Dòng hoặc snapshot không hợp lệ.", "Invalid line range or snapshot."));
        }
        if (gen === generation.current) {
          setNotes((prev) => [
            { id: `local-${++nextId.current}`, path, commit_sha: sha, line_start: a, line_end: b, note: body.slice(0, 2000), persisted: false },
            ...prev,
          ]);
          setNote("");
        }
      }
    } catch (e) {
      if (gen === generation.current) setError(messageOf(e, locale));
    } finally {
      if (gen === generation.current) setBusy(false);
    }
  }

  async function removeNote(n: Note) {
    if (n.persisted && getToken()) {
      try {
        await api.deleteNote(repo.id, n.id);
      } catch (e) {
        setError(messageOf(e, locale));
        return;
      }
    }
    setNotes((p) => p.filter((x) => x.id !== n.id));
  }

  function exportNotes() {
    const text = [
      `# Evidence notebook — ${repo.owner}/${repo.name}`,
      `Snapshot: ${sha}`,
      "Notes are user-authored; source ranges were validated against the snapshot.",
      ...notes.map((n) => `\n## ${n.path}:${n.line_start}-${n.line_end}\n\nSHA: ${n.commit_sha}\n${n.url ? `URL: ${n.url}\n` : ""}\n${n.note}${n.snippet ? `\n\n\`\`\`\n${n.snippet}\n\`\`\`` : ""}`),
    ].join("\n\n");
    const href = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
    const link = document.createElement("a");
    link.href = href;
    link.download = `${repo.name}-evidence-notebook.md`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(href), 1000);
  }

  const open = (path: string, line_start?: number | null, line_end?: number | null) =>
    onOpen?.({ path, commit_sha: sha, line_start, line_end });
  const toggle = (key: string) => setDone((p) => (p.includes(key) ? p.filter((x) => x !== key) : [...p, key]));
  const sorted = [...findings].sort(
    (a, b) => ({ high: 0, medium: 1, info: 2 }[a.severity] - { high: 0, medium: 1, info: 2 }[b.severity]) || a.title.localeCompare(b.title)
  );

  return (
    <section className="panel discovery-studio">
      <header>
        <div className="studio-kicker">DISCOVERY WORKSPACE</div>
        <h2>{t("Không gian nghiên cứu", "Discovery studio")}</h2>
        <p className="muted">
          {t("Kiểm tra trước khi thay đổi, lưu bằng chứng và lập kế hoạch cải tiến.", "Check before changing, collect evidence and plan improvements.")} · <code>{sha.slice(0, 12)}</code>
        </p>
      </header>

      <div className="studio-tabs" role="group" aria-label="Discovery modes">
        {(
          [
            ["change", "Change Lab"],
            ["notes", t("Sổ tay dẫn chứng", "Evidence Notebook")],
            ["improve", t("Kế hoạch cải tiến", "Improvement Planner")],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            type="button"
            className="quiet"
            aria-pressed={mode === id}
            disabled={busy}
            onClick={() => {
              setMode(id);
              setError("");
            }}
          >
            {label}
          </button>
        ))}
      </div>

      {error && (
        <div role="alert" className="notice error">
          {error}{" "}
          <button type="button" className="quiet" onClick={() => setRetry((v) => v + 1)}>
            {t("Tải lại", "Reload")}
          </button>
        </div>
      )}

      {mode !== "improve" && (
        <>
          <label className="studio-field">
            {t("Chọn tệp trong snapshot", "Select a snapshot file")}
            <select
              value={target}
              disabled={busy || loading}
              onChange={(e) => {
                setTarget(e.target.value);
                setImpact(null);
                setDone([]);
              }}
            >
              <option value="">{loading ? t("Đang tải…", "Loading…") : t("Chọn tệp", "Select file")}</option>
              {paths.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
          {!loading && !paths.length && <p>{t("Không có đường dẫn trong dữ liệu graph trả về.", "No paths returned by graph data.")}</p>}
        </>
      )}

      {mode === "change" && (
        <>
          <div className="studio-actions">
            <label className="studio-field">
              {t("Độ sâu", "Depth")}
              <select
                value={depth}
                disabled={busy}
                onChange={(e) => {
                  setDepth(Number(e.target.value));
                  setImpact(null);
                  setDone([]);
                }}
              >
                {[1, 2, 3, 4].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </select>
            </label>
            <button className="primary" type="button" disabled={!target || busy} onClick={run}>
              {busy ? t("Đang phân tích…", "Analyzing…") : t("Phân tích tác động", "Analyze impact")}
            </button>
          </div>
          <p className="muted">
            {t(
              "Duyệt dependency ngược (reverse BFS), khử chu trình, mỗi tệp một đường ngắn nhất. Không khẳng định chắc chắn lỗi runtime.",
              "Reverse dependency traversal (BFS) with cycle detection and shortest path per file. No runtime guarantee."
            )}
          </p>
          {impact && (
            <>
              <div className="studio-metrics">
                <div>
                  <strong>{impact.paths.filter((p) => p.depth === 1).length}</strong>
                  <span>{t("Trực tiếp", "Direct")}</span>
                </div>
                <div>
                  <strong>{impact.paths.filter((p) => p.depth > 1).length}</strong>
                  <span>{t("Gián tiếp", "Indirect")}</span>
                </div>
                <button
                  type="button"
                  className="jewel-cta-btn jewel-scan-cta"
                  disabled={impactAiBusy}
                  onClick={() => void runImpactAi()}
                >
                  {impactAiBusy ? t("AI đang đánh giá...", "Assessing...") : t("AI Đánh giá rủi ro [E#]", "AI Risk Assessment [E#]")}
                </button>
              </div>
              {impactAi && (
                <div
                  style={{
                    padding: "12px 14px",
                    borderRadius: 12,
                    background: "var(--jewel-glass-soft)",
                    border: "1px solid rgba(46, 229, 157, 0.35)",
                    marginBottom: 12,
                  }}
                >
                  <GroundedCitationText result={impactAi} onOpen={onOpen} />
                </div>
              )}
              {!impact.paths.length && <p>{t("Không có phụ thuộc ngược trong đồ thị đã lập chỉ mục.", "No reverse dependencies in the indexed graph.")}</p>}
              {impact.paths.map((p) => (
                <article className="studio-item" key={p.affected_path}>
                  <label>
                    <input type="checkbox" checked={done.includes(p.affected_path)} onChange={() => toggle(p.affected_path)} />{" "}
                    {t("Đã rà soát & lên kế hoạch test", "Reviewed & planned tests")}
                  </label>
                  <strong>{p.affected_path}</strong>
                  <small>
                    {p.depth === 1 ? t("Phụ thuộc trực tiếp", "Direct importer") : t(`Phụ thuộc gián tiếp (${p.depth} bước)`, `Indirect (${p.depth} hops)`)}:{" "}
                    <code>{p.path.join(" → ")}</code>
                  </small>
                  <button type="button" className="quiet" onClick={() => open(p.affected_path)}>
                    {t("Mở mã nguồn", "Open source")}
                  </button>
                </article>
              ))}
            </>
          )}
        </>
      )}

      {mode === "notes" && (
        <>
          <div className="studio-actions">
            <label className="studio-field">
              {t("Dòng đầu", "First line")}
              <input type="number" min={1} value={start} disabled={busy} onChange={(e) => setStart(Number(e.target.value))} />
            </label>
            <label className="studio-field">
              {t("Dòng cuối", "Last line")}
              <input type="number" min={1} value={end} disabled={busy} onChange={(e) => setEnd(Number(e.target.value))} />
            </label>
          </div>
          <label className="studio-field">
            {t("Ghi chú cá nhân", "Personal note")}
            <textarea value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} />
          </label>
          <div className="studio-actions">
            <button type="button" className="primary" disabled={!target || busy} onClick={() => void addNote()}>
              {t("Kiểm tra và lưu dẫn chứng", "Validate and save evidence")}
            </button>
            <button type="button" className="quiet" disabled={!notes.length} onClick={exportNotes}>
              {t("Xuất Markdown", "Export Markdown")}
            </button>
          </div>
          <p className="muted">
            {getToken()
              ? t("Đã đăng nhập: ghi chú được kiểm chứng phạm vi dòng và lưu riêng theo tài khoản & repository.", "Signed in: notes are line-validated and persisted per user & repository.")
              : t("Chế độ khách: ghi chú giữ trong phiên làm việc; đăng nhập để lưu vào cơ sở dữ liệu.", "Guest mode: notes stay in session; sign in to persist to database.")}
          </p>
          {notes.map((n) => (
            <article className="studio-item" key={n.id}>
              <strong>
                {n.path}:{n.line_start}–{n.line_end}
              </strong>
              <p className="studio-note">{n.note}</p>
              {n.snippet && <pre style={{ maxHeight: 140, overflow: "auto" }}>{n.snippet}</pre>}
              <div className="studio-actions">
                <button type="button" className="quiet" onClick={() => open(n.path, n.line_start, n.line_end)}>
                  {t("Mở dẫn chứng", "Open evidence")}
                </button>
                <button type="button" className="quiet" onClick={() => void removeNote(n)}>
                  {t("Bỏ ghi chú", "Remove")}
                </button>
              </div>
            </article>
          ))}
        </>
      )}

      {mode === "improve" && (
        <>
          <p className="muted">
            {t(
              "Ưu tiên theo severity & bằng chứng tĩnh thật. Chỉ đề xuất kế hoạch cải tiến và kiểm thử; không tự sửa code.",
              "Prioritized by real static findings. Suggests improvement plan, risks and tests; no automatic code edits."
            )}
          </p>
          {findingError && <p role="alert">{findingError}</p>}
          {!sorted.length && <p>{t("Chưa có finding đúng snapshot được trả về.", "No findings for the selected snapshot returned yet.")}</p>}
          {sorted.map((f) => (
            <article className="studio-item" key={f.id}>
              <small>
                {f.severity.toUpperCase()} · {f.meta?.priority || "P1"} · {f.kind}
              </small>
              <strong>{f.title}</strong>
              <p>{f.description}</p>
              {f.meta?.improvement_plan && (
                <p className="muted">
                  <strong>{t("Hướng cải tiến:", "Plan:")}</strong> {f.meta.improvement_plan}
                </p>
              )}
              {f.meta?.risk && (
                <p className="muted">
                  <strong>{t("Rủi ro:", "Risk:")}</strong> {f.meta.risk}
                </p>
              )}
              {Array.isArray(f.meta?.recommended_tests) && f.meta.recommended_tests.length > 0 && (
                <p className="muted">
                  <strong>{t("Kiểm thử đề xuất:", "Tests:")}</strong> {f.meta.recommended_tests.join("; ")}
                </p>
              )}
              <label>
                <input type="checkbox" checked={done.includes(f.id)} onChange={() => toggle(f.id)} />{" "}
                {t("Đã rà soát quy tắc và lên kế hoạch test", "Reviewed rule and planned tests")}
              </label>
              {f.evidence_path && (
                <div className="studio-actions">
                  <button type="button" className="quiet" onClick={() => open(f.evidence_path!, f.line_start, f.line_end)}>
                    {t("Mở nguồn", "Open source")}
                  </button>
                  {!!f.line_start && (
                    <button
                      type="button"
                      className="quiet"
                      disabled={busy}
                      onClick={() => void addNote(f.evidence_path!, f.line_start!, f.line_end ?? f.line_start!, f.title)}
                    >
                      {t("Lưu vào sổ tay", "Save to notebook")}
                    </button>
                  )}
                </div>
              )}
            </article>
          ))}
        </>
      )}
    </section>
  );
}
