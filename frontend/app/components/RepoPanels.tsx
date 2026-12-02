"use client";

import CardGrid from "./CardGrid";
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { api, type AskResult, type Contributor, type FileDetail, type RepoSummary, type SourceLocation, type Repo } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import FileTree from "./FileTree";
import FileMap from "./FileMap";
import DependencyMap from "./DependencyMap";
export { DependencyMap as Graph };
import Icon from "./Icon";
import CodeEditPanel from "./CodeEdit";
import ReportExportModal from "./ReportExportModal";
import { messageOf, ReadView, Status, useRead } from "./WorkspaceUI";

function sourceUrl(repo: Repo, sha: string, path: string, start?: number | null, end?: number | null) {
  const file = path.split("/").map(encodeURIComponent).join("/");
  const lines = start ? "#L" + start + (end && end > start ? "-L" + end : "") : "";
  return (
    "https://github.com/" +
    encodeURIComponent(repo.owner) +
    "/" +
    encodeURIComponent(repo.name) +
    "/blob/" +
    encodeURIComponent(sha) +
    "/" +
    file +
    lines
  );
}

function avatarColor(name: string) {
  let h = 0;
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360;
  return `hsl(${h} 55% 42%)`;
}

function avatarInitials(name: string) {
  return name.split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
}

