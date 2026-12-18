"use client";

import { useCallback, useEffect, useState } from "react";
import { api, type CoveragePack, type E2EFlowItem, type Repo, type RepoSummary, type SourceLocation } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon, { type IconName } from "./Icon";
import { ReadView, useRead } from "./WorkspaceUI";

const CAP_ICONS: Record<string, IconName> = {
  code_intel: "layers",
  repair_warranty: "cpu",
  library: "file",
  commerce: "zap",
  language_learning: "overview",
  education: "overview",
  healthcare: "shield",
  cms_blog: "file",
  booking: "clock",
  auth: "key",
  ai_search: "search",
  admin_report: "audit",
  user_profile: "user",
  database: "layers",
  routing: "graph",
  cli: "code",
};

interface FlowNode {
  stage: string;
  title: string;
  path: string;
  line?: number;
  icon: IconName;
  highlight?: boolean;
}

interface FeatureAction {
  title: string;
  detail: string;
  role?: string;
  path: string;
  line?: number;
  route?: string;
  methods?: string[];
}

interface FeatureRow {
  id: string;
  title: string;
  desc: string;
  icon: IconName;
  status: "code" | "docs" | "partial";
  sourceCount: number;
  files: string[];
  line?: number;
  audience?: string;
  actions?: FeatureAction[];
  routes?: string[];
  tables?: string[];
  layers?: { logic?: string[]; ui?: string[]; data?: string[] };
  flow: [FlowNode, FlowNode, FlowNode];
}

function shortLabel(path: string, fallback: string): string {
  if (!path) return fallback;
  const parts = path.split("/");
  const file = parts[parts.length - 1] || path;
  const parent = parts.length > 1 ? parts[parts.length - 2] : "";
  if (file.startsWith("page.") || file.startsWith("index.") || file === "__init__.py" || file === "route.ts") {
    return parent ? `${parent}/${file}` : file;
  }
  return file;
}

function pickByPattern(files: string[], patterns: RegExp[], exclude: Set<string>): string | undefined {
  for (const re of patterns) {
    const hit = files.find((f) => !exclude.has(f) && re.test(f.toLowerCase()));
    if (hit) return hit;
  }
  return undefined;
}

function buildFeatureRows(data: RepoSummary, vi: boolean): FeatureRow[] {
  const rows: FeatureRow[] = [];
  const unknown = vi ? "Chưa có bằng chứng" : "No evidence";
  const caps = data.domain_capabilities ?? [];

  for (const cap of caps) {
    const files = cap.files ?? [];
    const used = new Set<string>();

    const entryPath =
      pickByPattern(files, [/page\.|view|screen|component|frontend|ui|cli|main\.|app\.|index\./], used) ||
      "";
    if (entryPath) used.add(entryPath);

    const processPath =
      pickByPattern(files, [/api|route|router|controller|handler|service|engine|worker|auth|search|core|logic/], used) ||
      "";
    if (processPath) used.add(processPath);

    const dataPath =
      pickByPattern(files, [/db|model|schema|query|queries|repo|store|migration|sql|prisma|cache|config/], used) ||
      "";

    const status: FeatureRow["status"] = files.length >= 1 ? "code" : "docs";

    rows.push({
      id: `cap-${cap.id}`,
      title: cap.title,
      desc:
        cap.desc ||
        (vi
          ? `Xử lý nhóm ${cap.title.toLowerCase()} qua ${cap.count} tệp mã nguồn.`
          : `Handles ${cap.title.toLowerCase()} across ${cap.count} source files.`),
      icon: CAP_ICONS[cap.id] || "inspect",
      status,
      sourceCount: Math.max(cap.count || 0, files.length),
      files,
      audience: cap.audience,
      actions: cap.actions,
      routes: cap.routes,
      tables: cap.tables,
      layers: cap.layers,
      flow: [
        {
          stage: vi ? "ĐIỂM VÀO" : "ENTRY",
          title: entryPath
            ? shortLabel(entryPath, vi ? "Điểm vào" : "Entrypoint")
            : unknown,
          path: entryPath,
          icon: "file",
        },
        {
          stage: vi ? "XỬ LÝ" : "PROCESS",
          title: processPath
            ? shortLabel(processPath, vi ? "Xử lý chính" : "Core handler")
            : unknown,
          path: processPath,
          icon: "cpu",
          highlight: true,
        },
        {
          stage: vi ? "DỮ LIỆU" : "DATA",
          title: dataPath
            ? shortLabel(dataPath, vi ? "Lưu trữ / Dữ liệu" : "Data layer")
            : unknown,
          path: dataPath,
          icon: "layers",
        },
      ],
    });
  }

  const cards = rows.length >= 2 ? [] : (data.feature_cards ?? []);
  const isPureUiCard = (c: { title: string; path: string }) => {
    const t = (c.title || "").trim().toLowerCase();
    const p = (c.path || "").trim().toLowerCase();
    if (
      t.startsWith("giao diện ") ||
      t.startsWith("trang ") ||
      t.startsWith("endpoint route ") ||
      t.startsWith("ui page") ||
      t.startsWith("web page") ||
      t.startsWith("page ")
    ) {
      return true;
    }
    if (/\.(jsp|html|htm|cshtml|razor|css|scss)$/.test(p) || /\/(page|layout)\.(tsx|jsx|ts|js)$/.test(p)) {
      return true;
    }
    return false;
  };
  for (const card of cards) {
    if (rows.length >= 8) break;
    if (!card.path || card.path === "chưa xác định") continue;
    if (isPureUiCard(card)) continue;
    if (rows.some((r) => r.files.includes(card.path) && r.title.toLowerCase() === card.title.toLowerCase())) {
      continue;
    }
    rows.push({
      id: `card-${card.path}:${card.line}:${card.title}`,
      title: card.title,
      desc: card.desc || (vi ? `Thành phần được trích xuất tại ${card.path}` : `Extracted component at ${card.path}`),
      icon: "code",
      status: "code",
      sourceCount: 1,
      files: [card.path],
      line: card.line,
      flow: [
        {
          stage: vi ? "ĐIỂM VÀO" : "ENTRY",
          title: unknown,
          path: "",
          icon: "file",
        },
        {
          stage: vi ? "XỬ LÝ" : "PROCESS",
          title: card.title,
          path: card.path,
          line: card.line,
          icon: "cpu",
          highlight: true,
        },
        {
          stage: vi ? "DỮ LIỆU" : "DATA",
          title: unknown,
          path: "",
          icon: "layers",
        },
      ],
    });
  }

  return rows;
}

