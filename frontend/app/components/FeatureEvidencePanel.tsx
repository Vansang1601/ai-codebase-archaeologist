"use client";

import { useEffect, useMemo, useState } from "react";
import {
  api,
  type AITaskResult,
  type E2EFlowPack,
  type FeatureEvidence,
  type FileDetail,
  type Repo,
  type RepoSummary,
  type SourceLocation,
} from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon from "./Icon";
import { GroundedCitationText } from "./EssentialToolkitPanel";
import { messageOf } from "./WorkspaceUI";

type CategoryFilter = "all" | "e2e" | "capability" | "route" | "module";

interface UnifiedFeatureItem {
  id: string;
  category: "e2e" | "capability" | "route" | "module";
  badge: string;
  title: string;
  subtitle: string;
  verifiedLabel: string;
  isInferred?: boolean;
  primaryPath: string;
  lineStart: number;
  lineEnd: number;
  relatedFiles: Array<{ label: string; path: string; line: number }>;
  e2eRoute?: string;
}

export default function FeatureEvidencePanel({
  repo,
  onOpen,
}: {
  repo: Repo;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [routeData, setRouteData] = useState<FeatureEvidence | null>(null);
  const [e2eData, setE2eData] = useState<E2EFlowPack | null>(null);
  const [summaryData, setSummaryData] = useState<RepoSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [catFilter, setCatFilter] = useState<CategoryFilter>("all");
  const [retry, setRetry] = useState(0);

  const [selectedLoc, setSelectedLoc] = useState<SourceLocation | null>(null);
  const [selectedTitle, setSelectedTitle] = useState("");
  const [selectedRoute, setSelectedRoute] = useState("");
  const [previewFile, setPreviewFile] = useState<FileDetail | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [flowAi, setFlowAi] = useState<AITaskResult | null>(null);
  const [flowAiBusy, setFlowAiBusy] = useState(false);

  const sha = repo.snapshot?.commit_sha;

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    setSelectedLoc(null);
    setPreviewFile(null);
    setFlowAi(null);
    if (!sha) {
      setLoading(false);
      return;
    }

    Promise.allSettled([
      api.featureEvidence(repo.id, sha),
      api.summary(repo.id, locale, sha),
      api.e2eFlows(repo.id, sha),
    ]).then(([evRes, sumRes, e2eRes]) => {
      if (!alive) return;
      const ev = evRes.status === "fulfilled" ? evRes.value : null;
      const sum = sumRes.status === "fulfilled" ? sumRes.value : null;
      const e2e = e2eRes.status === "fulfilled" ? e2eRes.value : null;
      setRouteData(ev);
      setSummaryData(sum);
      setE2eData(e2e);
      if (!ev && !sum && !e2e) {
        const err = evRes.status === "rejected" ? evRes.reason : sumRes.status === "rejected" ? sumRes.reason : "Failed";
        setError(messageOf(err, locale));
      }
      setLoading(false);
    });

    return () => {
      alive = false;
    };
  }, [repo.id, sha, locale, retry]);

  // Build unified evidence items across Cross-Layer E2E Flows + Capabilities + Routes + Core Modules
  const items = useMemo<UnifiedFeatureItem[]>(() => {
    const out: UnifiedFeatureItem[] = [];
    const seen = new Set<string>();

    // 0. Cross-Layer E2E Flows (Frontend Caller -> Backend Handler -> Data Model)
    for (const fl of e2eData?.flows ?? []) {
      if (fl.verified === "api_only" && !fl.frontend && !fl.data_models.length) continue;
      const hops: Array<{ label: string; path: string; line: number }> = [];
      if (fl.frontend) {
        hops.push({
          label: `UI: ${fl.frontend.path.split("/").pop()}`,
          path: fl.frontend.path,
          line: fl.frontend.line_start,
        });
      }
      hops.push({
        label: `API: ${fl.backend.handler}`,
        path: fl.backend.path,
        line: fl.backend.line_start,
      });
      for (const dm of fl.data_models.slice(0, 2)) {
        hops.push({
          label: `DB: ${dm.name}`,
          path: dm.path,
          line: dm.line_start,
        });
      }
      const id = `e2e-${fl.id}`;
      seen.add(id);
      out.push({
        id,
        category: "e2e",
        badge: fl.verified === "full_stack" ? "UI → API → DB" : fl.frontend ? "UI → API" : "API → DB",
        title: `${fl.methods.join("/")} ${fl.route}`,
        subtitle: fl.frontend
          ? `${fl.frontend.path}:${fl.frontend.line_start} → ${fl.backend.path}:${fl.backend.handler}`
          : `${fl.backend.path}:${fl.backend.handler} → ${fl.data_models.map((m) => m.name).join(", ")}`,
        verifiedLabel:
          fl.verified === "full_stack"
            ? vi
              ? "Thông suốt 3 tầng"
              : "Full-stack"
            : vi
              ? "Xuyên tầng"
              : "Cross-layer",
        primaryPath: fl.frontend?.path || fl.backend.path,
        lineStart: fl.frontend?.line_start || fl.backend.line_start,
        lineEnd: fl.frontend?.line_end || fl.backend.line_end,
        relatedFiles: hops,
        e2eRoute: fl.route,
      });
    }

    // 1. Domain capabilities from real scanned code
    for (const cap of summaryData?.domain_capabilities ?? []) {
      const files = cap.files ?? [];
      if (!files.length) continue;
      const id = `cap-${cap.id}`;
      seen.add(id);
      out.push({
        id,
        category: "capability",
        badge: vi ? "CHỨC NĂNG" : "FEATURE",
        title: cap.title,
        subtitle: cap.desc || `${cap.count} ${vi ? "tệp mã nguồn liên quan" : "related source files"}`,
        verifiedLabel: vi ? `${cap.count} tệp bằng chứng` : `${cap.count} source files`,
        primaryPath: files[0],
        lineStart: 1,
        lineEnd: 24,
        relatedFiles: files.slice(0, 8).map((fp) => ({ label: fp.split("/").pop() || fp, path: fp, line: 1 })),
      });
    }

    // 2. Static API / HTTP Routes with journey call chains
    for (const r of routeData?.routes ?? []) {
      const hasInferred = (r.journey ?? []).some((s) => s.verified !== "static_confirmed");
      const id = `route-${r.path}:${r.line_start}:${r.route}`;
      if (seen.has(id)) continue;
      seen.add(id);
      out.push({
        id,
        category: "route",
        badge: r.methods.join(" / ") || "API",
        title: r.route,
        subtitle: `${r.handler} · ${r.path}:${r.line_start}`,
        verifiedLabel: hasInferred ? (vi ? "Có suy luận" : "Inferred hop") : vi ? "Xác minh tĩnh" : "Static",
        isInferred: hasInferred,
        primaryPath: r.path,
        lineStart: r.handler_line_start || r.line_start || 1,
        lineEnd: r.handler_line_end || r.line_end || r.line_start || 1,
        relatedFiles: (r.journey ?? []).map((st) => ({
          label: `${st.stage}: ${st.symbol || st.path.split("/").pop()}`,
          path: st.path,
          line: st.line || 1,
        })),
      });
    }

    // 3. UI Pages + Core Symbol-Rich Modules (ensures libraries/CLI like click ALWAYS have rich inspectable items!)
    for (const pg of summaryData?.ui_pages ?? []) {
      const id = `ui-${pg.file_path}`;
      if (seen.has(id)) continue;
      seen.add(id);
      out.push({
        id,
        category: "module",
        badge: vi ? "MÀN HÌNH UI" : "UI PAGE",
        title: pg.route,
        subtitle: pg.file_path,
        verifiedLabel: vi ? "Giao diện" : "UI Route",
        primaryPath: pg.file_path,
        lineStart: 1,
        lineEnd: 28,
        relatedFiles: [{ label: pg.file_path, path: pg.file_path, line: 1 }],
      });
    }

    for (const mod of summaryData?.code_insights?.key_modules ?? []) {
      const id = `mod-${mod.path}`;
      if (seen.has(id)) continue;
      seen.add(id);
      out.push({
        id,
        category: "module",
        badge: vi ? "MODULE LÕI" : "CORE MODULE",
        title: mod.path.split("/").pop() || mod.path,
        subtitle: `${mod.path} · ${mod.symbols} ${vi ? "hàm/lớp" : "symbols"} (${mod.top_symbols.join(", ")})`,
        verifiedLabel: `${mod.lines} ${vi ? "dòng" : "lines"}`,
        primaryPath: mod.path,
        lineStart: 1,
        lineEnd: 28,
        relatedFiles: [{ label: mod.path, path: mod.path, line: 1 }],
      });
    }

    return out;
  }, [summaryData, routeData, e2eData, vi]);

  async function runFlowAi() {
    if (!sha || flowAiBusy || !selectedLoc?.path) return;
    setFlowAiBusy(true);
    try {
      const res = await api.aiTask(repo.id, {
        task: "flow_explain",
        target_path: selectedLoc.path,
        line_start: selectedLoc.line_start || 1,
        line_end: selectedLoc.line_end || selectedLoc.line_start || 1,
        route: selectedRoute || selectedTitle,
        lang: locale,
        commit_sha: sha,
      });
      setFlowAi(res);
    } catch (e) {
      setPreviewError(messageOf(e, locale));
    } finally {
      setFlowAiBusy(false);
    }
  }

  // Auto-select first item once loaded
  useEffect(() => {
    if (!selectedLoc && items.length > 0 && sha) {
      const first = items[0];
      setSelectedTitle(first.title);
      setSelectedLoc({
        path: first.primaryPath,
        commit_sha: sha,
        line_start: first.lineStart,
        line_end: first.lineEnd,
      });
    }
  }, [items, selectedLoc, sha]);

  // Fetch live source lines whenever selectedLoc changes
  useEffect(() => {
    let alive = true;
    if (!selectedLoc?.path) return;
    setPreviewBusy(true);
    setPreviewError("");
    api.file(repo.id, selectedLoc.path, selectedLoc.commit_sha || sha).then(
      (detail) => {
        if (alive) {
          setPreviewFile(detail);
          setPreviewBusy(false);
        }
      },
      (e) => {
        if (alive) {
          setPreviewError(messageOf(e, locale));
          setPreviewBusy(false);
        }
      }
    );
    return () => {
      alive = false;
    };
  }, [repo.id, selectedLoc, sha, locale]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return items.filter((item) => {
      if (catFilter !== "all" && item.category !== catFilter) return false;
      if (!q) return true;
      return `${item.title} ${item.subtitle} ${item.primaryPath} ${item.badge}`.toLowerCase().includes(q);
    });
  }, [items, query, catFilter]);

  const codeSlice = useMemo(() => {
    if (!previewFile) return { startLine: 1, lines: [] as string[] };
    const all = previewFile.content.split("\n");
    const focusStart = Math.max(1, selectedLoc?.line_start || 1);
    const focusEnd = Math.max(focusStart, selectedLoc?.line_end || focusStart);
    const from = Math.max(1, focusStart - 10);
    const to = Math.min(all.length, Math.max(focusEnd + 28, from + 55));
    return { startLine: from, lines: all.slice(from - 1, to) };
  }, [previewFile, selectedLoc]);

  return (
    <div className="jewel-overview-stack">
      <section className="jewel-card">
        <div className="jewel-card-head">
          <div>
            <h2>{vi ? "Bản đồ Chức năng & Dẫn chứng mã nguồn" : "Feature Map & Code Evidence"}</h2>
            <p>
              {vi
                ? "Mục này ánh xạ từng chức năng nghiệp vụ, API và module lõi của dự án tới đúng tệp & dòng code — giúp bạn biết ngay mỗi tính năng nằm ở đâu và đóng góp gì cho hệ thống."
                : "Maps business capabilities, API routes, UI pages, and core modules to their exact source files and lines."}
            </p>
          </div>
          <span className="jewel-status-pill">
            <span className="jewel-dot" aria-hidden="true" />
            {filtered.length} {vi ? "mục có bằng chứng" : "evidenced items"}
          </span>
        </div>

        <div style={{ display: "flex", flexWrap: "wrap", gap: 10, alignItems: "center" }}>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={vi ? "Lọc theo tên chức năng, API hoặc đường dẫn tệp..." : "Filter by feature, route, or file..."}
            aria-label={vi ? "Tìm kiếm chức năng" : "Search features"}
            style={{
              flex: "1 1 240px",
              padding: "10px 14px",
              borderRadius: 10,
              border: "1px solid var(--jewel-border)",
              background: "var(--jewel-glass-soft)",
              color: "var(--text)",
              fontSize: 14.5,
            }}
          />
          <div className="jewel-subtabs" style={{ marginBottom: 0 }}>
            {(
              [
                ["all", vi ? "Tất cả" : "All"],
                ["e2e", vi ? "Luồng UI → API → DB" : "E2E Flows"],
                ["capability", vi ? "Chức năng nghiệp vụ" : "Capabilities"],
                ["route", vi ? "API / Route" : "API Routes"],
                ["module", vi ? "Màn hình & Module lõi" : "UI & Core Modules"],
              ] as const
            ).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className="jewel-subtab"
                aria-pressed={catFilter === k}
                onClick={() => setCatFilter(k)}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>
      </section>

      {!sha ? (
        <section className="jewel-card">
          <p className="muted">{vi ? "Chưa có snapshot." : "No snapshot available."}</p>
        </section>
      ) : error ? (
        <div role="alert" className="notice error">
          {error}{" "}
          <button className="quiet" onClick={() => setRetry((x) => x + 1)}>
            {vi ? "Thử lại" : "Retry"}
          </button>
        </div>
      ) : loading ? (
        <section className="jewel-card">
          <p role="status" className="muted">
            {vi ? "Đang tổng hợp bản đồ chức năng & bằng chứng mã nguồn…" : "Loading feature map & code evidence…"}
          </p>
        </section>
      ) : (
        <div className="jewel-features-2col">
          {/* Left Column: Unified Features, Routes & Core Modules */}
          <div style={{ display: "grid", gap: 12 }}>
            {!filtered.length ? (
              <section className="jewel-card">
                <p className="muted" style={{ margin: 0 }}>
                  {vi
                    ? "Không có mục nào khớp bộ lọc hiện tại. Hãy thử chọn mục 'Tất cả' hoặc xóa từ khóa tìm kiếm."
                    : "No items match this filter. Try switching to 'All'."}
                </p>
              </section>
            ) : (
              filtered.map((item) => {
                const isSelected = selectedLoc?.path === item.primaryPath && selectedTitle === item.title;
                return (
                  <article
                    key={item.id}
                    className="jewel-card"
                    style={{
                      padding: "18px 20px",
                      cursor: "pointer",
                      borderColor: isSelected ? "rgba(46, 229, 157, 0.62)" : undefined,
                      boxShadow: isSelected
                        ? "inset 3px 0 0 var(--jewel-mint), 0 12px 32px rgba(46, 229, 157, 0.16)"
                        : undefined,
                    }}
                    onClick={() => {
                      setSelectedTitle(item.title);
                      setSelectedRoute(item.e2eRoute || "");
                      setFlowAi(null);
                      setSelectedLoc({
                        path: item.primaryPath,
                        commit_sha: sha,
                        line_start: item.lineStart,
                        line_end: item.lineEnd,
                      });
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <span className="jewel-tech-pill" style={{ color: "var(--jewel-mint)", padding: "3px 9px", fontSize: 12 }}>
                          {item.badge}
                        </span>
                        <strong style={{ fontSize: 16, color: "var(--text)" }}>{item.title}</strong>
                      </div>
                      <span className={`jewel-status-pill${item.isInferred ? " is-docs" : ""}`}>
                        <span className="jewel-dot" aria-hidden="true" />
                        {item.verifiedLabel}
                      </span>
                    </div>

                    <p className="muted" style={{ margin: "8px 0 12px", fontSize: 14.5, lineHeight: 1.55 }}>
                      {item.subtitle}
                    </p>

                    {item.relatedFiles.length > 0 && (
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 10 }}>
                        {item.relatedFiles.map((rf, idx) => (
                          <button
                            key={`${rf.path}-${idx}`}
                            type="button"
                            className="jewel-ghost-btn"
                            style={{ padding: "5px 10px", fontSize: 12.5 }}
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedTitle(`${item.title} · ${rf.label}`);
                              setSelectedLoc({
                                path: rf.path,
                                commit_sha: sha,
                                line_start: rf.line || 1,
                                line_end: (rf.line || 1) + 20,
                              });
                            }}
                          >
                            <Icon name="file" size={12} />
                            <code style={{ color: "var(--jewel-aqua)" }}>{rf.label}</code>
                          </button>
                        ))}
                      </div>
                    )}

                    {onOpen && (
                      <div style={{ display: "flex", justifyContent: "flex-end" }}>
                        <button
                          type="button"
                          className="jewel-aqua-link"
                          onClick={(e) => {
                            e.stopPropagation();
                            onOpen({
                              path: item.primaryPath,
                              commit_sha: sha,
                              line_start: item.lineStart,
                              line_end: item.lineEnd,
                            });
                          }}
                        >
                          {vi ? "Mở tệp đầy đủ trong IDE ↗" : "Open full file in IDE ↗"}
                        </button>
                      </div>
                    )}
                  </article>
                );
              })
            )}
          </div>

          {/* Right Column: Sticky Live Numbered Code Citation Viewer */}
          <aside className="jewel-code-preview" aria-label={vi ? "Trình xem trích dẫn mã nguồn" : "Code citation preview"}>
            <div className="jewel-code-preview-head">
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, color: "var(--muted)", marginBottom: 2 }}>
                  {selectedTitle || (vi ? "Chọn chức năng bên trái để xem bằng chứng" : "Select an item to preview code")}
                </div>
                {selectedLoc?.path && (
                  <code>
                    {selectedLoc.path}:{selectedLoc.line_start || 1}
                  </code>
                )}
              </div>
              {selectedLoc && (
                <div style={{ display: "flex", gap: 6, flexShrink: 0, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="jewel-cta-btn jewel-scan-cta"
                    style={{ padding: "6px 11px", fontSize: 12.5 }}
                    disabled={flowAiBusy}
                    onClick={() => void runFlowAi()}
                  >
                    {flowAiBusy ? <span className="spinner" /> : <Icon name="sparkles" size={13} />}
                    {flowAiBusy
                      ? vi
                        ? "AI đang phân tích..."
                        : "Analyzing..."
                      : vi
                        ? "AI Giải thích luồng [E#]"
                        : "AI Explain Flow [E#]"}
                  </button>
                  {onOpen && (
                    <button
                      type="button"
                      className="jewel-ghost-btn"
                      style={{ padding: "6px 12px", fontSize: 13 }}
                      onClick={() => onOpen(selectedLoc)}
                    >
                      <span>{vi ? "Mở IDE" : "Open IDE"}</span>
                      <Icon name="upRight" size={13} />
                    </button>
                  )}
                </div>
              )}
            </div>

            {flowAi && (
              <div
                style={{
                  margin: "12px 14px 0",
                  padding: "12px 14px",
                  borderRadius: 12,
                  background: "var(--jewel-glass-soft)",
                  border: "1px solid rgba(46, 229, 157, 0.35)",
                }}
              >
                <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
                  {flowAi.mode === "trained_llm" ? `Archaeologist AI (${flowAi.model})` : vi ? "Tóm tắt luồng có dẫn chứng" : "Evidence Flow Summary"}
                </div>
                <GroundedCitationText result={flowAi} onOpen={onOpen} />
              </div>
            )}

            {previewBusy ? (
              <p className="muted" style={{ padding: 20, margin: 0, fontSize: 14 }}>
                {vi ? "Đang tải trích dẫn mã nguồn..." : "Loading code citation..."}
              </p>
            ) : previewError ? (
              <p className="notice error" style={{ margin: 14 }}>
                {previewError}
              </p>
            ) : previewFile ? (
              <div className="jewel-code-lines">
                {codeSlice.lines.map((line, i) => {
                  const ln = codeSlice.startLine + i;
                  const hlStart = selectedLoc?.line_start || 0;
                  const hlEnd = selectedLoc?.line_end || hlStart;
                  const isHl = hlStart > 0 && ln >= hlStart && ln <= hlEnd;
                  return (
                    <div key={ln} className={`jewel-code-row${isHl ? " is-hl" : ""}`}>
                      <span className="jewel-code-ln">{ln}</span>
                      <span className="jewel-code-src">{line || " "}</span>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="muted" style={{ padding: 20, margin: 0, fontSize: 14 }}>
                {vi
                  ? "Bấm vào bất kỳ chức năng, API hoặc module nào bên trái để đọc ngay đoạn mã nguồn có đánh số dòng."
                  : "Click any feature, route, or module on the left to inspect its line-numbered source snippet."}
              </p>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}