// ─── AI & Structural Summary sub-component ───────────────────────────────────
function AISummaryBox({ repo, onOpen }: { repo: Repo; onOpen?: (source: SourceLocation) => void }) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [data, setData] = useState<RepoSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [open, setOpen] = useState(true);
  const [tilt, setTilt] = useState("");
  const commitSha = repo.snapshot?.commit_sha || "";

  function onTiltMove(e: React.MouseEvent<HTMLDivElement>) {
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const rx = ((e.clientY - rect.top) / rect.height - 0.5) * -3;
    const ry = ((e.clientX - rect.left) / rect.width - 0.5) * 3;
    setTilt(`perspective(1100px) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`);
  }

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    api.summary(repo.id, locale)
      .then((res) => { if (alive) { setData(res); setLoading(false); } })
      .catch((e) => { if (alive) { setError(messageOf(e)); setLoading(false); } });
    return () => { alive = false; };
  }, [repo.id, locale]);

  const catLabels: Array<[keyof NonNullable<RepoSummary["tech_categories"]>, string]> = [
    ["frontend", "Frontend"],
    ["mobile_desktop", vi ? "Mobile / Desktop" : "Mobile / Desktop"],
    ["backend", "Backend"],
    ["database", vi ? "Cơ sở dữ liệu" : "Database"],
    ["devops_testing", "DevOps & Test"],
  ];

  return (
    <div
      className="overview-summary-box tilt-3d-card"
      style={tilt ? { transform: tilt } : undefined}
      onMouseMove={onTiltMove}
      onMouseLeave={() => setTilt("")}
    >
      <button type="button" aria-expanded={open} className="overview-summary-header" onClick={() => setOpen((o) => !o)}>
        <span className="overview-summary-badge">
          <Icon name="sparkles" size={14} />
          {data?.ai_generated
            ? (vi ? "Tổng quan Kiến trúc AI" : "AI Architecture Overview")
            : (vi ? "Tổng quan Toàn diện Dự án" : "Comprehensive Project Overview")}
        </span>
        {data?.app_kind_label && (
          <span className="preview-app-type-pill">{data.app_kind_label}</span>
        )}
        <span style={{ marginLeft: "auto", fontSize: "12px", opacity: 0.7 }}>{open ? "▲" : "▼"}</span>
      </button>
      {open && (
        <div className="overview-summary-body">
          {loading ? (
            <span className="overview-summary-loading">
              <span className="spinner" /> {vi ? "Đang tổng hợp thông tin dự án..." : "Synthesizing project overview..."}
            </span>
          ) : error ? (
            <p className="notice error" style={{ marginTop: 8 }}>{error}</p>
          ) : data ? (
            <div className="summary-structured">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: 8 }}>
                <div className="muted" style={{ fontSize: 13 }}>
                  {data.analyzed_at
                    ? (vi ? `Phân tích lúc: ${new Date(data.analyzed_at).toLocaleString("vi-VN")}` : `Analyzed: ${new Date(data.analyzed_at).toLocaleString("en-US")}`)
                    : null}
                </div>
                <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <button
                    type="button"
                    className="quiet small"
                    onClick={() =>
                      window.dispatchEvent(
                        new CustomEvent("archaeologist:ask", {
                          detail: { prompt: vi ? "Tóm tắt kiến trúc và luồng chính của dự án này?" : "Summarize the architecture and main flows of this project?" },
                        })
                      )
                    }
                  >
                    💬 {vi ? "Hỏi Chatbox" : "Ask Chatbox"}
                  </button>
                  {data.key_files?.[0] && (
                    <button
                      type="button"
                      className="quiet small"
                      onClick={() => onOpen?.({ path: data.key_files[0], commit_sha: commitSha })}
                    >
                      📂 {vi ? "Mở mã nguồn" : "Open source"}
                    </button>
                  )}
                </div>
              </div>

              <div style={{ whiteSpace: "pre-wrap", lineHeight: 1.75 }}>{data.summary}</div>

              {/* 2. Thẻ KPI */}
              {data.kpi && (
                <div className="dash-kpi-grid">
                  <div className="dash-kpi-card"><span>{vi ? "Tổng tệp" : "Total files"}</span><strong>{data.kpi.total_files.toLocaleString()}</strong></div>
                  <div className="dash-kpi-card"><span>{vi ? "Tệp đã đọc" : "Files read"}</span><strong>{data.kpi.files_read.toLocaleString()}</strong></div>
                  <div className="dash-kpi-card"><span>{vi ? "Hàm / Lớp" : "Symbols"}</span><strong>{data.kpi.symbols.toLocaleString()}</strong></div>
                  <div className="dash-kpi-card"><span>Endpoint</span><strong>{data.kpi.endpoints.toLocaleString()}</strong></div>
                  <div className="dash-kpi-card"><span>{vi ? "Phụ thuộc" : "Dependencies"}</span><strong>{data.kpi.dependencies.toLocaleString()}</strong></div>
                  <div className="dash-kpi-card"><span>Commit</span><strong>{data.kpi.commits.toLocaleString()}</strong></div>
                  <div className="dash-kpi-card"><span>{vi ? "Người đóng góp" : "Contributors"}</span><strong>{data.kpi.contributors.toLocaleString()}</strong></div>
                </div>
              )}

              {/* 3. Dự án này là gì */}
              {data.project_profile && (
                <div className="dash-profile-grid">
                  <div className="dash-profile-item"><strong>{vi ? "Đề tài & Loại hình" : "Topic"}</strong>{data.project_profile.topic}</div>
                  <div className="dash-profile-item"><strong>{vi ? "Mục đích" : "Purpose"}</strong>{data.project_profile.purpose}</div>
                  <div className="dash-profile-item"><strong>{vi ? "Đối tượng sử dụng" : "Audience"}</strong>{data.project_profile.audience}</div>
                  <div className="dash-profile-item"><strong>{vi ? "Vấn đề giải quyết" : "Problem solved"}</strong>{data.project_profile.problem_solved}</div>
                </div>
              )}

              {/* 4. Lưới Chức năng chính */}
              {data.feature_cards && data.feature_cards.length > 0 && (
                <div className="summary-section">
                  <h4>{vi ? "Chức năng chính (kèm bằng chứng)" : "Core Features (with Evidence)"}</h4>
                  <div className="dash-feature-grid">
                    {data.feature_cards.map((fc, idx) => (
                      <div key={idx} className="dash-feature-card">
                        <strong style={{ fontSize: 14 }}>{fc.title}</strong>
                        <p className="muted" style={{ fontSize: 13 }}>{fc.desc}</p>
                        {fc.path !== "chưa xác định" ? (
                          <button
                            type="button"
                            className="feature-chip clickable"
                            style={{ alignSelf: "flex-start" }}
                            onClick={() => onOpen?.({ path: fc.path, commit_sha: commitSha, line_start: fc.line })}
                          >
                            {fc.path}:{fc.line}
                          </button>
                        ) : (
                          <span className="feature-chip muted-chip">chưa xác định</span>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {data.languages && data.languages.length > 0 && (
                <div className="summary-section">
                  <h4>{vi ? "Ngôn ngữ lập trình sử dụng" : "Programming Languages"}</h4>
                  <div className="lang-breakdown-grid">
                    {data.languages.map((lg) => (
                      <div key={lg.name} className="lang-breakdown-item">
                        <div className="lang-breakdown-top">
                          <span>{lg.name}</span>
                          <span className="muted">
                            {lg.files} {vi ? "tệp" : "files"}
                            {lg.percent !== undefined ? ` (${lg.percent}%)` : ""}
                          </span>
                        </div>
                        <div className="lang-bar-track">
                          <div
                            className="lang-bar-fill"
                            style={{ width: `${Math.max(4, lg.percent ?? 10)}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 6. Sơ đồ kiến trúc tương tác */}
              {data.architecture_layers && data.architecture_layers.length > 0 && (
                <div className="summary-section">
                  <h4>{vi ? "Sơ đồ kiến trúc hệ thống" : "System Architecture Layers"}</h4>
                  <div className="dash-arch-flow">
                    {data.architecture_layers.map((layer) => (
                      <div key={layer.id} className="dash-arch-node">
                        <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 650, fontSize: 13.5 }}>
                          <span>{layer.label}</span>
                          <span style={{ color: "var(--accent)", fontFamily: "var(--mono)" }}>{layer.count}</span>
                        </div>
                        <div className="feature-chips">
                          {layer.samples.map((smp) =>
                            smp.includes("/") ? (
                              <button
                                key={smp}
                                type="button"
                                className="feature-chip clickable"
                                onClick={() => onOpen?.({ path: smp, commit_sha: commitSha })}
                              >
                                {smp.split("/").pop()}
                              </button>
                            ) : (
                              <span key={smp} className="feature-chip muted-chip">{smp}</span>
                            )
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 7. 4 MỤC PHÂN TÍCH CHÍNH */}
              {data.four_pillars && data.four_pillars.length > 0 && (
                <div className="summary-section">
                  <h4>{vi ? "4 Mục phân tích chính" : "4 Main Analysis Pillars"}</h4>
                  <div className="dash-pillars-grid">
                    {data.four_pillars.map((pl) => (
                      <div key={pl.id} className="dash-pillar-card">
                        <div className="dash-pillar-head">
                          <div>
                            <strong style={{ fontSize: 14.5 }}>{pl.title}</strong>
                            <div className="muted" style={{ fontSize: 12.5, marginTop: 2 }}>
                              {vi
                                ? `Đã đọc ${pl.files_read}/${pl.files_total} tệp · trích xuất ${pl.extracted_count} chi tiết · ${pl.evidence_count} bằng chứng`
                                : `Read ${pl.files_read}/${pl.files_total} files · ${pl.extracted_count} items · ${pl.evidence_count} evidence`}
                            </div>
                          </div>
                          <div
                            className="dash-cov-ring"
                            style={{
                              background: `conic-gradient(var(--accent) ${pl.coverage_pct * 3.6}deg, var(--well) 0deg)`,
                            }}
                            title={`${pl.coverage_pct}%`}
                          >
                            <span>{Math.round(pl.coverage_pct)}%</span>
                          </div>
                        </div>

                        {pl.highlights.length > 0 && (
                          <div className="feature-chips">
                            {pl.highlights.map((hl, i) =>
                              hl.path && hl.path !== "chưa xác định" ? (
                                <button
                                  key={i}
                                  type="button"
                                  className="feature-chip clickable"
                                  onClick={() => onOpen?.({ path: hl.path, commit_sha: commitSha, line_start: hl.line })}
                                >
                                  {hl.label} ({hl.path.split("/").pop()}:{hl.line})
                                </button>
                              ) : (
                                <span key={i} className="feature-chip muted-chip">{hl.label}</span>
                              )
                            )}
                          </div>
                        )}

                        {pl.low_coverage_warning && (
                          <div style={{ fontSize: 12, color: "var(--warning)", background: "var(--warning-bg)", padding: "7px 10px", borderRadius: 8 }}>
                            <strong>⚠ {vi ? "Chưa đọc đủ" : "Incomplete coverage"}</strong>
                            {pl.skipped_files.length > 0 && (
                              <div style={{ marginTop: 4 }}>
                                {pl.skipped_files.map((sk) => (
                                  <div key={sk.path}>• {sk.path} ({sk.reason})</div>
                                ))}
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* 8. Dòng thời gian Git */}
              {data.git_timeline && data.git_timeline.length > 0 && (
                <div className="summary-section">
                  <h4>{vi ? "Dòng thời gian Git (Commit gần đây)" : "Git Commit Timeline"}</h4>
                  <div className="dash-git-bars" role="img" aria-label={vi ? "Biểu đồ commit theo ngày" : "Daily commit chart"}>
                    {(() => {
                      const maxC = Math.max(1, ...data.git_timeline.map((d) => d.commits));
                      return data.git_timeline.map((d) => (
                        <div
                          key={d.date}
                          className="dash-git-bar"
                          style={{ height: `${Math.max(12, Math.round((d.commits * 100) / maxC))}%` }}
                          title={`${d.date}: ${d.commits} commits`}
                        />
                      ));
                    })()}
                  </div>
                </div>
              )}

              <div className="summary-3cols">
                {data.main_features && data.main_features.length > 0 && (
                  <div className="summary-subcard">
                    <h4>{vi ? "Chức năng & Thành phần chính" : "Key Pages & Endpoints"}</h4>
                    <div className="feature-chips">
                      {(data.ui_pages || []).slice(0, 6).map((pg) => (
                        <button
                          key={pg.file_path}
                          type="button"
                          className="feature-chip clickable"
                          onClick={() => onOpen?.({ path: pg.file_path, commit_sha: commitSha })}
                          title={pg.file_path}
                        >
                          {vi ? `Trang ${pg.route}` : `Page ${pg.route}`}
                        </button>
                      ))}
                      {(data.ui_pages?.length || 0) > 6 && (
                        <span className="feature-chip muted-chip">
                          +{(data.ui_pages?.length || 0) - 6} {vi ? "trang khác" : "more pages"}
                        </span>
                      )}
                      {(data.api_endpoints || []).slice(0, 6).map((ep) => (
                        <span key={ep} className="feature-chip">API {ep}</span>
                      ))}
                      {(data.api_endpoints?.length || 0) > 6 && (
                        <span className="feature-chip muted-chip">
                          +{(data.api_endpoints?.length || 0) - 6} {vi ? "API khác" : "more APIs"}
                        </span>
                      )}
                      {(!data.ui_pages?.length && !data.api_endpoints?.length) &&
                        data.main_features.slice(0, 8).map((feat) => (
                          <span key={feat} className="feature-chip">{feat}</span>
                        ))}
                    </div>
                  </div>
                )}

                {data.previous_work && data.previous_work.length > 0 ? (
                  <div className="summary-subcard">
                    <h4>{vi ? "Người đi trước đã làm gì" : "Previous Contributors"}</h4>
                    <ul className="contrib-mini-list">
                      {data.previous_work.map((p) => (
                        <li key={p.name}>
                          <strong>{p.name}</strong> ({p.commits} commits)
                          {p.latest_msg && <span className="muted"> — {p.latest_msg.slice(0, 65)}</span>}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : data.directories && data.directories.length > 0 ? (
                  <div className="summary-subcard">
                    <h4>{vi ? "Cấu trúc thư mục chính" : "Main Directories"}</h4>
                    <div className="feature-chips">
                      {data.directories.map((d) => (
                        <span key={d.name} className="feature-chip">
                          {d.name}/ ({d.files} {vi ? "tệp" : "files"})
                        </span>
                      ))}
                    </div>
                  </div>
                ) : null}
              </div>

              {(data.tech_categories || data.technologies.length > 0) && (
                <div className="summary-section">
                  <h4>{vi ? "Công nghệ, Framework & Thư viện sử dụng" : "Tech Stack, Frameworks & Libraries"}</h4>
                  {data.tech_categories && (
                    <div className="tech-cat-list">
                      {catLabels.map(([catKey, catName]) => {
                        const items = data.tech_categories?.[catKey];
                        if (!items || items.length === 0) return null;
                        return (
                          <div key={catKey} className="tech-cat-row">
                            <span className="tech-cat-name">{catName}:</span>
                            <div className="summary-tags">
                              {items.map((tech) => (
                                <span key={tech} className="summary-tag">{tech}</span>
                              ))}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                  {data.package_deps && data.package_deps.length > 0 && (
                    <div className="tech-cat-row" style={{ marginTop: 8 }}>
                      <span className="tech-cat-name">{vi ? "Thư viện chính:" : "Key Packages:"}</span>
                      <div className="summary-tags">
                        {data.package_deps.slice(0, 12).map((pkg) => (
                          <span key={pkg} className="summary-tag muted-tag">{pkg}</span>
                        ))}
                        {data.package_deps.length > 12 && (
                          <span className="summary-tag muted-tag">+{data.package_deps.length - 12}</span>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : null}
        </div>
      )}
    </div>
  );
}

export function Overview({
  repo,
  location,
  onOpen,
  cited = [],
  editedFiles = {},
  onApplyEdit,
}: {
  repo: Repo;
  location?: SourceLocation | null;
  onOpen?: (source: SourceLocation) => void;
  cited?: SourceLocation[];
  editedFiles?: Record<string, string>;
  onApplyEdit?: (path: string, content: string) => void;
}) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const s = repo.snapshot!;
  const [zipBusy, setZipBusy] = useState(false);
  const [zipErr, setZipErr] = useState("");
  const [reportOpen, setReportOpen] = useState(false);
  const editedCount = Object.keys(editedFiles).length;
  const metrics = [
    { name: t.statFiles, key: "file_count" as const, icon: "file" as const },
    { name: t.statSymbols, key: "symbol_count" as const, icon: "code" as const },
    { name: t.statDeps, key: "dependency_count" as const, icon: "graph" as const },
    { name: t.statChunks, key: "chunk_count" as const, icon: "layers" as const },
  ];

  async function handleDownloadZip() {
    if (zipBusy) return;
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

  return (
    <div className="overview-combined">
      <section className="panel">
        <div className="overview-top-bar">
          <div>
            <h2>{vi ? "Tổng quan Dự án" : "Project Overview"}</h2>
            <p className="muted">
              {vi
                ? "Bức tranh toàn cảnh về mục tiêu, công nghệ, kiến trúc phụ thuộc và các chức năng cốt lõi của dự án."
                : "Executive overview of project purpose, tech stack, dependency architecture, and core capabilities."}
            </p>
          </div>
          <div className="export-actions-bar" style={{ marginTop: 0 }}>
            <button
              type="button"
              className="export-docx-btn"
              disabled={zipBusy}
              onClick={handleDownloadZip}
              title={vi ? "Tải toàn bộ dự án (gồm các tệp đã chỉnh sửa)" : "Download full project (.zip with edits)"}
            >
              {zipBusy ? <span className="spinner" /> : <Icon name="folder" size={15} />}
              {editedCount > 0
                ? (vi ? `Tải dự án đã sửa (${editedCount} tệp) .zip` : `Download edited (${editedCount}) .zip`)
                : (vi ? "Tải mã nguồn .zip" : "Download .zip")}
            </button>
            <button
              type="button"
              className="export-docx-btn"
              onClick={() => setReportOpen(true)}
              title={vi ? "Xuất báo cáo & Xem trước A4 (DOCX, PDF, MD)" : "Export report & A4 preview"}
            >
              <Icon name="file" size={15} />
              {vi ? "Xuất báo cáo" : "Export report"}
            </button>
          </div>
        </div>
        <ReportExportModal repoId={repo.id} open={reportOpen} onClose={() => setReportOpen(false)} />
        {zipErr && <p className="notice error">{zipErr}</p>}

        <AISummaryBox repo={repo} onOpen={onOpen} />

        <dl className="metrics" style={{ marginTop: 22 }}>
          {metrics.map(({ name, key, icon }) => {
            const values = (repo.snapshot_history || []).map((point) => point[key] ?? 0);
            const min = Math.min(...values),
              max = Math.max(...values);
            const points = values
              .map((v, i) =>
                [
                  2 + (i * 106) / (values.length - 1),
                  max === min ? 15 : 27 - ((v - min) * 24) / (max - min),
                ].join(","),
              )
              .join(" ");
            return (
              <div key={name} className="metric-card-tech">
                <div className="metric-card-head">
                  <dt>{name}</dt>
                  <span className="metric-icon-badge" aria-hidden="true">
                    <Icon name={icon} size={15} />
                  </span>
                </div>
                <dd>{(s[key] ?? 0).toLocaleString(vi ? "vi-VN" : "en-US")}</dd>
                {values.length >= 2 ? (
                  <svg
                    viewBox="0 0 110 30"
                    className="spark spark-animated"
                    role="img"
                    aria-label={name + " · " + values.join(" → ")}
                  >
                    <title>{values.join(" → ")}</title>
                    <polyline points={points} />
                  </svg>
                ) : (
                  <div className="metric-pulse-bar" aria-hidden="true"><span /></div>
                )}
              </div>
            );
          })}
        </dl>
        <p className="metric-note">
          {(repo.snapshot_history?.length || 0) > 1
            ? (vi ? "Xu hướng qua các phiên bản đã phân tích" : "Trend across indexed revisions") +
              " · " +
              repo.snapshot_history!.length
            : vi
              ? "Xu hướng biến động sẽ hiển thị từ lần phân tích thứ hai."
              : "Revision trends appear after a second indexed revision."}
        </p>
        <dl className="facts">
          <div>
            <dt>{t.factSha}</dt>
            <dd>
              <code>{s.commit_sha}</code>
            </dd>
          </div>
          <div>
            <dt>{t.factBranch}</dt>
            <dd>{s.branch || t.factBranchUnknown}</dd>
          </div>
        </dl>
      </section>

      {onOpen && (
        <DependencyMap repo={repo} location={location} onOpen={onOpen} />
      )}

      {onOpen && (
        <Files
          repo={repo}
          location={location ?? null}
          onOpen={onOpen}
          cited={cited}
          editedFiles={editedFiles}
          onApplyEdit={onApplyEdit}
        />
      )}
    </div>
  );
}

function CodeReader({
  file,
  location,
  onJumpLine,
}: {
  file: FileDetail;
  location: SourceLocation;
  onJumpLine?: (line: number) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const mark = useRef<HTMLElement>(null);
  const pre = useRef<HTMLPreElement>(null);
  const [lineLimit, setLineLimit] = useState(600);
  const [showOutline, setShowOutline] = useState(false);

  const start = location.line_start || 0;
  const end = location.line_end || start;
  const effectiveLimit = Math.max(lineLimit, end + 60);

  useEffect(() => {
    setLineLimit(600);
  }, [file.path]);

  useEffect(() => {
    const reader = pre.current;
    if (!reader) return;
    if (mark.current)
      reader.scrollTop += mark.current.getBoundingClientRect().top - reader.getBoundingClientRect().top - 48;
    reader.focus({ preventScroll: true });
    reader.scrollIntoView({ block: "nearest" });
  }, [location]);

  const rawLines = file.content.split("\n");
  const visibleSlice = rawLines.slice(0, effectiveLimit);
  const lines = visibleSlice.map((line, i) => String(i + 1).padStart(4) + "  " + line);

  const outline = rawLines
    .map((ln, idx) => {
      const m = ln.match(/^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?(?:def|class|function|interface|type)\s+([A-Za-z_][A-Za-z0-9_]*)/);
      return m ? { name: m[1], line: idx + 1 } : null;
    })
    .filter((x): x is { name: string; line: number } => Boolean(x))
    .slice(0, 30);

  function explainSelection() {
    const sel = typeof window !== "undefined" ? window.getSelection()?.toString().trim() : "";
    const prompt = sel
      ? (vi ? `Giải thích đoạn mã sau trong tệp ${file.path}:\n\`\`\`\n${sel.slice(0, 1200)}\n\`\`\`` : `Explain this code in ${file.path}:\n\`\`\`\n${sel.slice(0, 1200)}\n\`\`\``)
      : (vi ? `Giải thích vai trò và các hàm chính trong tệp ${file.path}.` : `Explain the role and main functions in ${file.path}.`);
    window.dispatchEvent(new CustomEvent("archaeologist:ask", { detail: { prompt } }));
  }

  return (
    <div className="reader">
      <div className="reader-head" style={{ flexWrap: "wrap", gap: 8 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <strong>{file.path.split("/").join(" / ")}</strong>
          <small className="lib-tag-chip">{file.language}</small>
          <small>{rawLines.length} {vi ? "dòng" : "lines"} · {file.commit_sha.slice(0, 8)}</small>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          {outline.length > 0 && (
            <button type="button" className="quiet small" onClick={() => setShowOutline((v) => !v)}>
              {vi ? `Cấu trúc (${outline.length})` : `Outline (${outline.length})`}
            </button>
          )}
          <button type="button" className="quiet small" onClick={explainSelection}>
            ✨ {vi ? "Giải thích đoạn đã chọn" : "Explain selection"}
          </button>
        </div>
      </div>

      {showOutline && outline.length > 0 && (
        <div className="reader-outline">
          {outline.map((item) => (
            <button
              key={`${item.name}-${item.line}`}
              type="button"
              className="feature-chip clickable"
              onClick={() => onJumpLine?.(item.line)}
            >
              {item.name}:{item.line}
            </button>
          ))}
        </div>
      )}

      <pre
        ref={pre}
        tabIndex={0}
        aria-label={vi ? "Mã nguồn kèm số dòng" : "Source code with line numbers"}
      >
        {start > 0 && start <= lines.length ? (
          <>
            {start > 1 && lines.slice(0, start - 1).join("\n") + "\n"}
            <mark ref={mark}>{lines.slice(start - 1, end).join("\n")}</mark>
            {end < lines.length && "\n" + lines.slice(end).join("\n")}
          </>
        ) : (
          lines.join("\n")
        )}
      </pre>

      {rawLines.length > visibleSlice.length && (
        <div style={{ padding: "8px 12px", borderTop: "1px solid var(--line)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <span className="muted" style={{ fontSize: 12.5 }}>
            {vi ? `Đang hiển thị ${visibleSlice.length}/${rawLines.length} dòng (tệp lớn)` : `Showing ${visibleSlice.length}/${rawLines.length} lines`}
          </span>
          <button type="button" className="quiet small" onClick={() => setLineLimit((n) => n + 600)}>
            {vi ? "Xem thêm 600 dòng" : "Load 600 more lines"}
          </button>
        </div>
      )}
    </div>
  );
}

function SourceFile({
  id,
  repoName,
  location,
  onOpen,
  editedFiles,
  onApplyEdit,
}: {
  id: string;
  repoName: string;
  location: SourceLocation;
  onOpen: (source: SourceLocation) => void;
  editedFiles?: Record<string, string>;
  onApplyEdit?: (path: string, content: string) => void;
}) {
  const { path, commit_sha } = location;
  const read = useRead(useCallback(() => api.file(id, path, commit_sha), [id, path, commit_sha]));
  return (
    <ReadView read={read}>
      {(file) => {
        const currentFile = editedFiles?.[file.path] !== undefined
          ? { ...file, content: editedFiles[file.path] }
          : file;
        return (
          <>
            <CodeReader
              file={currentFile}
              location={location}
              onJumpLine={(ln) => onOpen({ path: file.path, commit_sha, line_start: ln, line_end: ln })}
            />
            <CodeEditPanel
              key={`${path}:${commit_sha}:${location.line_start}:${location.line_end}`}
              id={id}
              repoName={repoName}
              file={currentFile}
              location={location}
              editedFiles={editedFiles}
              onApplyEdit={onApplyEdit}
            />
          </>
        );
      }}
    </ReadView>
  );
}

export function Files({
  repo,
  location,
  onOpen,
  cited,
  editedFiles = {},
  onApplyEdit,
}: {
  repo: Repo;
  location: SourceLocation | null;
  onOpen: (source: SourceLocation) => void;
  cited: SourceLocation[];
  editedFiles?: Record<string, string>;
  onApplyEdit?: (path: string, content: string) => void;
}) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const sha = repo.snapshot!.commit_sha;
  const read = useRead(useCallback(() => api.files(repo.id, sha), [repo.id, sha]));
  const [query, setQuery] = useState("");
  const [langFilter, setLangFilter] = useState("all");
  const [pillarFilter, setPillarFilter] = useState("all");
  const [openTabs, setOpenTabs] = useState<string[]>([]);
  const filterRef = useRef<HTMLInputElement>(null);
  const path = location?.path || "";
  const setPath = (p: string) => {
    setOpenTabs((prev) => (prev.includes(p) ? prev : [...prev.slice(-5), p]));
    onOpen({ path: p, commit_sha: repo.snapshot!.commit_sha });
  };

  useEffect(() => {
    if (path) setOpenTabs((prev) => (prev.includes(path) ? prev : [...prev.slice(-5), path]));
  }, [path]);

  // Phím tắt Ctrl+P tìm tệp nhanh
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "p") {
        e.preventDefault();
        filterRef.current?.focus();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <section className="panel">
      <h2>{t.filesHeading}</h2>
      <ReadView read={read}>
        {(files) => {
          if (!files.length) return <p className="notice">{t.filesEmpty}</p>;
          const langs = Array.from(new Set(files.map((f) => f.language).filter((l) => l && l !== "unknown"))).sort();
          const matches = files.filter((f) => {
            const matchText = f.path.toLowerCase().includes(query.trim().toLowerCase());
            const matchLang = langFilter === "all" || f.language === langFilter;
            const low = f.path.toLowerCase();
            const matchPillar =
              pillarFilter === "all" ||
              (pillarFilter === "ui" && (low.includes("frontend/") || low.endsWith(".tsx") || low.endsWith(".jsx") || low.endsWith(".html"))) ||
              (pillarFilter === "api" && (low.includes("router") || low.includes("route") || low.includes("main.py") || low.includes("api"))) ||
              (pillarFilter === "db" && (low.includes("model") || low.includes("schema") || low.includes("migration") || low.endsWith(".sql"))) ||
              (pillarFilter === "sec" && (low.includes("auth") || low.includes("security") || low.includes("test") || low.includes("config")));
            return matchText && matchLang && matchPillar;
          });
          return (
            <>
              <p className="muted">
                {t.filesCountText} {files.length.toLocaleString(vi ? "vi-VN" : "en-US")}{" "}
                {repo.snapshot && repo.snapshot.file_count > files.length
                  ? ` / ${repo.snapshot.file_count.toLocaleString(vi ? "vi-VN" : "en-US")} ${t.filesCountTotal}`
                  : t.filesCountTotal}
                .
              </p>
              <div className="explorer">
                <aside>
                  <label htmlFor="file-filter">{t.filesFilterLabel} (Ctrl+P)</label>
                  <input
                    ref={filterRef}
                    type="search"
                    id="file-filter"
                    value={query}
                    placeholder={t.filesFilterPlaceholder}
                    onChange={(e) => setQuery(e.target.value)}
                  />
                  <select
                    aria-label={vi ? "Lọc theo mục phân tích" : "Filter by analysis pillar"}
                    value={pillarFilter}
                    onChange={(e) => setPillarFilter(e.target.value)}
                    style={{ marginTop: 6, width: "100%", padding: "6px 8px", borderRadius: 6, border: "1px solid var(--rule)", background: "var(--surface)", color: "var(--text)", fontSize: 13 }}
                  >
                    <option value="all">{vi ? "Mọi mục phân tích" : "All pillars"}</option>
                    <option value="ui">{vi ? "1. Giao diện & UI" : "1. Frontend & UI"}</option>
                    <option value="api">{vi ? "2. API & Backend" : "2. API & Backend"}</option>
                    <option value="db">{vi ? "3. Cơ sở dữ liệu" : "3. Database & Models"}</option>
                    <option value="sec">{vi ? "4. Bảo mật & Test" : "4. Security & Tests"}</option>
                  </select>
                  {langs.length > 1 && (
                    <select
                      aria-label={vi ? "Lọc theo ngôn ngữ" : "Filter by language"}
                      value={langFilter}
                      onChange={(e) => setLangFilter(e.target.value)}
                      style={{ marginTop: 6, width: "100%", padding: "6px 8px", borderRadius: 6, border: "1px solid var(--rule)", background: "var(--surface)", color: "var(--text)", fontSize: 13 }}
                    >
                      <option value="all">{vi ? "Tất cả ngôn ngữ" : "All languages"}</option>
                      {langs.map((l) => (
                        <option key={l} value={l}>{l}</option>
                      ))}
                    </select>
                  )}
                  <FileTree
                    files={matches}
                    active={path}
                    cited={cited}
                    sha={repo.snapshot!.commit_sha}
                    filtering={Boolean(query.trim() || langFilter !== "all")}
                    open={setPath}
                  />
                </aside>
                <div>
                  {openTabs.length > 0 && (
                    <div className="reader-tabs" role="tablist" aria-label={vi ? "Tệp đang mở" : "Open file tabs"}>
                      {openTabs.map((tb) => (
                        <div key={tb} className={`reader-tab${tb === path ? " active" : ""}`}>
                          <button type="button" onClick={() => setPath(tb)} title={tb}>
                            {tb.split("/").pop()}
                          </button>
                          <button
                            type="button"
                            className="reader-tab-close"
                            onClick={() => setOpenTabs((prev) => prev.filter((x) => x !== tb))}
                            aria-label="Close tab"
                          >
                            ×
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                  {location ? (
                    <SourceFile
                      key={location.commit_sha + path}
                      id={repo.id}
                      repoName={repo.name}
                      location={location}
                      onOpen={onOpen}
                      editedFiles={editedFiles}
                      onApplyEdit={onApplyEdit}
                    />
                  ) : (
                    <p className="notice">{t.filesPrompt}</p>
                  )}
                  <FileMap files={matches} active={path} open={setPath} />
                </div>
              </div>
            </>
          );
        }}
      </ReadView>
    </section>
  );
}

export function Ask({
  repo,
  onOpen,
}: {
  repo: Repo;
  onOpen?: (location: SourceLocation) => void;
}) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<AskResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [activePreset, setActivePreset] = useState<string | null>(null);

  const presets = [
    {
      id: "architecture",
      label: vi ? "Giải phẫu Kiến trúc" : "Architecture Anatomy",
      prompt: vi
        ? "Phân tích kiến trúc tổng thể của kho mã này: Luồng dữ liệu, entrypoint chính và cách các module kết nối với nhau."
        : "Analyze the overall architecture of this codebase: core data flow, main entrypoints, and how modules interconnect.",
    },
    {
      id: "security",
      label: vi ? "Giám định An ninh" : "Security & Vulnerabilities",
      prompt: vi
        ? "Kiểm tra an ninh và các điểm rủi ro tiềm ẩn: Luồng xác thực, kiểm tra input, quản lý secret và phân quyền truy cập."
        : "Audit security and potential vulnerabilities: authentication flows, input validation, secret handling, and access controls.",
    },
    {
      id: "impact",
      label: vi ? "Rủi ro khi Sửa đổi" : "Blast Radius & Risk",
      prompt: vi
        ? "Chỉ ra các module và hàm trọng yếu nhất có nguy cơ gây ảnh hưởng dây chuyền (Blast Radius) khi bị sửa đổi."
        : "Identify high-risk core modules and functions with the largest blast radius when modified.",
    },
    {
      id: "debt",
      label: vi ? "Nợ kỹ thuật & Điểm nghẽn" : "Debt & Hotspots",
      prompt: vi
        ? "Xác định các tệp và hàm có độ phức tạp cao, quá nhiều phụ thuộc hoặc có dấu hiệu God Object cần refactor."
        : "Spot high-complexity files, excessive coupling, or God object patterns that require refactoring.",
    },
    {
      id: "provenance",
      label: vi ? "Lịch sử & Nguồn gốc" : "Provenance & History",
      prompt: vi
        ? "Truy vết sự tiến hóa của kho mã: Những thay đổi và tính năng quan trọng nhất được phát triển qua các commit."
        : "Trace repository evolution: key architectural changes and features added across historical commits.",
    },
  ];

  async function executeInspection(promptText: string) {
    if (busy || promptText.trim().length < 2) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await api.ask(repo.id, promptText.trim()));
    } catch (err) {
      setError(messageOf(err));
    } finally {
      setBusy(false);
    }
  }

  function handleSelectPreset(preset: (typeof presets)[0]) {
    setActivePreset(preset.id);
    setQuestion(preset.prompt);
    setResult(null);
    setError("");
  }

  async function handleSubmit(event: FormEvent) {
    event.preventDefault();
    executeInspection(question);
  }

  return (
    <section className="panel inspector-panel">
      <div className="inspector-head">
        <div className="inspector-title-row">
          <span className="inspector-badge">
            <Icon name="sparkles" size={14} />
            {vi ? "AI CODE INSPECTOR" : "AI CODE INSPECTOR"}
          </span>
          <span className="inspector-tag">Evidence-First Grounded Engine</span>
        </div>
        <h2>{vi ? "Phân tích Kiến trúc & Bảo mật Chuyên sâu" : "Deep Code & Architecture Inspection"}</h2>
        <p className="muted">
          {vi
            ? "Phân tích cú pháp AST, bóc tách cấu trúc hàm/lớp, đánh giá bảo mật và đối chiếu bằng chứng mã nguồn tĩnh (kết luận cần được kiểm tra)."
            : "Deep AST dissection, function/class decomposition, security auditing, and static evidence verification with reviewable citations."}
        </p>
      </div>

      {/* Preset Inspection Modes */}
      <div className="inspector-presets-wrap">
        <span className="presets-label">
          <Icon name="zap" size={13} />
          {vi ? "Chế độ giám định tức thì:" : "Instant Inspection Modes:"}
        </span>
        <div className="inspector-presets">
          {presets.map((p) => (
            <button
              key={p.id}
              type="button"
              className={`preset-chip${activePreset === p.id ? " active" : ""}`}
              onClick={() => handleSelectPreset(p)}
              disabled={busy}
            >
              <Icon name={p.id === "architecture" ? "layers" : p.id === "security" ? "shieldAlert" : p.id === "impact" ? "graph" : p.id === "debt" ? "audit" : "clock"} size={16}/>{p.label}
            </button>
          ))}
        </div>
      </div>

      {/* Custom Inspection Form */}
      <form onSubmit={handleSubmit} className="form-stack inspector-form">
        <label htmlFor="inspector-input" className="inspector-input-label">
          <Icon name="inspect" size={14} />
          {vi ? "Nội dung giám định cụ thể:" : "Specific Code Inspection Query:"}
        </label>
        <div className="inspector-input-box">
          <textarea
            id="inspector-input"
            rows={3}
            minLength={2}
            maxLength={2000}
            required
            readOnly={busy}
            value={question}
            onChange={(e) => {
              setQuestion(e.target.value);
              setError("");
            }}
            placeholder={
              vi
                ? "Ví dụ: Module nào xử lý liên kết kho GitHub và lưu database? Chỉ ra các lỗ hổng tiềm ẩn..."
                : "e.g., Which module handles GitHub connections and database persistence? Identify potential risks..."
            }
          />
          <button
            type="submit"
            className="primary inspector-submit-btn"
            disabled={busy || question.trim().length < 2}
          >
            {busy ? (
              <>
                <span className="spinner" />
                {vi ? "Đang phân tích..." : "Inspecting..."}
              </>
            ) : (
              <>
                <Icon name="sparkles" size={15} />
                {vi ? "Thực thi phân tích" : "Run Inspection"}
              </>
            )}
          </button>
        </div>
      </form>

      {error && (
        <div className="notice error" role="alert">
          {error}
        </div>
      )}

      {/* Inspection Dossier Results */}
      {result && (
        <div className="inspector-dossier" aria-live="polite">
          <div className="dossier-header">
            <div className="dossier-status">
              <span className={`status-pill ${result.grounded ? "grounded" : "ungrounded"}`}>
                <Icon name={result.grounded ? "check" : "audit"} size={13} />
                {result.grounded
                  ? (vi ? "CÓ DẪN CHỨNG MÃ NGUỒN" : "SOURCE EVIDENCE AVAILABLE")
                  : (vi ? "CẦN KIỂM TRA / AI CHƯA KHẢ DỤNG" : "REVIEW REQUIRED / AI UNAVAILABLE")}
              </span>
              {result.evidence.length > 0 && (
                <span className="evidence-count">
                  {result.evidence.length} {vi ? "bằng chứng đối chiếu" : "cited evidences"}
                </span>
              )}
            </div>
            {repo.snapshot && (
              <span className="dossier-sha">
                <Icon name="commit" size={12} />
                <code>{repo.snapshot.commit_sha.slice(0, 8)}</code>
              </span>
            )}
          </div>

          <div className="dossier-content">
            <h3 className="dossier-heading">
              {vi ? "Kết quả Giám định Kỹ thuật:" : "Technical Inspection Findings:"}
            </h3>
            <div className="dossier-answer">{result.answer}</div>
          </div>

          {result.warnings && result.warnings.length > 0 && (
            <div className="dossier-warnings">
              {result.warnings.map((w, i) => (
                <p className="notice caution" key={i}>
                  {w}
                </p>
              ))}
            </div>
          )}

          {/* Evidence Citations Table / Grid */}
          {result.evidence.length > 0 && (
            <div className="dossier-evidences">
              <h4>{vi ? "Hồ sơ Bằng chứng Đối chiếu (Citing Evidences):" : "Verified Code Evidences:"}</h4>
              <CardGrid className="evidence-grid">
                {result.evidence.map((e, i) => (
                  <div key={i} className="evidence-card">
                    <div className="evidence-card-head">
                      <span className="evidence-index">[E{i + 1}]</span>
                      <strong className="evidence-path">{e.path}</strong>
                      <span className="evidence-score" title={t.scoreLabel}>
                        {e.score.toFixed(3)}
                      </span>
                    </div>

                    <div className="evidence-meta">
                      <span className="evidence-lines">
                        {vi ? "Dòng" : "Lines"} L{e.line_start}–L{e.line_end}
                      </span>
                      {e.symbol_name && (
                        <span className="evidence-symbol">
                          <code>{e.symbol_name}</code>
                        </span>
                      )}
                    </div>

                    <div className="evidence-actions">
                      {onOpen && (
                        <button
                          type="button"
                          className="quiet small"
                          onClick={() =>
                            onOpen({
                              path: e.path,
                              commit_sha: e.commit_sha,
                              line_start: e.line_start,
                              line_end: e.line_end,
                            })
                          }
                          title={vi ? "Mở trong trình duyệt tệp" : "Open in File Reader"}
                        >
                          <Icon name="file" size={13} />
                          {vi ? "Mở & chỉnh sửa tại dòng" : "Inspect & edit lines"}
                        </button>
                      )}
                      <a
                        className="quiet small external-link"
                        href={sourceUrl(repo, e.commit_sha, e.path, e.line_start, e.line_end)}
                        target="_blank"
                        rel="noreferrer"
                        title={vi ? "Xem trên GitHub" : "View on GitHub"}
                      >
                        <Icon name="github" size={13} />
                        GitHub
                      </a>
                    </div>
                  </div>
                ))}
              </CardGrid>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

export const CodeInspector = Ask;

export function Timeline({ repo }: { repo: Repo }) {
  const { t, locale } = useI18n();
  const vi = locale === "vi";
  const [branch, setBranch] = useState("");
  const [branches, setBranches] = useState<string[]>([]);
  const [syncing, setSyncing] = useState(false);
  const [syncErr, setSyncErr] = useState("");
  const [expandedDiff, setExpandedDiff] = useState<string | null>(null);
  const read = useRead(useCallback(() => api.timeline(repo.id), [repo.id]));

  // Load available branches
  useEffect(() => {
    api.branches(repo.id)
      .then((r) => setBranches(r.branches || []))
      .catch(() => {});
  }, [repo.id]);

  async function switchBranch(ref: string) {
    if (syncing || !ref) return;
    setBranch(ref);
    setSyncing(true);
    setSyncErr("");
    try {
      const next = await api.sync(repo.id, ref);
      window.location.assign(`/repos/${repo.id}?job=${encodeURIComponent(next.id)}`);
    } catch (e) {
      setSyncErr(messageOf(e));
      setSyncing(false);
    }
  }

  return (
    <section className="panel">
      <h2>{t.timelineHeading}</h2>
      <p className="muted">{t.timelineSubhead}</p>

      {/* Branch selector */}
      {branches.length > 0 && (
        <div className="branch-select-wrap">
          <Icon name="branch" size={14} />
          <select
            value={branch}
            onChange={(e) => switchBranch(e.target.value)}
            disabled={syncing}
            aria-label={vi ? "Chọn nhánh" : "Select branch"}
          >
            <option value="">{vi ? "— Nhánh hiện tại —" : "— Current branch —"}</option>
            {branches.map((b) => (
              <option key={b} value={b}>{b}</option>
            ))}
          </select>
          {syncing && <span className="spinner" />}
          {syncErr && <span className="notice error" style={{ marginLeft: 8, fontSize: 12 }}>{syncErr}</span>}
        </div>
      )}

      <ReadView read={read}>
        {(rows) => {
          if (!rows.length) return <p className="notice">{t.timelineEmpty}</p>;

          // Group commits by date
          const groups: { day: string; commits: typeof rows }[] = [];
          for (const c of rows) {
            const day = c.committed_at
              ? new Date(c.committed_at).toLocaleDateString(vi ? "vi-VN" : "en-US", { year: "numeric", month: "long", day: "numeric" })
              : (vi ? "Không rõ ngày" : "Unknown date");
            const last = groups[groups.length - 1];
            if (last?.day === day) last.commits.push(c);
            else groups.push({ day, commits: [c] });
          }

          return (
            <div className="github-timeline">
              {groups.map(({ day, commits }) => (
                <div key={day} className="timeline-day-group">
                  <div className="timeline-day-label">
                    <Icon name="clock" size={13} />
                    {day} · <span style={{ opacity: 0.6 }}>{commits.length} commit{commits.length > 1 ? "s" : ""}</span>
                  </div>
                  <div className="timeline-commits">
                    {commits.map((commit) => {
                      const isExpanded = expandedDiff === commit.sha;
                      const color = avatarColor(commit.author_name);
                      const ghUrl = `${repo.canonical_url}/commit/${commit.sha}`;
                      return (
                        <div key={commit.sha} className={`timeline-commit-row${isExpanded ? " expanded" : ""}`}>
                          <div
                            className="timeline-avatar"
                            style={{ background: color }}
                            title={commit.author_name}
                          >
                            {avatarInitials(commit.author_name)}
                          </div>
                          <div className="timeline-commit-body">
                            <div className="timeline-commit-main">
                              <span className="timeline-commit-msg" title={commit.message}>
                                {commit.message.length > 80 ? commit.message.slice(0, 77) + "…" : commit.message}
                              </span>
                              <div className="timeline-commit-meta">
                                <strong>{commit.author_name}</strong>
                                {commit.committed_at && (
                                  <span className="timeline-commit-time">
                                    · {new Date(commit.committed_at).toLocaleTimeString(vi ? "vi-VN" : "en-US", { hour: "2-digit", minute: "2-digit" })}
                                  </span>
                                )}
                                {commit.additions != null && (
                                  <span className="timeline-stat-add">+{commit.additions}</span>
                                )}
                                {commit.deletions != null && (
                                  <span className="timeline-stat-del">−{commit.deletions}</span>
                                )}
                              </div>
                            </div>
                            <div className="timeline-commit-actions">
                              <code className="timeline-sha">{commit.short_sha}</code>
                              <a
                                className="quiet small external-link"
                                href={ghUrl}
                                target="_blank"
                                rel="noreferrer"
                                title={vi ? "Xem trên GitHub" : "View on GitHub"}
                              >
                                <Icon name="github" size={13} />
                              </a>
                              <button
                                type="button"
                                className={`timeline-diff-btn quiet small${isExpanded ? " active" : ""}`}
                                onClick={() => setExpandedDiff(isExpanded ? null : commit.sha)}
                                title={vi ? "Xem diff" : "View diff"}
                              >
                                <Icon name="audit" size={13} />
                                {isExpanded ? (vi ? "Đóng" : "Close") : "Diff"}
                              </button>
                            </div>
                          </div>
                          {isExpanded && (
                            <div className="timeline-diff-panel">
                              <p className="muted" style={{ fontSize: 13, padding: "10px 14px" }}>
                                {vi
                                  ? <>Xem diff đầy đủ trên <a href={ghUrl} target="_blank" rel="noreferrer">GitHub →</a></>
                                  : <>View full diff on <a href={ghUrl} target="_blank" rel="noreferrer">GitHub →</a></>
                                }
                              </p>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              ))}
            </div>
          );
        }}
      </ReadView>
    </section>
  );
}

// ─── Contributors ─────────────────────────────────────────────────────────────
export function Contributors({ repo }: { repo: Repo }) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const read = useRead(useCallback(() => api.contributors(repo.id), [repo.id]));

  return (
    <section className="panel contributors-section">
      <h2>{vi ? "Người trước đã làm gì" : "Contributor History"}</h2>
      <p className="muted">
        {vi
          ? "Tóm tắt đóng góp theo từng tác giả trong lịch sử commit."
          : "Per-author contribution summary from commit history."}
      </p>
      <ReadView read={read}>
        {(contribs: Contributor[]) => {
          if (!contribs.length)
            return <p className="notice">{vi ? "Chưa có dữ liệu tác giả." : "No contributor data yet."}</p>;
          return (
            <div className="contributors-grid">
              {contribs.map((c) => (
                <div key={c.name} className="contributor-card">
                  <div
                    className="contributor-avatar"
                    style={{ background: avatarColor(c.name) }}
                  >
                    {avatarInitials(c.name)}
                  </div>
                  <div className="contributor-info">
                    <strong className="contributor-name">{c.name}</strong>
                    <div className="contributor-stats">
                      <span className="contributor-commits">
                        🔖 {c.commits} commit{c.commits !== 1 ? "s" : ""}
                      </span>
                      <span className="timeline-stat-add">+{c.additions ?? 0}</span>
                      <span className="timeline-stat-del">−{c.deletions ?? 0}</span>
                    </div>
                    {c.first_commit && (
                      <div className="contributor-dates">
                        <small>
                          {vi ? "Lần đầu: " : "First: "}
                          {new Date(c.first_commit).toLocaleDateString(vi ? "vi-VN" : "en-US")}
                          {c.last_commit && c.last_commit !== c.first_commit && (
                            <> · {vi ? "Gần nhất: " : "Last: "}{new Date(c.last_commit).toLocaleDateString(vi ? "vi-VN" : "en-US")}</>
                          )}
                        </small>
                      </div>
                    )}
                  </div>
                </div>
              ))}
            </div>
          );
        }}
      </ReadView>
    </section>
  );
}

export function Findings({ repo, onOpen }: { repo: Repo; onOpen: (location: SourceLocation) => void }) {
  const { t, locale } = useI18n();
  const read = useRead(useCallback(() => api.findings(repo.id), [repo.id]));
  const order = { high: 0, medium: 1, info: 2 };
  const [severity, setSeverity] = useState("all");
  const [filter, setFilter] = useState("");
  const vi = locale === "vi";
  const advice: Record<string,string> = {
    large_file: vi ? "Xem trách nhiệm của tệp và chia theo chức năng nếu hợp lý; thêm test trước khi tách." : "Review responsibilities and split by cohesion if appropriate; add tests first.",
    large_symbol: vi ? "Xác định các bước độc lập, tách hàm nhỏ và kiểm tra hành vi." : "Identify independent steps, extract smaller functions and verify behavior.",
    high_out_coupling: vi ? "Kiểm tra ranh giới module và giảm các phụ thuộc không cần thiết." : "Review module boundaries and unnecessary dependencies.",
    dependency_cycle: vi ? "Xem đường dẫn vòng lặp, cân nhắc tách interface hoặc đảo chiều phụ thuộc." : "Inspect the cycle; consider extracting an interface or inverting a dependency."
  };

  return (
    <section className="panel">
      <h2>{t.findingsHeading}</h2>
      <p className="muted">{t.findingsSubhead}</p>
      <p className="notice">{vi ? "Đây là dấu hiệu phân tích tĩnh, không phải kết luận chắc chắn về lỗi." : "These are static-analysis signals, not confirmed defects."}</p>
      <div className="graph-tools"><label>{vi?"Mức độ":"Severity"} <select value={severity} onChange={e=>setSeverity(e.target.value)}><option value="all">{vi?"Tất cả":"All"}</option><option value="high">{vi?"Cao":"High"}</option><option value="medium">{vi?"Vừa":"Medium"}</option><option value="info">{vi?"Thông tin":"Info"}</option></select></label><input type="search" aria-label={vi?"Tìm dấu hiệu":"Search findings"} placeholder={vi?"Tìm theo tệp hoặc tên":"Filter by file or title"} value={filter} onChange={e=>setFilter(e.target.value)}/></div>
      <ReadView read={read}>
        {(rows) =>
          rows.some(f=>(severity==="all"||f.severity===severity)&&`${f.title} ${f.evidence_path||""}`.toLowerCase().includes(filter.toLowerCase())) ? (
            <ul className="findings">
              {[...rows]
                .filter(f=>(severity==="all"||f.severity===severity)&&`${f.title} ${f.evidence_path||""}`.toLowerCase().includes(filter.toLowerCase()))
                .sort((a, b) => order[a.severity] - order[b.severity])
                .map((f) => (
                  <li key={f.id}>
                    <span className="depth" data-depth={3 - order[f.severity]}>
                      <span aria-hidden="true">
                        <i />
                        <i />
                        <i />
                      </span>
                      {(t.status as Record<string, string>)[f.severity] || f.severity}
                    </span>
                    <h3>{vi ? (({large_file:"Tệp lớn",large_symbol:"Hàm/lớp lớn",high_out_coupling:"Nhiều phụ thuộc",dependency_cycle:"Vòng phụ thuộc"} as Record<string,string>)[f.kind] || f.title) : f.title}</h3>
                    {vi && f.evidence_path && <code>{f.evidence_path}</code>}
                    <p>{vi && f.kind === "large_file" ? `Tệp có ${f.meta.line_count} dòng. Kích thước không tự chứng minh thiết kế kém.` : vi && f.kind === "large_symbol" ? `Ký hiệu ${f.meta.symbol} có ${f.meta.lines} dòng.` : vi && f.kind === "high_out_coupling" ? `Có ${f.meta.out_degree} phụ thuộc đi (ngưỡng ${f.meta.threshold}).` : f.description}</p>
                    {advice[f.kind] && <p className="finding-advice"><strong>{vi?"Hướng xử lý: ":"Suggested review: "}</strong>{advice[f.kind]}</p>}
                    {f.excerpt?.length > 0 && (
                      <pre className="snippet">
                        {f.excerpt
                          .map((line, i) => String((f.line_start || 1) + i).padStart(3) + "  " + line)
                          .join("\n")}
                      </pre>
                    )}
                    {f.evidence_path && (
                      <button
                        className="quiet small"
                        onClick={() =>
                          onOpen({
                            path: f.evidence_path!,
                            commit_sha: f.commit_sha,
                            line_start: f.line_start,
                            line_end: f.line_end,
                          })
                        }
                      >
                        <Icon name="file" size={14} />
                        {locale === "vi" ? "Mở trong trình duyệt tệp" : "Open in file explorer"}
                      </button>
                    )}
                    {f.evidence_path && (
                      <a
                        className="finding-link"
                        href={sourceUrl(repo, f.commit_sha, f.evidence_path, f.line_start, f.line_end)}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {f.evidence_path}
                        {f.line_start ? " · L" + f.line_start + "–L" + (f.line_end || f.line_start) : ""}
                      </a>
                    )}
                  </li>
                ))}
            </ul>
          ) : (
            <p className="notice">{t.findingsEmpty}</p>
          )
        }
      </ReadView>
    </section>
  );
}