export default function ProjectSummary({
  repo,
  onOpen,
  onSwitchTab,
}: {
  repo: Repo;
  onOpen?: (source: SourceLocation) => void;
  onSwitchTab?: (tab: string) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const sha = repo.snapshot!.commit_sha;
  const read = useRead(useCallback(() => api.summary(repo.id, locale, sha), [repo.id, locale, sha]));
  const [selectedIdx, setSelectedIdx] = useState(0);
  const [expandedRowIds, setExpandedRowIds] = useState<string[]>([]);
  const [showSkipped, setShowSkipped] = useState(false);
  const [realFlows, setRealFlows] = useState<E2EFlowItem[]>([]);
  const [selectedFlowIdx, setSelectedFlowIdx] = useState(0);
  const [coverage, setCoverage] = useState<CoveragePack | null>(null);

  useEffect(() => {
    let alive = true;
    api
      .e2eFlows(repo.id, sha)
      .then((res) => {
        if (!alive) return;
        const verified = (res.flows ?? []).filter(
          (f) => f.verified === "full_stack" || f.verified === "frontend_api" || f.verified === "backend_db"
        );
        setRealFlows(verified.slice(0, 8));
        setSelectedFlowIdx(0);
      })
      .catch(() => {
        if (alive) setRealFlows([]);
      });
    api
      .coverage(repo.id, locale, sha)
      .then((cov) => {
        if (alive) setCoverage(cov);
      })
      .catch(() => {
        if (alive) setCoverage(null);
      });
    return () => {
      alive = false;
    };
  }, [repo.id, locale, sha]);

  function openSource(path: string, line?: number) {
    if (!path || !onOpen) return;
    onOpen({ path, line_start: line || 1, line_end: line || 1, commit_sha: sha });
  }

  function sourceButton(path: string, line?: number) {
    const label = line ? `${path}:${line}` : path;
    return onOpen ? (
      <button className="source-ref" type="button" onClick={() => openSource(path, line)}>
        <Icon name="file" size={14} />
        {label}
      </button>
    ) : (
      <code>{label}</code>
    );
  }

  return (
    <ReadView read={read}>
      {(data) => {
        const rows = buildFeatureRows(data, vi);
        const safeIdx = selectedIdx < rows.length ? selectedIdx : 0;
        const selected = rows[safeIdx] ?? null;

        const skippedMap = new Map<string, string>();
        for (const pillar of data.four_pillars ?? []) {
          for (const item of pillar.skipped_files ?? []) {
            if (item.path && !skippedMap.has(item.path)) {
              skippedMap.set(item.path, item.reason);
            }
          }
        }
        const skippedFiles = Array.from(skippedMap.entries()).map(([path, reason]) => ({ path, reason }));

        const filesRead = coverage?.files_read ?? data.kpi?.files_read ?? repo.snapshot?.file_count ?? 0;
        const filesTotal = Math.max(
          filesRead,
          coverage?.files_total ?? data.kpi?.total_files ?? filesRead + skippedFiles.length
        );
        const skippedCount = Math.max(coverage?.skipped_count ?? 0, skippedFiles.length, filesTotal - filesRead);
        const parsedSyntaxCount = coverage
          ? coverage.languages.reduce((sum, item) => sum + (item.ast_mode !== "source_only" ? item.files : 0), 0)
          : null;
        const fullAstCount = coverage
          ? coverage.languages.reduce((sum, item) => sum + (item.ast_mode === "full_ast" ? item.files : 0), 0)
          : 0;
        const verifiedCount = rows.filter((r) => r.status === "code").length;
        const techPills = (data.technologies?.length ? data.technologies : data.languages.map((l) => l.name)).slice(0, 7);
        const layers = (data.architecture_layers ?? []).filter((layer) => layer.count > 0);
        const insights = data.code_insights;
        const projectTitle = repo.display_name || repo.name;
        const isRemoteGit = repo.canonical_url?.startsWith("http");
        const repoSourceLabel = isRemoteGit ? `github.com/${repo.owner}/${repo.name}` : `${repo.owner}/${repo.name}`;
        const ghHref = isRemoteGit ? repo.canonical_url.replace(/\.git$/, "") : "";

        return (
          <div className="jewel-overview-stack">
            {/* 1. Glossy Project Hero Card */}
            <section className="jewel-hero-card">
              <div className="jewel-hero-main">
                <div className="jewel-hero-copy">
                  <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                    {isRemoteGit ? (
                      <a href={ghHref} target="_blank" rel="noreferrer" className="jewel-repo-link">
                        <span>{repoSourceLabel}</span>
                        <Icon name="upRight" size={13} />
                      </a>
                    ) : (
                      <span className="jewel-repo-link">
                        <Icon name="folder" size={13} />
                        <span>{repoSourceLabel}</span>
                      </span>
                    )}
                    {data.app_kind_label && (
                      <span className="jewel-status-pill is-docs">{data.app_kind_label}</span>
                    )}
                  </div>

                  <h1 className="jewel-hero-title">{projectTitle}</h1>

                  <p className="jewel-hero-desc">
                    {data.what_it_does ||
                      (vi
                        ? "Chưa đủ dữ liệu mô tả trong snapshot; mở các tệp bên dưới để xem bằng chứng mã nguồn."
                        : "Indexed files do not include a summary description; inspect the code evidence below.")}
                  </p>

                  {vi && insights?.readme_original && (
                    <details style={{ marginTop: 2 }}>
                      <summary style={{ cursor: "pointer", fontSize: 13, color: "var(--muted)" }}>
                        Xem trích đoạn gốc từ README (tiếng Anh)
                      </summary>
                      <p style={{ margin: "6px 0 0", fontSize: 13.5, color: "var(--muted)", fontStyle: "italic" }}>
                        “{insights.readme_original}”
                      </p>
                    </details>
                  )}

                  {techPills.length > 0 && (
                    <div className="jewel-tech-pills" aria-label={vi ? "Công nghệ sử dụng" : "Technologies"}>
                      {techPills.map((tech) => (
                        <span key={tech} className="jewel-tech-pill">
                          {tech}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div aria-hidden="true" />
              </div>

              <div className="jewel-hero-footer">
                <div className="jewel-hero-stats">
                  <span className="jewel-status-pill">
                    <span className="jewel-dot" aria-hidden="true" />
                    {vi ? "Đã phân tích" : "Analyzed"}
                  </span>
                  <span>
                    <strong>
                      {filesRead.toLocaleString(locale)}/{filesTotal.toLocaleString(locale)}
                    </strong>{" "}
                    {vi ? "tệp đã đọc" : "files read"}
                  </span>
                  {parsedSyntaxCount !== null && (
                    <span
                      title={
                        vi
                          ? `${fullAstCount} tệp phân tích AST đầy đủ, ${parsedSyntaxCount - fullAstCount} tệp phân tích tĩnh, ${Math.max(0, filesRead - parsedSyntaxCount)} tệp chỉ đọc văn bản`
                          : `${fullAstCount} full AST, ${parsedSyntaxCount - fullAstCount} static syntax, ${Math.max(0, filesRead - parsedSyntaxCount)} text-only`
                      }
                    >
                      <strong>
                        {parsedSyntaxCount.toLocaleString(locale)}/{filesRead.toLocaleString(locale)}
                      </strong>{" "}
                      {vi ? "tệp phân tích cú pháp" : "syntax-parsed"}
                    </span>
                  )}
                  <span>
                    <strong>
                      {verifiedCount}/{Math.max(rows.length, verifiedCount)}
                    </strong>{" "}
                    {vi ? "chức năng có bằng chứng mã" : "features with code evidence"}
                  </span>
                  {data.purpose_source ? (
                    <span style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                      <span>{vi ? "Mô tả từ:" : "Docs:"}</span>
                      {sourceButton(data.purpose_source)}
                    </span>
                  ) : null}
                </div>

                <button
                  type="button"
                  className="jewel-aqua-link"
                  aria-expanded={showSkipped}
                  onClick={() => setShowSkipped((v) => !v)}
                >
                  {skippedCount > 0
                    ? vi
                      ? `Xem ${skippedCount} tệp bỏ qua →`
                      : `View ${skippedCount} skipped files →`
                    : vi
                      ? "Chi tiết phạm vi quét →"
                      : "Scan coverage details →"}
                </button>
              </div>
            </section>

            {/* Expandable Skipped Files & Parse Coverage Drawer */}
            {showSkipped && (
              <section className="jewel-skipped-panel" aria-label={vi ? "Phạm vi quét và tệp bỏ qua" : "Scan coverage and skipped files"}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                  <strong style={{ fontSize: 15 }}>
                    {vi ? "Phạm vi đọc tệp, phân tích cú pháp & tệp bỏ qua" : "File reading, syntax parsing & skipped files"}
                  </strong>
                  <button type="button" className="jewel-ghost-btn" onClick={() => setShowSkipped(false)}>
                    {vi ? "Đóng" : "Close"}
                  </button>
                </div>
                {coverage && (
                  <div style={{ display: "grid", gap: 8, marginTop: 8, marginBottom: 10, fontSize: 13.5 }}>
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 14 }}>
                      <span>
                        <strong>{filesRead.toLocaleString(locale)}/{filesTotal.toLocaleString(locale)}</strong>{" "}
                        {vi ? "tệp đọc được nội dung" : "files read"}
                      </span>
                      <span>
                        <strong>{(parsedSyntaxCount ?? 0).toLocaleString(locale)}</strong>{" "}
                        {vi ? "tệp phân tích cú pháp (AST/tĩnh)" : "syntax-parsed (AST/static)"}
                      </span>
                      <span>
                        <strong>{Math.max(0, filesRead - (parsedSyntaxCount ?? 0)).toLocaleString(locale)}</strong>{" "}
                        {vi ? "tệp chỉ đọc văn bản" : "text-only"}
                      </span>
                      <span>
                        <strong>{skippedCount.toLocaleString(locale)}</strong>{" "}
                        {vi ? "tệp bị bỏ qua / lỗi" : "skipped / error"}
                      </span>
                    </div>
                    {coverage.languages.length > 0 && (
                      <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                        {coverage.languages.slice(0, 10).map((item) => (
                          <span key={item.language} className="jewel-tech-pill" style={{ fontSize: 12 }}>
                            {item.language}: {item.files} ·{" "}
                            {item.ast_mode === "full_ast"
                              ? vi ? "AST đầy đủ" : "full AST"
                              : item.ast_mode === "tree_sitter_ast"
                                ? vi ? "AST (Tree-sitter)" : "Tree-sitter AST"
                                : item.ast_mode === "static_regex"
                                  ? vi ? "phân tích tĩnh" : "static parse"
                                  : vi ? "chỉ đọc văn bản" : "text only"}
                          </span>
                        ))}
                      </div>
                    )}
                    {coverage.skipped_reasons && Object.keys(coverage.skipped_reasons).length > 0 && (
                      <div className="muted" style={{ fontSize: 13 }}>
                        {vi ? "Lý do bỏ qua: " : "Skip reasons: "}
                        {Object.entries(coverage.skipped_reasons)
                          .map(([reason, count]) => `${reason} (${count})`)
                          .join(" · ")}
                      </div>
                    )}
                    {coverage.limitations.length > 0 && (
                      <ul style={{ margin: 0, paddingLeft: 18, color: "var(--muted)", fontSize: 13 }}>
                        {coverage.limitations.map((lim) => (
                          <li key={lim}>{lim}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}
                {skippedFiles.length > 0 ? (
                  <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 6, fontSize: 14 }}>
                    {skippedFiles.slice(0, 20).map((sf) => (
                      <li key={sf.path}>
                        <code style={{ color: "var(--jewel-gold)" }}>{sf.path}</code> —{" "}
                        <span className="muted">{sf.reason}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="muted" style={{ margin: 0, fontSize: 14 }}>
                    {skippedCount > 0
                      ? vi
                        ? `${skippedCount} tệp nhị phân, khóa bí mật (.env, *.key) hoặc tệp vượt giới hạn kích thước đã được bỏ qua an toàn khi quét snapshot ${sha.slice(0, 8)}.`
                        : `${skippedCount} binary, sensitive (.env, *.key), or oversized files were safely excluded during snapshot ${sha.slice(0, 8)} scan.`
                      : vi
                        ? `Toàn bộ ${filesRead} tệp mã nguồn hợp lệ trong snapshot ${sha.slice(0, 8)} đã được đọc và lập chỉ mục.`
                        : `All ${filesRead} eligible source files in snapshot ${sha.slice(0, 8)} were read and indexed.`}
                  </p>
                )}
              </section>
            )}

            {/* 2. Prominent, Evidence-Backed Core System Features Breakdown */}
            <section className="jewel-card">
              <div className="jewel-card-head">
                <div>
                  <h2>{vi ? "Chức năng chính của hệ thống" : "Core System Features"}</h2>
                  <p>
                    {vi
                      ? "Phân tích chi tiết từng nhóm chức năng thực tế từ mã nguồn: thao tác cụ thể, vai trò sử dụng, tuyến xử lý, bảng dữ liệu và tệp code dẫn chứng."
                      : "Detailed code-grounded breakdown of each system feature: concrete user actions, roles, routes, database tables, and source files."}
                  </p>
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                  {rows.slice(0, 10).some((r) => r.files.length > 3 || (r.actions?.length ?? 0) > 3) && (() => {
                    const expandableIds = rows.slice(0, 10).filter((r) => r.files.length > 3 || (r.actions?.length ?? 0) > 3).map((r) => r.id);
                    const allOpen = expandableIds.every((id) => expandedRowIds.includes(id));
                    return (
                      <button
                        type="button"
                        className="jewel-ghost-btn"
                        onClick={() => setExpandedRowIds(allOpen ? [] : expandableIds)}
                      >
                        {allOpen
                          ? (vi ? "Thu gọn tất cả" : "Collapse all")
                          : (vi ? "Mở rộng tất cả" : "Expand all")}
                      </button>
                    );
                  })()}
                  {onSwitchTab && (
                    <button type="button" className="jewel-ghost-btn" onClick={() => onSwitchTab("features")}>
                      {vi
                        ? `Mở bản đồ chức năng (${Math.max(rows.length, data.api_endpoints?.length || 0)}) →`
                        : `Open Feature Map (${Math.max(rows.length, data.api_endpoints?.length || 0)}) →`}
                    </button>
                  )}
                </div>
              </div>

              {rows.length > 0 ? (
                <div style={{ display: "grid", gap: 14 }}>
                  {rows.slice(0, 10).map((row, idx) => {
                    const isSel = idx === safeIdx;
                    const isOpen = expandedRowIds.includes(row.id);
                    const actions = row.actions ?? [];
                    const visibleActions = isOpen ? actions : actions.slice(0, 3);
                    const visibleFiles = isOpen ? row.files : row.files.slice(0, 4);
                    const hasMore = actions.length > 3 || row.files.length > 4;
                    return (
                      <article
                        key={row.id}
                        onClick={() => setSelectedIdx(idx)}
                        style={{
                          padding: "16px 18px",
                          borderRadius: 14,
                          border: isSel ? "1.5px solid rgba(46, 229, 157, 0.55)" : "1px solid var(--border)",
                          background: isSel ? "rgba(16, 185, 129, 0.08)" : "var(--well, rgba(255,255,255,0.02))",
                          display: "grid",
                          gap: 12,
                          transition: "border-color 0.16s ease, background 0.16s ease",
                        }}
                      >
                        {/* Top Feature Identity Row */}
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
                          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                            <span
                              className="jewel-feat-icon"
                              style={{ width: 34, height: 34, borderRadius: 10, flexShrink: 0 }}
                            >
                              <Icon name={row.icon} size={18} />
                            </span>
                            <div>
                              <h3 style={{ margin: 0, fontSize: 17, fontWeight: 700, letterSpacing: "-0.01em" }}>
                                {row.title}
                              </h3>
                              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", marginTop: 4 }}>
                                {row.audience && (
                                  <span
                                    className="jewel-status-pill"
                                    style={{ fontSize: 12, padding: "2px 9px" }}
                                  >
                                    {row.audience}
                                  </span>
                                )}
                                <small className="muted">
                                  {actions.length > 0
                                    ? `${actions.length} ${vi ? "thao tác cụ thể" : "actions"} · `
                                    : ""}
                                  {row.sourceCount} {vi ? "tệp mã nguồn" : "source files"}
                                  {(row.routes?.length ?? 0) > 0
                                    ? ` · ${row.routes!.length} ${vi ? "tuyến" : "routes"}`
                                    : ""}
                                  {(row.tables?.length ?? 0) > 0
                                    ? ` · ${row.tables!.length} ${vi ? "bảng dữ liệu" : "DB tables"}`
                                    : ""}
                                </small>
                              </div>
                            </div>
                          </div>

                          {hasMore && (
                            <button
                              type="button"
                              className="jewel-ghost-btn"
                              aria-expanded={isOpen}
                              onClick={(e) => {
                                e.stopPropagation();
                                setExpandedRowIds((cur) =>
                                  cur.includes(row.id) ? cur.filter((id) => id !== row.id) : [...cur, row.id]
                                );
                              }}
                              style={{ fontSize: 12.5, padding: "5px 11px" }}
                            >
                              {isOpen
                                ? (vi ? "Thu gọn chi tiết" : "Show less")
                                : (vi ? `Xem đủ chi tiết (${row.sourceCount} tệp)` : `Expand details (${row.sourceCount})`)}
                            </button>
                          )}
                        </div>

                        {/* Specific Code-Backed Summary */}
                        <p style={{ margin: 0, fontSize: 14.5, lineHeight: 1.55, opacity: 0.94 }}>
                          {row.desc}
                        </p>

                        {/* Concrete Sub-Actions Grid */}
                        {visibleActions.length > 0 && (
                          <div
                            onClick={(e) => e.stopPropagation()}
                            style={{
                              display: "grid",
                              gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))",
                              gap: 8,
                            }}
                          >
                            {visibleActions.map((act, ai) => (
                              <div
                                key={`${act.path}:${act.title}:${ai}`}
                                style={{
                                  padding: "10px 12px",
                                  borderRadius: 10,
                                  border: "1px solid var(--border)",
                                  background: "var(--surface, rgba(6, 20, 24, 0.45))",
                                  display: "grid",
                                  gap: 5,
                                }}
                              >
                                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                                  <strong style={{ fontSize: 14, color: "var(--text)" }}>
                                    {act.title}
                                  </strong>
                                  {act.role && (
                                    <span
                                      style={{
                                        fontSize: 11,
                                        fontWeight: 600,
                                        padding: "2px 7px",
                                        borderRadius: 999,
                                        border: "1px solid var(--border)",
                                        color: act.role === "Admin" ? "#fbbf24" : "var(--jewel-mint)",
                                        flexShrink: 0,
                                      }}
                                    >
                                      {act.role}
                                    </span>
                                  )}
                                </div>
                                <small className="muted" style={{ fontSize: 12.5, lineHeight: 1.4 }}>
                                  {act.detail}
                                </small>
                                <div>
                                  <button
                                    type="button"
                                    className="jewel-ghost-btn"
                                    style={{ padding: "3px 9px", fontSize: 12, color: "var(--jewel-mint)" }}
                                    onClick={() => openSource(act.path, act.line || 1)}
                                    title={act.path}
                                  >
                                    <Icon name="file" size={11} />
                                    <span>{act.path.split("/").slice(-2).join("/")}</span>
                                    <Icon name="upRight" size={10} />
                                  </button>
                                </div>
                              </div>
                            ))}
                          </div>
                        )}

                        {/* Tables & Source Files Strip */}
                        <div
                          onClick={(e) => e.stopPropagation()}
                          style={{
                            display: "flex",
                            flexWrap: "wrap",
                            gap: 8,
                            alignItems: "center",
                            paddingTop: 8,
                            borderTop: "1px dashed var(--border)",
                          }}
                        >
                          {(row.tables?.length ?? 0) > 0 && (
                            <div style={{ display: "inline-flex", flexWrap: "wrap", gap: 5, alignItems: "center", marginRight: 6 }}>
                              <small className="muted" style={{ fontWeight: 600 }}>
                                {vi ? "Bảng dữ liệu:" : "Tables:"}
                              </small>
                              {row.tables!.slice(0, isOpen ? 8 : 4).map((tb) => (
                                <code
                                  key={tb}
                                  style={{
                                    fontSize: 12,
                                    padding: "2px 7px",
                                    borderRadius: 6,
                                    border: "1px solid var(--border)",
                                  }}
                                >
                                  {tb}
                                </code>
                              ))}
                            </div>
                          )}

                          <div style={{ display: "flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                            <small className="muted" style={{ fontWeight: 600 }}>
                              {vi ? "Tệp mã nguồn:" : "Files:"}
                            </small>
                            {visibleFiles.map((fp) => (
                              <button
                                key={fp}
                                type="button"
                                className="jewel-ghost-btn"
                                style={{ padding: "3px 9px", fontSize: 12, color: "var(--jewel-mint)" }}
                                onClick={() => openSource(fp, row.line)}
                                title={fp}
                              >
                                <Icon name="file" size={11} />
                                <span>{fp.split("/").slice(-2).join("/")}</span>
                                <Icon name="upRight" size={10} />
                              </button>
                            ))}
                            {!isOpen && row.files.length > 4 && (
                              <button
                                type="button"
                                className="jewel-aqua-link"
                                style={{ fontSize: 12.5 }}
                                onClick={() =>
                                  setExpandedRowIds((cur) =>
                                    cur.includes(row.id) ? cur : [...cur, row.id]
                                  )
                                }
                              >
                                +{row.files.length - 4} {vi ? "tệp" : "more"}
                              </button>
                            )}
                          </div>
                        </div>
                      </article>
                    );
                  })}
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>
                  {vi
                    ? "Chưa phát hiện nhóm chức năng nghiệp vụ rõ rệt trong các tệp đã quét."
                    : "No business feature groups were detected in the scanned files."}
                </p>
              )}
            </section>

            {/* 3. Real Connected E2E Execution Flow (shown ONLY when real verified UI/API/DB chains exist) */}
            {realFlows.length > 0 && (() => {
              const activeFlow = realFlows[selectedFlowIdx] || realFlows[0];
              const step1Path = activeFlow.frontend?.path || activeFlow.backend.path;
              const step1Line = activeFlow.frontend?.line_start || activeFlow.backend.line_start;
              const step1Title = activeFlow.frontend
                ? activeFlow.frontend.path.split("/").slice(-2).join("/")
                : `${activeFlow.methods.join("/")} ${activeFlow.route}`;
              const step3Model = activeFlow.data_models[0];
              return (
                <section className="jewel-card" style={{ display: "grid", gap: 14 }}>
                  <div className="jewel-card-head">
                    <div>
                      <h2>{vi ? "Luồng thực thi thực tế (UI → API → Dữ liệu)" : "Verified Execution Flow (UI → API → DB)"}</h2>
                      <p>
                        {vi
                          ? "Hiển thị đường đi thực tế của một yêu cầu từ Giao diện gọi API → Hàm xử lý Backend → Mô hình Dữ liệu. Bấm từng khối để mở đúng dòng code."
                          : "Traces real connected calls from Frontend caller → Backend handler function → Database model."}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="jewel-ghost-btn"
                      onClick={() => openSource(activeFlow.backend.path, activeFlow.backend.line_start)}
                    >
                      <span>{vi ? "Mở hàm xử lý" : "Open handler"}</span>
                      <Icon name="upRight" size={14} />
                    </button>
                  </div>

                  {/* Selectable real flows */}
                  <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
                    {realFlows.map((fl, fIdx) => (
                      <button
                        key={fl.id}
                        type="button"
                        className="jewel-subtab"
                        aria-pressed={fIdx === selectedFlowIdx}
                        onClick={() => setSelectedFlowIdx(fIdx)}
                        style={{ fontSize: 12.5, padding: "5px 11px" }}
                      >
                        <strong>{fl.methods[0] || "API"}</strong> <code>{fl.route}</code>
                      </button>
                    ))}
                  </div>

                  <div className="jewel-flow-track" role="list">
                    <button
                      type="button"
                      role="listitem"
                      className="jewel-flow-node"
                      onClick={() => openSource(step1Path, step1Line)}
                    >
                      <span className="jewel-flow-stage">
                        {activeFlow.frontend ? (vi ? "GIAO DIỆN GỌI API" : "UI CALLER") : vi ? "ĐIỂM VÀO API" : "API ENTRY"}
                      </span>
                      <div className="jewel-flow-body">
                        <span className="jewel-flow-icon">
                          <Icon name="file" size={17} />
                        </span>
                        <div className="jewel-flow-text">
                          <strong>{step1Title}</strong>
                          <code>{step1Path}:{step1Line}</code>
                        </div>
                      </div>
                    </button>

                    <div className="jewel-flow-arrow" aria-hidden="true">
                      <Icon name="arrow" size={18} />
                    </div>

                    <button
                      type="button"
                      role="listitem"
                      className="jewel-flow-node is-highlight"
                      onClick={() => openSource(activeFlow.backend.path, activeFlow.backend.line_start)}
                    >
                      <span className="jewel-flow-stage">{vi ? "HÀM XỬ LÝ BACKEND" : "BACKEND HANDLER"}</span>
                      <div className="jewel-flow-body">
                        <span className="jewel-flow-icon">
                          <Icon name="cpu" size={17} />
                        </span>
                        <div className="jewel-flow-text">
                          <strong>{activeFlow.backend.handler}()</strong>
                          <code>{activeFlow.backend.path}:{activeFlow.backend.line_start}</code>
                        </div>
                      </div>
                    </button>

                    {step3Model && (
                      <>
                        <div className="jewel-flow-arrow" aria-hidden="true">
                          <Icon name="arrow" size={18} />
                        </div>
                        <button
                          type="button"
                          role="listitem"
                          className="jewel-flow-node"
                          onClick={() => openSource(step3Model.path, step3Model.line_start)}
                        >
                          <span className="jewel-flow-stage">{vi ? "MÔ HÌNH DỮ LIỆU" : "DATA MODEL"}</span>
                          <div className="jewel-flow-body">
                            <span className="jewel-flow-icon">
                              <Icon name="layers" size={17} />
                            </span>
                            <div className="jewel-flow-text">
                              <strong>{step3Model.name}</strong>
                              <code>{step3Model.path}:{step3Model.line_start}</code>
                            </div>
                          </div>
                        </button>
                      </>
                    )}
                  </div>
                </section>
              );
            })()}

            {/* 4. Upgraded Architecture & Structure Map */}
            {insights && (
              <section className="jewel-card" style={{ display: "grid", gap: 20 }}>
                <div className="jewel-card-head">
                  <div>
                    <h2>
                      {!insights.has_readme
                        ? vi
                          ? "Bản đồ Cấu trúc & Giải mã Chi tiết"
                          : "Architecture Map & Deep Code Breakdown"
                        : vi
                          ? "Bản đồ Cấu trúc, Phân hệ & Cách Khởi chạy"
                          : "Architecture Map, Subsystems & Setup"}
                    </h2>
                    <p>
                      {vi
                        ? "Tổ chức các phân hệ, thư mục con, tệp khởi chạy, module giàu logic nhất và lệnh vận hành thực tế."
                        : "Subsystem breakdown, sub-folders, entrypoints, symbol-rich modules, and verified commands."}
                    </p>
                  </div>
                </div>

                {/* Tier A: Balanced multi-column Subsystem Grid */}
                {insights.directory_roles.length > 0 && (
                  <div style={{ display: "grid", gap: 10, minWidth: 0 }}>
                    <strong style={{ fontSize: 15.5, color: "var(--text)" }}>
                      {vi ? "Kiến trúc Phân hệ & Thư mục" : "Subsystems & Folder Architecture"}
                    </strong>
                    <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(265px, 1fr))", gap: 12, minWidth: 0 }}>
                      {insights.directory_roles.map((d) => (
                        <div
                          key={d.name}
                          style={{
                            padding: "14px 16px",
                            borderRadius: 12,
                            background: "var(--jewel-glass-soft)",
                            border: "1px solid var(--jewel-border)",
                            display: "grid",
                            gap: 8,
                            alignContent: "space-between",
                            minWidth: 0,
                            overflow: "hidden",
                          }}
                        >
                          <div style={{ display: "grid", gap: 5, minWidth: 0 }}>
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, minWidth: 0 }}>
                              <code
                                title={`${d.name}/`}
                                style={{
                                  color: "var(--jewel-mint)",
                                  fontWeight: 700,
                                  fontSize: 14,
                                  minWidth: 0,
                                  overflow: "hidden",
                                  textOverflow: "ellipsis",
                                  whiteSpace: "nowrap",
                                }}
                              >
                                {d.name}/
                              </code>
                              <span className="jewel-tech-chip" style={{ fontSize: 11.5, flexShrink: 0, whiteSpace: "nowrap" }}>
                                {d.files} {vi ? "tệp" : "files"}
                              </span>
                            </div>
                            <div style={{ fontSize: 13.5, color: "var(--text-soft)", wordBreak: "break-word" }}>{d.role}</div>
                            {d.sub_dirs && d.sub_dirs.length > 0 && (
                              <div style={{ display: "flex", flexWrap: "wrap", gap: 5, marginTop: 2 }}>
                                {d.sub_dirs.map((sd) => (
                                  <code
                                    key={sd}
                                    style={{
                                      fontSize: 11.5,
                                      padding: "2px 7px",
                                      borderRadius: 5,
                                      background: "rgba(255,255,255,0.05)",
                                      color: "var(--muted)",
                                      maxWidth: "100%",
                                      overflow: "hidden",
                                      textOverflow: "ellipsis",
                                    }}
                                  >
                                    {sd}/
                                  </code>
                                ))}
                              </div>
                            )}
                          </div>
                          {d.sample && onOpen && (
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, minWidth: 0, paddingTop: 4, borderTop: "1px solid rgba(255,255,255,0.06)" }}>
                              <code
                                title={d.sample}
                                className="muted"
                                style={{
                                  fontSize: 11.5,
                                  minWidth: 0,
                                  flex: 1,
                                  overflow: "hidden",
                                  textOverflow: "ellipsis",
                                  whiteSpace: "nowrap",
                                }}
                              >
                                {d.sample}
                              </code>
                              <button
                                type="button"
                                className="jewel-ghost-btn"
                                style={{ padding: "3px 9px", fontSize: 12, flexShrink: 0, whiteSpace: "nowrap" }}
                                onClick={() => openSource(d.sample)}
                              >
                                {vi ? "Mở" : "Open"} ↗
                              </button>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Tier B: Balanced 2-Column Core Modules + Entrypoints & Run Commands */}
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(280px, 1fr))", gap: 18, minWidth: 0 }}>
                  {insights.key_modules.length > 0 && (
                    <div style={{ display: "grid", gap: 10, alignContent: "start", minWidth: 0 }}>
                      <strong style={{ fontSize: 15.5, color: "var(--text)" }}>
                        {vi ? "Các tệp xử lý lõi (nên đọc trước tiên)" : "Core logic files (start reading here)"}
                      </strong>
                      <div style={{ display: "grid", gap: 8, minWidth: 0 }}>
                        {insights.key_modules.map((m) => (
                          <button
                            key={m.path}
                            type="button"
                            onClick={() => openSource(m.path, 1)}
                            style={{
                              textAlign: "left",
                              padding: "11px 14px",
                              borderRadius: 11,
                              background: "var(--jewel-glass-soft)",
                              border: "1px solid var(--jewel-border)",
                              cursor: "pointer",
                              display: "grid",
                              gap: 4,
                              minWidth: 0,
                              overflow: "hidden",
                            }}
                          >
                            <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center", minWidth: 0 }}>
                              <code style={{ color: "var(--jewel-gold)", fontSize: 13.5, minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{m.path}</code>
                              <small className="muted" style={{ whiteSpace: "nowrap", flexShrink: 0 }}>
                                {m.symbols} {vi ? "hàm/lớp" : "symbols"} · {m.lines} {vi ? "dòng" : "lines"}
                              </small>
                            </div>
                            {m.top_symbols.length > 0 && (
                              <div style={{ fontSize: 12.5, color: "var(--muted)", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                                {vi ? "Chứa:" : "Defines:"} {m.top_symbols.join(", ")}
                              </div>
                            )}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  <div style={{ display: "grid", gap: 16, alignContent: "start", minWidth: 0 }}>
                    {insights.entrypoints.length > 0 && (
                      <div style={{ display: "grid", gap: 8, minWidth: 0 }}>
                        <strong style={{ fontSize: 15.5, color: "var(--text)" }}>
                          {vi ? "Điểm khởi chạy ứng dụng (Entrypoints)" : "Application Entrypoints"}
                        </strong>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, minWidth: 0 }}>
                          {insights.entrypoints.map((ep) => (
                            <button
                              key={ep.path}
                              type="button"
                              className="source-chip"
                              style={{ maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis" }}
                              onClick={() => openSource(ep.path, 1)}
                            >
                              <Icon name="code" size={12} />
                              <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{ep.path}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {insights.run_hints.length > 0 && (
                      <div style={{ display: "grid", gap: 8, minWidth: 0 }}>
                        <strong style={{ fontSize: 15.5, color: "var(--text)" }}>
                          {vi ? "Gợi ý lệnh cài đặt & chạy dự án" : "Detected setup & run commands"}
                        </strong>
                        <div style={{ display: "grid", gap: 6, minWidth: 0 }}>
                          {insights.run_hints.map((h, i) => (
                            <div
                              key={`${h.file}-${i}`}
                              style={{
                                padding: "9px 12px",
                                borderRadius: 10,
                                background: "var(--jewel-glass-soft)",
                                border: "1px solid var(--jewel-border)",
                                display: "flex",
                                justifyContent: "space-between",
                                alignItems: "center",
                                gap: 10,
                                flexWrap: "wrap",
                                minWidth: 0,
                                overflow: "hidden",
                              }}
                            >
                              <span style={{ fontSize: 13.5, fontWeight: 600, flexShrink: 0 }}>{h.label}</span>
                              <code style={{ color: "var(--jewel-aqua)", fontSize: 13, wordBreak: "break-all" }}>{h.command}</code>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              </section>
            )}

            {/* 5. Collapsible Languages & Architecture Layers */}
            <section className="jewel-card">
              <div className="project-folders" style={{ borderTop: "none" }}>
                <details className="folder-disclosure" style={{ borderTop: "none" }}>
                  <summary>
                    <Icon name="folder" size={18} />
                    {vi
                      ? `Ngôn ngữ lập trình (${data.languages.length}) & Kiến trúc hệ thống (${layers.length} tầng)`
                      : `Languages (${data.languages.length}) & System Architecture (${layers.length} layers)`}
                  </summary>
                  <div style={{ display: "grid", gap: 18, paddingTop: 10 }}>
                    {data.languages.length > 0 && (
                      <ul className="language-list" style={{ paddingLeft: 4 }}>
                        {data.languages.map((l) => (
                          <li key={l.name}>
                            <strong>{l.name}</strong>
                            <span>
                              {l.files.toLocaleString(locale)} {vi ? "tệp" : l.files === 1 ? "file" : "files"}
                              {l.percent != null && ` · ${l.percent.toLocaleString(locale)}%`}
                            </span>
                            {l.percent != null && <progress aria-label={l.name} value={l.percent} max={100} />}
                          </li>
                        ))}
                      </ul>
                    )}

                    {layers.length > 0 && (
                      <div className="layer-tree">
                        {layers.map((layer) => (
                          <details key={layer.id} className="folder-disclosure layer-folder">
                            <summary>
                              <Icon name="folder" size={15} />
                              {layer.label}
                              <small>{layer.count.toLocaleString(locale)}</small>
                            </summary>
                            <ul>
                              {layer.samples.map((sample) => (
                                <li key={sample}>{layer.id === "external" ? sample : sourceButton(sample)}</li>
                              ))}
                            </ul>
                          </details>
                        ))}
                      </div>
                    )}
                  </div>
                </details>
              </div>
            </section>
          </div>
        );
      }}
    </ReadView>
  );
}
