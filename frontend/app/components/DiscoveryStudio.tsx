"use client";
import { useEffect, useState, useRef } from "react";
import { api, getToken, type AITaskResult, type Repo, type SourceLocation, type ImpactResult, type FindingItem } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { GroundedCitationText } from "./EssentialToolkitPanel";
import { messageOf } from "./WorkspaceUI";

type Note = { id: string; path: string; commit_sha: string; line_start: number; line_end: number; note: string; snippet?: string; url?: string; persisted?: boolean };
type Mode = "change" | "notes" | "improve";

export default function DiscoveryStudio({
  repo,
  location,
  onOpen,
  initialMode = "change",
}: {
  initialMode?: Mode;
  repo: Repo;
  location?: SourceLocation | null;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const t = (a: string, b: string) => (vi ? a : b);
  const sha = repo.snapshot?.commit_sha ?? "";
  const mode: Mode = initialMode;
  const [paths, setPaths] = useState<string[]>([]);
  const [target, setTarget] = useState("");
  const [depth, setDepth] = useState(2);
  const [useRange, setUseRange] = useState(false);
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
        const unique = [...new Set(r.all_paths)].sort();
        setPaths(unique);
        if (unique.length) {
          const preferred =
            unique.find((p) => /controller|service|model|server|main|api|route|auth|checkout|order/i.test(p)) ||
            unique.find((p) => /\.(py|php|ts|tsx|js|jsx|cs|java|go|rb)$/i.test(p)) ||
            unique[0];
          setTarget((prev) => (prev && unique.includes(prev) ? prev : preferred));
        }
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
            setFindingError(locale === "vi" ? "Phiên bản finding đã thay đổi; hãy tải lại dự án." : "Finding revision changed; reload the repository.");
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
            setNotes(rows.filter(x=>x.commit_sha===sha).map((x) => ({ ...x, persisted: true })));
          }
        })
        .catch(() => {});
    }
    function invalidateRequests() {
      generation.current++;
    }
    return invalidateRequests;
  }, [repo.id, sha, retry, locale]);

  useEffect(() => {
    if (location?.commit_sha === sha && location.path) {
      setTarget(location.path);
      if (location.line_start) {
        setStart(location.line_start);
        setEnd(location.line_end || location.line_start);
        setUseRange(true);
      }
      setImpact(null);
    }
  }, [location?.commit_sha, location?.path, location?.line_start, location?.line_end, sha]);

  async function run(overridePath?: string) {
    const picked = overridePath ?? target;
    if (!picked || !sha || busy) return;
    const gen = generation.current;
    setBusy(true);
    setError("");
    setImpact(null);
    setImpactAi(null);
    setDone([]);
    try {
      const r = await api.impact(
        repo.id,
        picked,
        depth,
        sha,
        useRange ? start : undefined,
        useRange ? Math.max(start, end) : undefined,
      );
      if (gen === generation.current) setImpact(r);
    } catch (e) {
      if (gen === generation.current) setError(messageOf(e, locale));
    } finally {
      if (gen === generation.current) setBusy(false);
    }
  }

  useEffect(() => {
    if (mode === "change" && target && sha && !impact && !busy && !loading) {
      void run(target);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, mode, loading]);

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
        <h2>
          {mode === "notes"
            ? t("Ghi chú & Dẫn chứng mã", "Code Notes & Bookmarks")
            : t("Phân tích tác động khi sửa mã", "Deep Change Impact Analysis")}
        </h2>
        <p className="muted">
          {mode === "notes"
            ? t(
                "Đánh dấu lại các đoạn code quan trọng, lỗi cần sửa hoặc câu hỏi cần hỏi nhóm / giảng viên — tự động lưu kèm tên tệp, số dòng, trích đoạn mã gốc và xuất file Markdown gửi cho đồng đội.",
                "Bookmark key code lines, bugs to fix, or questions for teammates — automatically saves file path, exact line snippet, and exports a clean Markdown handoff."
              )
            : t(
                "Chọn tệp (và tùy chọn khoảng dòng) để xem toàn bộ tệp phụ thuộc, điểm gọi hàm/lớp, tuyến xử lý và bảng dữ liệu có thể bị ảnh hưởng trước khi sửa.",
                "Select any file (and optional line range) to inspect dependent files, cross-file callers, affected routes, and shared DB tables before editing."
              )}{" "}
          · <code>{sha.slice(0, 12)}</code>
        </p>
      </header>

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
          <div className="studio-actions" style={{ alignItems: "flex-end", flexWrap: "wrap" }}>
            <label className="studio-field">
              {t("Độ sâu lan truyền", "Traversal depth")}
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
                  <option key={n} value={n}>{t(`${n} tầng phụ thuộc`, `${n} hops`)}</option>
                ))}
              </select>
            </label>
            <label style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 13.5, marginBottom: 8 }}>
              <input
                type="checkbox"
                checked={useRange}
                onChange={(e) => {
                  setUseRange(e.target.checked);
                  setImpact(null);
                }}
              />
              {t("Giới hạn theo khoảng dòng", "Filter by line range")}
            </label>
            {useRange && (
              <>
                <label className="studio-field" style={{ maxWidth: 110 }}>
                  {t("Từ dòng", "From")}
                  <input type="number" min={1} value={start} disabled={busy} onChange={(e) => setStart(Math.max(1, Number(e.target.value)))} />
                </label>
                <label className="studio-field" style={{ maxWidth: 110 }}>
                  {t("Đến dòng", "To")}
                  <input type="number" min={start} value={end} disabled={busy} onChange={(e) => setEnd(Math.max(start, Number(e.target.value)))} />
                </label>
              </>
            )}
            <button className="primary" type="button" disabled={!target || busy} onClick={() => void run()}>
              {busy ? t("Đang phân tích sâu…", "Analyzing…") : t("Phân tích tác động sâu", "Analyze deep impact")}
            </button>
          </div>
          <p className="muted">
            {t(
              "Phân tích tĩnh toàn diện gồm: tệp import/include ngược (BFS khử chu trình), vị trí gọi hàm/lớp từ tệp khác, tuyến/chức năng chịu tác động và bảng dữ liệu SQL dùng chung.",
              "Comprehensive static impact across reverse imports/includes, cross-file symbol call sites, affected routes, and shared SQL tables."
            )}
          </p>
          {impact && (
            <div style={{ display: "grid", gap: 14 }}>
              {/* Risk banner + plain explanation */}
              <div
                className="notice"
                style={{
                  margin: 0,
                  borderLeft: `4px solid ${
                    impact.risk_level === "high"
                      ? "#f87171"
                      : impact.risk_level === "medium"
                        ? "#fbbf24"
                        : "#2ee59d"
                  }`,
                  display: "grid",
                  gap: 6,
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <strong>
                    {t("Đánh giá tác động khi sửa", "Change impact summary")}: <code>{impact.target_path}</code>
                    {impact.line_start ? `:${impact.line_start}–${impact.line_end || impact.line_start}` : ""}
                  </strong>
                  <span
                    className="jewel-status-pill"
                    style={{
                      borderColor:
                        impact.risk_level === "high"
                          ? "rgba(248,113,113,0.55)"
                          : impact.risk_level === "medium"
                            ? "rgba(251,191,36,0.55)"
                            : "rgba(46,229,157,0.45)",
                    }}
                  >
                    {impact.risk_level === "high"
                      ? t("Rủi ro CAO · Nhiều điểm phụ thuộc", "HIGH risk")
                      : impact.risk_level === "medium"
                        ? t("Rủi ro TRUNG BÌNH · Cần kiểm thử liên quan", "MEDIUM risk")
                        : t("Rủi ro THẤP · Phạm vi cục bộ", "LOW risk")}
                  </span>
                </div>
                {(impact.risk_reasons ?? []).length > 0 && (
                  <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 4, fontSize: 14 }}>
                    {(impact.risk_reasons ?? []).map((reason, idx) => (
                      <li key={idx}>{reason}</li>
                    ))}
                  </ul>
                )}
              </div>

              {/* 4 Concrete Impact KPI Metrics */}
              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
                  gap: 10,
                  alignItems: "stretch",
                }}
              >
                {[
                  { n: impact.paths.filter((p) => p.depth === 1).length, lbl: t("Tệp gọi trực tiếp", "Direct dependents") },
                  { n: impact.paths.filter((p) => p.depth > 1).length, lbl: t("Tệp lan truyền gián tiếp", "Indirect ripple") },
                  { n: impact.affected_routes?.length ?? 0, lbl: t("Tuyến / Chức năng", "Affected routes") },
                  { n: impact.affected_tables?.length ?? 0, lbl: t("Bảng dữ liệu (DB)", "DB tables") },
                ].map((stat) => (
                  <div
                    key={stat.lbl}
                    style={{
                      padding: "10px 12px",
                      borderRadius: 10,
                      border: "1px solid var(--border)",
                      display: "grid",
                      gap: 2,
                    }}
                  >
                    <strong style={{ fontSize: 22, lineHeight: 1.1 }}>{stat.n}</strong>
                    <span className="muted" style={{ fontSize: 12.5 }}>{stat.lbl}</span>
                  </div>
                ))}
              </div>
              <div>
                <button
                  type="button"
                  className="jewel-cta-btn jewel-scan-cta"
                  disabled={impactAiBusy}
                  onClick={() => void runImpactAi()}
                >
                  {impactAiBusy ? t("AI đang phân tích...", "Assessing...") : t("AI Đánh giá rủi ro [E#]", "AI Risk Assessment [E#]")}
                </button>
              </div>

              {impactAi && (
                <div
                  style={{
                    padding: "12px 14px",
                    borderRadius: 12,
                    background: "var(--jewel-glass-soft)",
                    border: "1px solid rgba(46, 229, 157, 0.35)",
                  }}
                >
                  <GroundedCitationText result={impactAi} onOpen={onOpen} />
                </div>
              )}

              {/* 1. Symbols defined in target & Cross-file Call Sites */}
              {((impact.touched_symbols?.length ?? 0) > 0 || (impact.symbol_callers?.length ?? 0) > 0) && (
                <article className="studio-item" style={{ display: "grid", gap: 8 }}>
                  <strong>
                    {t(
                      `Hàm / Lớp bị chạm tới (${impact.touched_symbols?.length ?? 0}) & Vị trí gọi từ tệp khác (${impact.symbol_callers?.length ?? 0})`,
                      `Touched symbols (${impact.touched_symbols?.length ?? 0}) & cross-file callers (${impact.symbol_callers?.length ?? 0})`
                    )}
                  </strong>
                  {(impact.touched_symbols?.length ?? 0) > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                      {(impact.touched_symbols ?? []).map((sym) => (
                        <button
                          key={`${sym.name}:${sym.line_start}`}
                          type="button"
                          className="quiet"
                          style={{ padding: "4px 10px", fontSize: 12.5 }}
                          onClick={() => open(impact.target_path, sym.line_start, sym.line_end)}
                        >
                          {sym.kind} <strong>{sym.name}</strong> · D{sym.line_start}
                        </button>
                      ))}
                    </div>
                  )}
                  {(impact.symbol_callers?.length ?? 0) > 0 && (
                    <div style={{ display: "grid", gap: 6 }}>
                      {(impact.symbol_callers ?? []).slice(0, 12).map((c, idx) => (
                        <div
                          key={`${c.path}:${c.line}:${idx}`}
                          style={{
                            display: "grid",
                            gap: 4,
                            padding: "8px 10px",
                            borderRadius: 8,
                            border: "1px solid var(--border)",
                          }}
                        >
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                            <span>
                              <strong>{c.path}:{c.line}</strong>{" "}
                              <small className="muted">({t("gọi/dùng", "references")} <code>{c.symbol}</code>)</small>
                            </span>
                            <button type="button" className="quiet" onClick={() => open(c.path, c.line, c.line)}>
                              {t("Mở dòng code", "Open line")}
                            </button>
                          </div>
                          <code style={{ fontSize: 12.5, opacity: 0.9, whiteSpace: "pre-wrap", wordBreak: "break-word" }}>{c.snippet}</code>
                        </div>
                      ))}
                    </div>
                  )}
                </article>
              )}

              {/* 2. Affected Routes / Features */}
              {(impact.affected_routes?.length ?? 0) > 0 && (
                <article className="studio-item" style={{ display: "grid", gap: 8 }}>
                  <strong>{t(`Chức năng & Tuyến xử lý bị ảnh hưởng (${impact.affected_routes?.length})`, `Affected routes & features (${impact.affected_routes?.length})`)}</strong>
                  <div style={{ display: "grid", gap: 6 }}>
                    {(impact.affected_routes ?? []).map((rt, idx) => (
                      <div
                        key={`${rt.route}:${rt.path}:${idx}`}
                        style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}
                      >
                        <span>
                          <strong>{rt.title ? `${rt.title} · ` : ""}{rt.methods.join("/")} {rt.route}</strong>{" "}
                          <small className="muted">
                            ({rt.relation === "direct" ? t("trực tiếp trong tệp", "direct") : t("ảnh hưởng dây chuyền", "downstream")} · {rt.path}:{rt.line_start})
                          </small>
                        </span>
                        <div style={{ display: "flex", gap: 6 }}>
                          <button type="button" className="quiet" onClick={() => open(rt.path, rt.line_start, rt.line_start)}>
                            {t("Mở handler", "Open handler")}
                          </button>
                          {rt.frontend_path && (
                            <button type="button" className="quiet" onClick={() => open(rt.frontend_path!, 1, 20)}>
                              {t("Mở giao diện", "Open view")}
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </article>
              )}

              {/* 3. Affected SQL / Database Tables */}
              {(impact.affected_tables?.length ?? 0) > 0 && (
                <article className="studio-item" style={{ display: "grid", gap: 8 }}>
                  <strong>{t(`Bảng cơ sở dữ liệu chịu tác động (${impact.affected_tables?.length})`, `Affected database tables (${impact.affected_tables?.length})`)}</strong>
                  {(impact.affected_tables ?? []).map((tb) => (
                    <div
                      key={tb.table}
                      style={{ padding: "8px 10px", borderRadius: 8, border: "1px solid var(--border)", display: "grid", gap: 4 }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                        <strong><code>{tb.table}</code></strong>
                        <small>
                          {tb.writes_data ? t("Có thay đổi dữ liệu/cấu trúc: ", "Mutates data/schema: ") : t("Chỉ đọc: ", "Read-only: ")}
                          <code>{tb.target_operations.join(", ")}</code>
                        </small>
                      </div>
                      {tb.related_files.length > 0 && (
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                          <small className="muted">{t("Tệp khác dùng chung bảng:", "Other files using this table:")}</small>
                          {tb.related_files.map((rf) => (
                            <button
                              key={rf.path}
                              type="button"
                              className="quiet"
                              style={{ padding: "2px 8px", fontSize: 12 }}
                              onClick={() => open(rf.path)}
                            >
                              {rf.path} ({rf.operations.join("/")})
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </article>
              )}

              {/* 4. Actionable Regression Test Checklist */}
              {(impact.test_checklist?.length ?? 0) > 0 && (
                <article className="studio-item" style={{ display: "grid", gap: 6 }}>
                  <strong>{t("Danh sách kiểm thử bắt buộc trước khi chốt sửa mã", "Required regression test checklist")}</strong>
                  <ol style={{ margin: 0, paddingLeft: 20, display: "grid", gap: 4, fontSize: 14 }}>
                    {(impact.test_checklist ?? []).map((step, i) => (
                      <li key={i}>{step}</li>
                    ))}
                  </ol>
                </article>
              )}

              {/* 5. Reverse Dependency Chains */}
              {impact.paths.length > 0 ? (
                <div style={{ display: "grid", gap: 8 }}>
                  <strong>{t(`Chuỗi tệp phụ thuộc bị lan truyền (${impact.paths.length})`, `Affected dependent files (${impact.paths.length})`)}</strong>
                  {impact.paths.map((p) => (
                    <article className="studio-item" key={p.affected_path} style={{ display: "grid", gap: 6 }}>
                      <label style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                        <input type="checkbox" checked={done.includes(p.affected_path)} onChange={() => toggle(p.affected_path)} />
                        <span>{t("Đã rà soát & kiểm thử tệp này", "Reviewed & tested")}</span>
                      </label>
                      <strong style={{ fontSize: 15 }}>{p.affected_path}</strong>
                      <small className="muted">
                        {p.depth === 1 ? t("Phụ thuộc trực tiếp", "Direct") : t(`Lan truyền bậc ${p.depth}`, `Indirect (${p.depth} hops)`)}
                        {p.edge_kind ? ` · [${p.edge_kind}]` : ""}: <code>{p.path.join(" → ")}</code>
                      </small>
                      <div>
                        <button type="button" className="quiet" onClick={() => open(p.affected_path)}>
                          {t("Mở mã nguồn", "Open source")}
                        </button>
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>
                  {t(
                    "Chưa ghi nhận tệp phụ thuộc ngược nào trong phạm vi tĩnh — hãy kiểm tra thêm các tuyến, bảng dữ liệu và vị trí gọi ở trên.",
                    "No reverse file dependents found statically — check the routes, tables, and call sites above."
                  )}
                </p>
              )}
            </div>
          )}
        </>
      )}

      {mode === "notes" && (
        <div style={{ display: "grid", gap: 12 }}>
          <div className="notice" style={{ margin: 0, display: "grid", gap: 6 }}>
            <strong>{t("Tác dụng của Ghi chú & Dẫn chứng mã:", "What you can do here:")}</strong>
            <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 4, fontSize: 13.5 }}>
              <li>{t("Đánh dấu đoạn code quan trọng hoặc nghi ngờ lỗi (tự động chép kèm trích đoạn mã thật tại đúng dòng).", "Bookmark critical lines or suspected bugs with an automatically verified code excerpt.")}</li>
              <li>{t("Lưu câu hỏi nghiệp vụ gửi đồng đội / giảng viên để review đúng vị trí code, không cần chụp ảnh màn hình.", "Record questions for teammates or advisors tied directly to file + line range.")}</li>
              <li>{t("Xuất toàn bộ danh sách ghi chú thành 1 tệp Markdown (.md) hoàn chỉnh để bàn giao dự án.", "Export all notes into a clean Markdown (.md) handoff document in one click.")}</li>
            </ul>
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            {[
              {
                label: t("Mẫu 1: Đánh dấu lỗi cần sửa", "Template: Bug to fix"),
                text: t("[Cần sửa] Đoạn mã này cần kiểm tra xử lý trường hợp dữ liệu rỗng / vượt giới hạn trước khi lưu.", "[Fix needed] Verify empty/overflow edge-case handling before saving."),
              },
              {
                label: t("Mẫu 2: Câu hỏi cho nhóm / giảng viên", "Template: Team question"),
                text: t("[Cần xác nhận] Quy tắc nghiệp vụ tại đoạn mã này nên xử lý thế nào khi người dùng gửi thiếu tham số?", "[Confirm] How should this business rule behave when parameters are missing?"),
              },
              {
                label: t("Mẫu 3: Ghi chú bàn giao người mới", "Template: Onboarding note"),
                text: t("[Bàn giao] Đây là điểm xử lý chính của chức năng — cần đọc tệp này trước khi chỉnh sửa luồng dữ liệu.", "[Handoff] Core entry point for this feature — read before modifying data flow."),
              },
            ].map((tpl) => (
              <button key={tpl.label} type="button" className="quiet" onClick={() => setNote(tpl.text)} style={{ fontSize: 12.5 }}>
                + {tpl.label}
              </button>
            ))}
          </div>

          <div className="studio-actions">
            <label className="studio-field">
              {t("Từ dòng", "From line")}
              <input type="number" min={1} value={start} disabled={busy} onChange={(e) => setStart(Math.max(1, Number(e.target.value)))} />
            </label>
            <label className="studio-field">
              {t("Đến dòng", "To line")}
              <input type="number" min={start} value={end} disabled={busy} onChange={(e) => setEnd(Math.max(start, Number(e.target.value)))} />
            </label>
          </div>
          <label className="studio-field">
            {t("Nội dung ghi chú / câu hỏi cho nhóm", "Note or question for teammates")}
            <textarea
              value={note}
              maxLength={2000}
              placeholder={t("Ví dụ: Cần kiểm tra lại câu lệnh trừ tồn kho ở dòng 15–22 tránh ra số âm...", "Example: Check stock deduction on lines 15–22 for negative values...")}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
          <div className="studio-actions">
            <button type="button" className="primary" disabled={!target || !note.trim() || busy} onClick={() => void addNote()}>
              {t("Lưu ghi chú kèm trích đoạn code", "Save note with code snippet")}
            </button>
            <button type="button" className="quiet" disabled={!notes.length} onClick={exportNotes}>
              {t(`Xuất file Markdown gửi nhóm (${notes.length})`, `Export Markdown (${notes.length})`)}
            </button>
          </div>
          <p className="muted" style={{ margin: 0 }}>
            {getToken()
              ? t("Ghi chú được kiểm chứng đúng dòng mã và lưu vĩnh viễn theo tài khoản & phiên bản dự án.", "Notes are line-validated and persisted per account & repository snapshot.")
              : t("Chế độ khách: ghi chú giữ trong phiên làm việc; đăng nhập để lưu vào cơ sở dữ liệu.", "Guest mode: notes stay in session; sign in to persist to database.")}
          </p>
          {notes.length === 0 ? (
            <p className="muted" style={{ margin: 0 }}>
              {t("Chưa có ghi chú nào cho phiên bản này. Chọn 1 mẫu phía trên hoặc nhập nội dung rồi bấm Lưu.", "No notes yet for this snapshot. Pick a template above or type a note and click Save.")}
            </p>
          ) : (
            notes.map((n) => (
              <article className="studio-item" key={n.id} style={{ display: "grid", gap: 6 }}>
                <strong>
                  {n.path}:{n.line_start}–{n.line_end}
                </strong>
                <p className="studio-note" style={{ margin: 0 }}>{n.note}</p>
                {n.snippet && <pre style={{ maxHeight: 140, overflow: "auto", margin: 0 }}>{n.snippet}</pre>}
                <div className="studio-actions">
                  <button type="button" className="quiet" onClick={() => open(n.path, n.line_start, n.line_end)}>
                    {t("Mở đúng dòng code", "Open code lines")}
                  </button>
                  <button type="button" className="quiet" onClick={() => void removeNote(n)}>
                    {t("Xóa ghi chú", "Remove")}
                  </button>
                </div>
              </article>
            ))
          )}
        </div>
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
