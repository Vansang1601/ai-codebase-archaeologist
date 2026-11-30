"use client";

import { useEffect, useState } from "react";
import { api, type Repo, type SourceLocation, type UIPreviewData, type UIPreviewPage } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon from "./Icon";
import { messageOf } from "./WorkspaceUI";

export default function WebPreviewPanel({
  repo,
  onOpen,
}: {
  repo: Repo;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [data, setData] = useState<UIPreviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [activeIdx, setActiveIdx] = useState(0);
  const [open, setOpen] = useState(true);
  const [viewMode, setViewMode] = useState<"mockup" | "live">("mockup");
  const [viewport, setViewport] = useState<"desktop" | "mobile">("desktop");
  const [mockValues, setMockValues] = useState<Record<string, string>>({});
  const [simToast, setSimToast] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    setActiveIdx(0);
    setSimToast(null);
    api
      .uiPreview(repo.id)
      .then((res) => {
        if (alive) {
          setData(res);
          setViewMode(res.live_html ? "live" : "mockup");
          setLoading(false);
        }
      })
      .catch((e) => {
        if (alive) {
          setError(messageOf(e, locale));
          setLoading(false);
        }
      });
    return () => {
      alive = false;
    };
  }, [repo.id, locale]);

  const pages = data?.pages ?? [];
  const activePage: UIPreviewPage | undefined = pages[activeIdx] ?? pages[0];
  const commitSha = repo.snapshot?.commit_sha || "";

  function handleNavClick(linkLabel: string) {
    const normalized = linkLabel.toLowerCase().trim();
    const matchIdx = pages.findIndex(
      (p) =>
        p.title.toLowerCase().includes(normalized) ||
        p.route.toLowerCase().replace("/", "") === normalized
    );
    if (matchIdx >= 0) {
      setActiveIdx(matchIdx);
      setSimToast(null);
    } else {
      setSimToast(
        vi
          ? `Đã mô phỏng chuyển hướng tới "${linkLabel}"`
          : `Simulated navigation to "${linkLabel}"`
      );
    }
  }

  function handleSimButton(btnLabel: string) {
    const apiTarget = activePage?.api_calls?.[0];
    if (apiTarget) {
      setSimToast(
        vi
          ? `Mô phỏng nút "${btnLabel}" → Gọi API: ${apiTarget} (200 OK)`
          : `Simulated "${btnLabel}" → API call: ${apiTarget} (200 OK)`
      );
    } else {
      setSimToast(
        vi
          ? `Mô phỏng thao tác "${btnLabel}" trên trang ${activePage?.route}`
          : `Simulated action "${btnLabel}" on ${activePage?.route}`
      );
    }
  }

  function handleAskAiAboutPage() {
    if (!activePage) return;
    const prompt = vi
      ? `Giải thích chi tiết chức năng của trang ${activePage.route} (tệp ${activePage.file_path}): người dùng làm gì trên trang này và nó kết nối với backend/API nào?`
      : `Explain the functionality of page ${activePage.route} (${activePage.file_path}): what does the user do here and which backend APIs does it call?`;
    window.dispatchEvent(
      new CustomEvent("archaeologist:ask", {
        detail: { repoId: repo.id, prompt },
      })
    );
  }

  return (
    <div className="web-preview-panel">
      <button
        type="button"
        aria-expanded={open}
        className="overview-summary-header"
        onClick={() => setOpen((o) => !o)}
      >
        <span className="overview-summary-badge">
          <Icon name="layers" size={14} />
          {vi ? "Mô phỏng Giao diện & Chạy thử Web" : "Web UI Simulator & Live Preview"}
        </span>
        {data && (
          <span className="preview-app-type-pill">
            {data.app_type_label}
            {pages.length > 0 && ` · ${pages.length} ${vi ? "trang" : "pages"}`}
            {data.live_html && ` · Live HTML`}
          </span>
        )}
        <span style={{ marginLeft: "auto", fontSize: "12px", opacity: 0.7 }}>
          {open ? "▲" : "▼"}
        </span>
      </button>

      {open && (
        <div className="web-preview-body">
          {loading ? (
            <div className="overview-summary-loading" style={{ padding: "18px 0" }}>
              <span className="spinner" />{" "}
              {vi
                ? "Đang bóc tách cấu trúc giao diện từ mã nguồn..."
                : "Extracting UI layout and components from source code..."}
            </div>
          ) : error ? (
            <p className="notice error" style={{ marginTop: 8 }}>
              {error}
            </p>
          ) : !data || (pages.length === 0 && !data.live_html) ? (
            <div className="preview-empty-state">
              <Icon name="cpu" size={22} />
              <div>
                <strong>
                  {data?.app_type === "api"
                    ? vi
                      ? "Dự án Backend API — Không có trang giao diện web"
                      : "Backend API Project — No web UI pages detected"
                    : vi
                      ? "Thư viện / Công cụ CLI — Không có giao diện web"
                      : "Library / CLI Tool — No web UI pages detected"}
                </strong>
                <p className="muted" style={{ marginTop: 4, fontSize: 13 }}>
                  {vi
                    ? "Kho mã này không chứa tệp trang giao diện (page.tsx, .html, App.tsx/vue). Xem chi tiết các hàm và cấu trúc ở phần Tổng quan và Mã nguồn bên dưới."
                    : "This repository does not contain frontend page files (page.tsx, .html, App.tsx/vue). Inspect functions and structure in the Overview and Source sections below."}
                </p>
              </div>
            </div>
          ) : (
            <>
              <div className="preview-toolbar-row">
                <div className="preview-mode-switch" role="group" aria-label="Preview mode">
                  {data.live_html && (
                    <button
                      type="button"
                      className={`preview-mode-btn${viewMode === "live" ? " active" : ""}`}
                      onClick={() => setViewMode("live")}
                    >
                      <Icon name="zap" size={13} />
                      {vi ? "Chạy Live HTML" : "Live HTML"}
                    </button>
                  )}
                  {pages.length > 0 && (
                    <button
                      type="button"
                      className={`preview-mode-btn${viewMode === "mockup" ? " active" : ""}`}
                      onClick={() => setViewMode("mockup")}
                    >
                      <Icon name="layers" size={13} />
                      {vi ? "Mô phỏng Tương tác" : "Interactive Mockup"}
                    </button>
                  )}
                </div>

                <div className="preview-toolbar-actions">
                  <div className="preview-viewport-switch">
                    <button
                      type="button"
                      className={`preview-vp-btn${viewport === "desktop" ? " active" : ""}`}
                      onClick={() => setViewport("desktop")}
                      title="Desktop"
                    >
                      Desktop
                    </button>
                    <button
                      type="button"
                      className={`preview-vp-btn${viewport === "mobile" ? " active" : ""}`}
                      onClick={() => setViewport("mobile")}
                      title="Mobile"
                    >
                      Mobile
                    </button>
                  </div>
                  {activePage && viewMode === "mockup" && (
                    <button
                      type="button"
                      className="preview-ask-ai-btn"
                      onClick={handleAskAiAboutPage}
                    >
                      <Icon name="sparkles" size={13} />
                      {vi ? "Hỏi AI về trang này" : "Ask AI about page"}
                    </button>
                  )}
                </div>
              </div>

              {viewMode === "mockup" && pages.length > 0 && (
                <div className="preview-page-tabs" role="tablist" aria-label={vi ? "Danh sách trang" : "Detected pages"}>
                  {pages.map((p, idx) => (
                    <button
                      key={p.file_path}
                      type="button"
                      role="tab"
                      aria-selected={idx === activeIdx}
                      className={`preview-page-tab${idx === activeIdx ? " active" : ""}`}
                      onClick={() => {
                        setActiveIdx(idx);
                        setSimToast(null);
                      }}
                      title={p.file_path}
                    >
                      <span className="preview-tab-route">{p.route}</span>
                      <span className="preview-tab-title">{p.title}</span>
                    </button>
                  ))}
                </div>
              )}

              <div className={`preview-browser-frame${viewport === "mobile" ? " mobile" : ""}`}>
                <div className="preview-url-bar">
                  <div className="preview-traffic-lights" aria-hidden="true">
                    <span className="dot-red" />
                    <span className="dot-yellow" />
                    <span className="dot-green" />
                  </div>
                  <div className="preview-address-box">
                    <span className="preview-lock-dot" aria-hidden="true" />
                    <span className="preview-address-text">
                      https://{data.repo_name.toLowerCase()}
                      <strong>{viewMode === "live" ? `/${data.live_html_path || "index.html"}` : activePage?.route}</strong>
                    </span>
                  </div>
                  {(viewMode === "live" ? data.live_html_path : activePage?.file_path) && (
                    <button
                      type="button"
                      className="preview-source-chip"
                      onClick={() =>
                        onOpen?.({
                          path: (viewMode === "live" ? data.live_html_path : activePage?.file_path) || "",
                          commit_sha: commitSha,
                        })
                      }
                      title={vi ? "Mở tệp mã nguồn của trang này" : "Open source file for this page"}
                    >
                      <Icon name="code" size={12} />
                      <span>{viewMode === "live" ? data.live_html_path : activePage?.file_path}</span>
                    </button>
                  )}
                </div>

                {viewMode === "live" && data.live_html ? (
                  <iframe
                    className="preview-live-iframe"
                    sandbox="allow-scripts"
                    srcDoc={data.live_html}
                    title={vi ? "Xem trước web trực tiếp" : "Live HTML Preview"}
                  />
                ) : activePage ? (
                  <div className="preview-wireframe">
                    {activePage.purpose && (
                      <div className="preview-purpose-banner">
                        <Icon name="sparkles" size={14} />
                        <span>{activePage.purpose}</span>
                      </div>
                    )}

                    {simToast && (
                      <div className="preview-sim-toast">
                        <span>{simToast}</span>
                        <button type="button" onClick={() => setSimToast(null)} aria-label="Close">
                          ✕
                        </button>
                      </div>
                    )}

                    {(activePage.layout_blocks.nav || activePage.links.length > 0) && (
                      <div
                        className="preview-mock-nav"
                        title={`${vi ? "Nguồn" : "Source"}: ${activePage.file_path}`}
                      >
                        <span className="preview-mock-brand">
                          <span className="preview-brand-dot" />
                          {repo.name}
                        </span>
                        <div className="preview-mock-links">
                          {(activePage.links.length > 0
                            ? activePage.links.slice(0, 6)
                            : ["Home", "Features", "Docs"]
                          ).map((lnk, i) => (
                            <button
                              key={`${lnk}-${i}`}
                              type="button"
                              className="preview-mock-link"
                              onClick={() => handleNavClick(lnk)}
                            >
                              {lnk}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="preview-wireframe-content">
                      {(activePage.headings.length > 0 || activePage.layout_blocks.hero) && (
                        <div
                          className="preview-mock-hero"
                          title={`${vi ? "Nguồn" : "Source"}: ${activePage.file_path}`}
                        >
                          <div className="preview-block-label">
                            {vi ? "Tiêu đề & Nội dung chính" : "Headings & Hero"}
                          </div>
                          <h3 className="preview-mock-h1">
                            {activePage.headings[0] || activePage.title}
                          </h3>
                          {activePage.headings.slice(1, 3).map((h, i) => (
                            <p key={i} className="preview-mock-h2">
                              {h}
                            </p>
                          ))}
                        </div>
                      )}

                      {(activePage.layout_blocks.form ||
                        activePage.inputs.length > 0 ||
                        activePage.buttons.length > 0) && (
                        <div
                          className="preview-mock-form"
                          title={`${vi ? "Nguồn" : "Source"}: ${activePage.file_path}`}
                        >
                          <div className="preview-block-label">
                            {vi ? "Biểu mẫu & Tương tác (Thử nhập và bấm nút)" : "Interactive Form & Actions"}
                          </div>
                          {activePage.inputs.length > 0 && (
                            <div className="preview-mock-inputs">
                              {activePage.inputs.map((inp, i) => {
                                const key = `${activePage.route}-${i}`;
                                return (
                                  <input
                                    key={key}
                                    type="text"
                                    className="preview-mock-input-el"
                                    placeholder={inp}
                                    value={mockValues[key] ?? ""}
                                    onChange={(e) =>
                                      setMockValues((prev) => ({ ...prev, [key]: e.target.value }))
                                    }
                                  />
                                );
                              })}
                            </div>
                          )}
                          {activePage.buttons.length > 0 && (
                            <div className="preview-mock-buttons">
                              {activePage.buttons.map((btn, i) => (
                                <button
                                  key={i}
                                  type="button"
                                  className={`preview-mock-button${i === 0 ? " primary" : ""}`}
                                  onClick={() => handleSimButton(btn)}
                                >
                                  {btn}
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      <div className="preview-mock-grid">
                        {activePage.layout_blocks.table_or_metrics && (
                          <div
                            className="preview-mock-table"
                            title={`${vi ? "Nguồn" : "Source"}: ${activePage.file_path}`}
                          >
                            <div className="preview-block-label">
                              {vi ? "Bảng dữ liệu / Chỉ số" : "Data Table / Metrics"}
                            </div>
                            <div className="preview-skeleton-rows">
                              <div className="preview-skeleton-row header" />
                              <div className="preview-skeleton-row" />
                              <div className="preview-skeleton-row short" />
                            </div>
                          </div>
                        )}

                        {activePage.layout_blocks.visual_or_chart && (
                          <div
                            className="preview-mock-chart"
                            title={`${vi ? "Nguồn" : "Source"}: ${activePage.file_path}`}
                          >
                            <div className="preview-block-label">
                              {vi ? "Biểu đồ / Đồ họa trực quan" : "Visual / Chart Area"}
                            </div>
                            <div className="preview-chart-bars" aria-hidden="true">
                              <span style={{ height: "45%" }} />
                              <span style={{ height: "75%" }} />
                              <span style={{ height: "55%" }} />
                              <span style={{ height: "90%" }} />
                              <span style={{ height: "65%" }} />
                              <span style={{ height: "80%" }} />
                            </div>
                          </div>
                        )}
                      </div>

                      {activePage.api_calls.length > 0 && (
                        <div className="preview-api-strip">
                          <span className="preview-api-label">
                            {vi ? "API kết nối:" : "Connected APIs:"}
                          </span>
                          {activePage.api_calls.map((call, i) => (
                            <code key={i} className="preview-api-chip">
                              {call}
                            </code>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ) : null}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
