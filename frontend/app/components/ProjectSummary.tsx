"use client";

import { useCallback, useState } from "react";
import { api, type Repo, type RepoSummary, type SourceLocation } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon, { type IconName } from "./Icon";
import { ReadView, useRead } from "./WorkspaceUI";

const CAP_ICONS: Record<string, IconName> = {
  auth: "key",
  commerce: "zap",
  ai_search: "sparkles",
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

interface FeatureRow {
  id: string;
  title: string;
  desc: string;
  icon: IconName;
  status: "code" | "docs" | "partial";
  sourceCount: number;
  files: string[];
  line?: number;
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
  const uiFiles = (data.ui_pages ?? []).map((p) => p.file_path).filter(Boolean);
  const layerDataFiles = (data.architecture_layers ?? [])
    .filter((l) => /data|db|model|storage|persist/i.test(`${l.id} ${l.label}`))
    .flatMap((l) => l.samples ?? []);
  const caps = data.domain_capabilities ?? [];

  for (const cap of caps) {
    const files = cap.files ?? [];
    const used = new Set<string>();

    const entryPath =
      pickByPattern(files, [/page\.|view|screen|component|frontend|ui|cli|main\.|app\.|index\./], used) ||
      files[0] ||
      uiFiles[0] ||
      data.key_files?.[0] ||
      "";
    if (entryPath) used.add(entryPath);

    const processPath =
      pickByPattern(files, [/api|route|router|controller|handler|service|engine|worker|auth|search|core|logic/], used) ||
      files.find((f) => !used.has(f)) ||
      entryPath;
    if (processPath) used.add(processPath);

    const dataPath =
      pickByPattern(files, [/db|model|schema|query|queries|repo|store|migration|sql|prisma|cache|config/], used) ||
      files.find((f) => !used.has(f)) ||
      layerDataFiles.find((f) => !used.has(f)) ||
      processPath;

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
      flow: [
        {
          stage: vi ? "ĐIỂM VÀO" : "ENTRY",
          title: entryPath
            ? shortLabel(entryPath, vi ? "Điểm vào" : "Entrypoint")
            : vi
              ? "Giao diện / Lệnh gọi"
              : "UI / Invocation",
          path: entryPath,
          icon: "file",
        },
        {
          stage: vi ? "XỬ LÝ" : "PROCESS",
          title: processPath
            ? shortLabel(processPath, vi ? "Xử lý chính" : "Core handler")
            : vi
              ? "Xử lý nghiệp vụ"
              : "Business handler",
          path: processPath,
          icon: "cpu",
          highlight: true,
        },
        {
          stage: vi ? "DỮ LIỆU" : "DATA",
          title: dataPath
            ? shortLabel(dataPath, vi ? "Lưu trữ / Dữ liệu" : "Data layer")
            : vi
              ? "Dữ liệu / Kết quả"
              : "Data / Output",
          path: dataPath,
          icon: "layers",
        },
      ],
    });
  }

  const cards = data.feature_cards ?? [];
  for (const card of cards) {
    if (rows.length >= 8) break;
    if (!card.path || card.path === "chưa xác định") continue;
    if (rows.some((r) => r.files.includes(card.path) && r.title.toLowerCase() === card.title.toLowerCase())) {
      continue;
    }
    const secondary = layerDataFiles[0] || data.key_files?.find((k) => k !== card.path) || card.path;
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
          title: uiFiles[0] ? shortLabel(uiFiles[0], card.title) : shortLabel(card.path, card.title),
          path: uiFiles[0] || card.path,
          line: uiFiles[0] ? 1 : card.line,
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
          title: shortLabel(secondary, vi ? "Dữ liệu" : "Data"),
          path: secondary,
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
  const [expandedRowId, setExpandedRowId] = useState<string | null>(null);
  const [showSkipped, setShowSkipped] = useState(false);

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

        const filesRead = data.kpi?.files_read ?? repo.snapshot?.file_count ?? 0;
        const filesTotal = Math.max(filesRead, data.kpi?.total_files ?? filesRead + skippedFiles.length);
        const skippedCount = Math.max(skippedFiles.length, filesTotal - filesRead);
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
              <div className="jewel-hero-visual" aria-hidden="true" />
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
                  ) : (
                    <span className="jewel-status-pill is-warn" style={{ fontSize: 12 }}>
                      {vi ? "Không có README · Đọc trực tiếp từ mã nguồn" : "No README · Inferred from code"}
                    </span>
                  )}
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

            {/* Expandable Skipped Files Drawer */}
            {showSkipped && (
              <section className="jewel-skipped-panel" aria-label={vi ? "Danh sách tệp bỏ qua" : "Skipped files"}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
                  <strong style={{ fontSize: 15 }}>
                    {vi ? "Phạm vi quét & tệp bỏ qua" : "Scan coverage & skipped files"}
                  </strong>
                  <button type="button" className="jewel-ghost-btn" onClick={() => setShowSkipped(false)}>
                    {vi ? "Đóng" : "Close"}
                  </button>
                </div>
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

            {/* 1.5 Quick Access: Smart Onboarding Runbook & Real-World Security Audit */}
            {onSwitchTab && (
              <section className="jewel-card" style={{ display: "grid", gap: 12 }}>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))", gap: 12 }}>
                  <button
                    type="button"
                    onClick={() => onSwitchTab("onboarding")}
                    style={{
                      textAlign: "left",
                      padding: "14px 16px",
                      borderRadius: 12,
                      background: "var(--jewel-glass-soft)",
                      border: "1px solid rgba(46, 229, 157, 0.3)",
                      cursor: "pointer",
                      display: "grid",
                      gap: 5,
                    }}
                  >
                    <strong style={{ color: "var(--jewel-mint)", fontSize: 15 }}>
                      {vi ? "Lộ trình Tiếp quản & .env Runbook →" : "Onboarding Runbook & .env →"}
                    </strong>
                    <span className="muted" style={{ fontSize: 13.5 }}>
                      {vi
                        ? "Xem thứ tự 5–8 tệp cần đọc đầu tiên, danh sách biến môi trường bắt buộc và lệnh chạy thật."
                        : "Ordered must-read files, required .env keys, and verified setup/run commands."}
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => onSwitchTab("security")}
                    style={{
                      textAlign: "left",
                      padding: "14px 16px",
                      borderRadius: 12,
                      background: "var(--jewel-glass-soft)",
                      border: "1px solid rgba(252, 211, 77, 0.3)",
                      cursor: "pointer",
                      display: "grid",
                      gap: 5,
                    }}
                  >
                    <strong style={{ color: "var(--jewel-gold)", fontSize: 15 }}>
                      {vi ? "Quét Bảo mật & Lộ Secret →" : "Security & Secret Audit →"}
                    </strong>
                    <span className="muted" style={{ fontSize: 13.5 }}>
                      {vi
                        ? "Kiểm tra lộ API key/mật khẩu cứng, SQL Injection, XSS, CORS sai kèm cách vá và chẩn đoán AI."
                        : "Scan for hardcoded secrets, SQLi, command injection, XSS, and CORS risks with AI fix hints."}
                    </span>
                  </button>
                </div>
              </section>
            )}

            {/* 2. Interactive Discovered Features Table with Clickable Evidence Sources */}
            <section className="jewel-card">
              <div className="jewel-card-head">
                <div>
                  <h2>{vi ? "Chức năng phát hiện" : "Discovered Features"}</h2>
                  <p>
                    {vi
                      ? "Chọn một dòng để xem Luồng thực thi bên dưới, hoặc bấm thẳng vào cột Nguồn để mở các tệp bằng chứng mã nguồn."
                      : "Select a row to inspect its Execution Flow below, or click the Sources button to open evidence files."}
                  </p>
                </div>
                {onSwitchTab && (
                  <button type="button" className="jewel-ghost-btn" onClick={() => onSwitchTab("features")}>
                    {vi
                      ? `Mở bản đồ chức năng (${Math.max(rows.length, data.api_endpoints?.length || 0)}) →`
                      : `Open Feature Map (${Math.max(rows.length, data.api_endpoints?.length || 0)}) →`}
                  </button>
                )}
              </div>

              {rows.length > 0 ? (
                <div style={{ overflowX: "auto" }}>
                  <table className="jewel-feature-table">
                    <thead>
                      <tr>
                        <th>{vi ? "CHỨC NĂNG" : "FEATURE"}</th>
                        <th>{vi ? "NGƯỜI DÙNG LÀM ĐƯỢC GÌ" : "WHAT USERS CAN DO"}</th>
                        <th>{vi ? "TRẠNG THÁI" : "STATUS"}</th>
                        <th style={{ textAlign: "right" }}>{vi ? "NGUỒN BẰNG CHỨNG" : "EVIDENCE SOURCES"}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.slice(0, 8).map((row, idx) => {
                        const isSel = idx === safeIdx;
                        const isOpen = expandedRowId === row.id;
                        return (
                          <tr
                            key={row.id}
                            className={`jewel-feature-row${isSel ? " is-selected" : ""}`}
                            onClick={() => setSelectedIdx(idx)}
                          >
                            <td>
                              <div className="jewel-feat-cell">
                                <span className="jewel-feat-icon">
                                  <Icon name={row.icon} size={16} />
                                </span>
                                <span>{row.title}</span>
                              </div>
                            </td>
                            <td>
                              <div>{row.desc}</div>
                              {isOpen && row.files.length > 0 && (
                                <div
                                  style={{
                                    display: "flex",
                                    flexWrap: "wrap",
                                    gap: 6,
                                    marginTop: 10,
                                    paddingTop: 10,
                                    borderTop: "1px solid var(--jewel-border)",
                                  }}
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  {row.files.map((fp) => (
                                    <button
                                      key={fp}
                                      type="button"
                                      className="jewel-ghost-btn"
                                      style={{ padding: "4px 10px", fontSize: 12.5, color: "var(--jewel-mint)" }}
                                      onClick={() => openSource(fp, row.line)}
                                    >
                                      <Icon name="file" size={13} />
                                      <span>{fp}</span>
                                      <Icon name="upRight" size={12} />
                                    </button>
                                  ))}
                                </div>
                              )}
                            </td>
                            <td>
                              <button
                                type="button"
                                className={`jewel-status-pill${
                                  row.status === "docs" ? " is-docs" : row.status === "partial" ? " is-warn" : ""
                                }`}
                                style={{ cursor: row.files.length ? "pointer" : "default" }}
                                title={vi ? "Bấm để mở tệp bằng chứng đầu tiên" : "Click to open primary code evidence"}
                                onClick={(e) => {
                                  e.stopPropagation();
                                  setSelectedIdx(idx);
                                  if (row.files[0]) openSource(row.files[0], row.line);
                                }}
                              >
                                <span className="jewel-dot" aria-hidden="true" />
                                {row.status === "code"
                                  ? vi
                                    ? "Có bằng chứng mã"
                                    : "Code verified"
                                  : vi
                                    ? "Chỉ có tài liệu"
                                    : "Docs only"}
                              </button>
                            </td>
                            <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                              <div style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                                <button
                                  type="button"
                                  className="jewel-ghost-btn"
                                  style={{ padding: "5px 11px", fontSize: 13 }}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    setSelectedIdx(idx);
                                    if (row.files.length <= 1 && row.files[0]) {
                                      openSource(row.files[0], row.line);
                                    } else {
                                      setExpandedRowId((cur) => (cur === row.id ? null : row.id));
                                    }
                                  }}
                                >
                                  <span>
                                    {row.sourceCount} {vi ? "nguồn" : "sources"} {isOpen ? "▾" : "›"}
                                  </span>
                                </button>
                                {row.files[0] && (
                                  <button
                                    type="button"
                                    className="jewel-aqua-link"
                                    title={vi ? `Mở nhanh ${row.files[0]}` : `Open ${row.files[0]}`}
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      openSource(row.files[0], row.line);
                                    }}
                                  >
                                    <Icon name="upRight" size={14} />
                                  </button>
                                )}
                              </div>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted" style={{ margin: 0 }}>
                  {vi
                    ? "Chưa phát hiện nhóm chức năng nghiệp vụ rõ rệt trong các tệp đã quét."
                    : "No business feature groups were detected in the scanned files."}
                </p>
              )}
            </section>

            {/* 3. Interactive 3-Step Execution Flow Diagram */}
            {selected && (
              <section className="jewel-card">
                <div className="jewel-card-head">
                  <div>
                    <h2>{vi ? "Luồng thực thi" : "Execution Flow"}</h2>
                    <p>
                      {selected.title} · {vi ? "Phân tích tĩnh — bấm từng bước để nhảy thẳng vào dòng mã" : "Static analysis — click any step to open code"}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="jewel-ghost-btn"
                    onClick={() => openSource(selected.flow[1].path || selected.flow[0].path, selected.flow[1].line)}
                  >
                    <span>{vi ? "Mở bằng chứng" : "Open evidence"}</span>
                    <Icon name="upRight" size={14} />
                  </button>
                </div>

                <div className="jewel-flow-track" role="list" aria-label={vi ? "Sơ đồ luồng thực thi 3 bước" : "3-step execution flow"}>
                  {selected.flow.map((node, i) => (
                    <div key={`${selected.id}-${node.stage}`} style={{ display: "contents" }}>
                      {i > 0 && (
                        <div className="jewel-flow-arrow" aria-hidden="true">
                          <Icon name="arrow" size={18} />
                        </div>
                      )}
                      <button
                        type="button"
                        role="listitem"
                        className={`jewel-flow-node${node.highlight ? " is-highlight" : ""}`}
                        onClick={() => openSource(node.path, node.line)}
                        disabled={!node.path}
                        title={node.path ? `${vi ? "Mở tệp" : "Open file"}: ${node.path}` : undefined}
                      >
                        <span className="jewel-flow-stage">{node.stage}</span>
                        <div className="jewel-flow-body">
                          <span className="jewel-flow-icon">
                            <Icon name={node.icon} size={17} />
                          </span>
                          <div className="jewel-flow-text">
                            <strong>{node.title}</strong>
                            <code>{node.path || (vi ? "Không có tệp khớp" : "No matched file")}</code>
                          </div>
                        </div>
                      </button>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* 4. Deep Code-First Project Breakdown (Especially vital when README is missing!) */}
            {insights && (
              <section className="jewel-card">
                <div className="jewel-card-head">
                  <div>
                    <h2>
                      {!insights.has_readme
                        ? vi
                          ? "Giải mã chi tiết từ mã nguồn (Dự án không có README)"
                          : "Deep Code Breakdown (No README Detected)"
                        : vi
                          ? "Bản đồ Cấu trúc, Module trọng tâm & Cách khởi chạy"
                          : "Directory Map, Core Modules & Setup Hints"}
                    </h2>
                    <p>
                      {vi
                        ? "Tự động phân tích từng thư mục, tệp lõi giàu hàm/lớp nhất và lệnh cài đặt trực tiếp từ mã nguồn thật."
                        : "Automatically derived from real directory layout, symbol-rich modules, entrypoints, and manifests."}
                    </p>
                  </div>
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(300px, 1fr))", gap: 18 }}>
                  {/* Folder roles */}
                  {insights.directory_roles.length > 0 && (
                    <div style={{ display: "grid", gap: 10, alignContent: "start" }}>
                      <strong style={{ fontSize: 15.5, color: "var(--text)" }}>
                        {vi ? "Vai trò từng thư mục chính" : "Key directory roles"}
                      </strong>
                      <div style={{ display: "grid", gap: 8 }}>
                        {insights.directory_roles.map((d) => (
                          <div
                            key={d.name}
                            style={{
                              padding: "11px 14px",
                              borderRadius: 11,
                              background: "var(--jewel-glass-soft)",
                              border: "1px solid var(--jewel-border)",
                              display: "flex",
                              justifyContent: "space-between",
                              alignItems: "center",
                              gap: 10,
                            }}
                          >
                            <div style={{ minWidth: 0 }}>
                              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                <code style={{ color: "var(--jewel-mint)", fontWeight: 700 }}>{d.name}/</code>
                                <small className="muted">
                                  {d.files} {vi ? "tệp" : "files"}
                                </small>
                              </div>
                              <div style={{ fontSize: 13.5, color: "var(--muted)", marginTop: 2 }}>{d.role}</div>
                            </div>
                            {d.sample && onOpen && (
                              <button
                                type="button"
                                className="jewel-ghost-btn"
                                style={{ padding: "4px 9px", fontSize: 12, flexShrink: 0 }}
                                onClick={() => openSource(d.sample)}
                              >
                                {vi ? "Mở" : "Open"} ↗
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Core symbol-rich modules + run hints */}
                  <div style={{ display: "grid", gap: 16, alignContent: "start" }}>
                    {insights.key_modules.length > 0 && (
                      <div style={{ display: "grid", gap: 10 }}>
                        <strong style={{ fontSize: 15.5, color: "var(--text)" }}>
                          {vi ? "Các tệp xử lý lõi (nên đọc trước tiên)" : "Core logic files (start reading here)"}
                        </strong>
                        <div style={{ display: "grid", gap: 8 }}>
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
                              }}
                            >
                              <div style={{ display: "flex", justifyContent: "space-between", gap: 8, alignItems: "center" }}>
                                <code style={{ color: "var(--jewel-gold)", fontSize: 13.5 }}>{m.path}</code>
                                <small className="muted" style={{ whiteSpace: "nowrap" }}>
                                  {m.symbols} {vi ? "hàm/lớp" : "symbols"} · {m.lines} {vi ? "dòng" : "lines"}
                                </small>
                              </div>
                              {m.top_symbols.length > 0 && (
                                <div style={{ fontSize: 12.5, color: "var(--muted)" }}>
                                  {vi ? "Chứa:" : "Defines:"} {m.top_symbols.join(", ")}
                                </div>
                              )}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {insights.run_hints.length > 0 && (
                      <div style={{ display: "grid", gap: 8 }}>
                        <strong style={{ fontSize: 15.5, color: "var(--text)" }}>
                          {vi ? "Gợi ý lệnh cài đặt & chạy dự án" : "Detected setup & run commands"}
                        </strong>
                        <div style={{ display: "grid", gap: 6 }}>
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
                              }}
                            >
                              <span style={{ fontSize: 13.5, fontWeight: 600 }}>{h.label}</span>
                              <code style={{ color: "var(--jewel-aqua)", fontSize: 13 }}>{h.command}</code>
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
