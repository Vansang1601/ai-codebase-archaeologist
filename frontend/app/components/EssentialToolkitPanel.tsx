"use client";

import { Fragment, useEffect, useMemo, useState } from "react";
import {
  api,
  type AITaskResult,
  type OnboardingPack,
  type Repo,
  type SecurityAuditPack,
  type SecurityFindingItem,
  type SourceLocation,
} from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import Icon from "./Icon";
import { messageOf } from "./WorkspaceUI";

type ToolkitMode = "onboarding" | "security";
type SeverityFilter = "all" | "critical" | "high" | "medium" | "low";

export function GroundedCitationText({
  result,
  onOpen,
}: {
  result: AITaskResult;
  onOpen?: (src: SourceLocation) => void;
}) {
  const parts = result.answer.split(/(\[E\d+\])/g);
  return (
    <div style={{ display: "grid", gap: 10 }}>
      <div
        style={{
          fontSize: 14.5,
          lineHeight: 1.65,
          color: "var(--text)",
          whiteSpace: "pre-wrap",
        }}
      >
        {parts.map((part, idx) => {
          const m = part.match(/^\[E(\d+)\]$/);
          if (!m) return <Fragment key={idx}>{part}</Fragment>;
          const evIdx = Number(m[1]) - 1;
          const ev = result.evidence[evIdx];
          if (!ev) return <strong key={idx}>{part}</strong>;
          return (
            <button
              key={idx}
              type="button"
              onClick={() =>
                onOpen?.({
                  path: ev.path,
                  commit_sha: ev.commit_sha,
                  line_start: ev.line_start,
                  line_end: ev.line_end,
                })
              }
              title={`${ev.path}:${ev.line_start}-${ev.line_end}`}
              style={{
                display: "inline-flex",
                alignItems: "center",
                gap: 4,
                margin: "0 3px",
                padding: "1px 8px",
                borderRadius: 999,
                border: "1px solid rgba(46, 229, 157, 0.45)",
                background: "rgba(46, 229, 157, 0.14)",
                color: "var(--jewel-mint)",
                fontFamily: "var(--mono)",
                fontSize: 12.5,
                fontWeight: 700,
                cursor: "pointer",
                verticalAlign: "baseline",
              }}
            >
              {part}
            </button>
          );
        })}
      </div>

      {result.evidence.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
          {result.evidence.map((ev, i) => (
            <button
              key={`${ev.path}-${ev.line_start}-${i}`}
              type="button"
              className="source-chip"
              onClick={() =>
                onOpen?.({
                  path: ev.path,
                  commit_sha: ev.commit_sha,
                  line_start: ev.line_start,
                  line_end: ev.line_end,
                })
              }
            >
              <strong>[E{i + 1}]</strong> {ev.path}:{ev.line_start}-{ev.line_end}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

const SEV_COLOR: Record<SecurityFindingItem["severity"], { bg: string; border: string; fg: string }> = {
  critical: { bg: "rgba(244, 63, 94, 0.16)", border: "rgba(244, 63, 94, 0.48)", fg: "#FDA4AF" },
  high: { bg: "rgba(245, 158, 11, 0.15)", border: "rgba(251, 191, 36, 0.48)", fg: "#FCD34D" },
  medium: { bg: "rgba(34, 211, 238, 0.14)", border: "rgba(34, 211, 238, 0.42)", fg: "#67E8F9" },
  low: { bg: "rgba(148, 190, 181, 0.14)", border: "rgba(148, 190, 181, 0.35)", fg: "#94BEB5" },
};

export default function EssentialToolkitPanel({
  repo,
  initialMode = "onboarding",
  onOpen,
}: {
  repo: Repo;
  initialMode?: ToolkitMode;
  onOpen?: (source: SourceLocation) => void;
}) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const sha = repo.snapshot?.commit_sha || "";

  const [mode, setMode] = useState<ToolkitMode>(initialMode);
  const [onboarding, setOnboarding] = useState<OnboardingPack | null>(null);
  const [security, setSecurity] = useState<SecurityAuditPack | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [sevFilter, setSevFilter] = useState<SeverityFilter>("all");
  const [copiedCmd, setCopiedCmd] = useState("");

  // Single-model AI walkthrough states
  const [onboardAi, setOnboardAi] = useState<AITaskResult | null>(null);
  const [onboardAiBusy, setOnboardAiBusy] = useState(false);
  const [secAiMap, setSecAiMap] = useState<Record<string, AITaskResult>>({});
  const [secAiBusyId, setSecAiBusyId] = useState("");

  useEffect(() => {
    setMode(initialMode);
  }, [initialMode]);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    setOnboardAi(null);
    setSecAiMap({});
    if (!sha) {
      setLoading(false);
      return;
    }

    Promise.all([api.onboarding(repo.id, locale, sha), api.securityAudit(repo.id, locale, sha)])
      .then(([ob, sec]) => {
        if (!alive) return;
        setOnboarding(ob);
        setSecurity(sec);
        setLoading(false);
      })
      .catch((err) => {
        if (!alive) return;
        setError(messageOf(err, locale));
        setLoading(false);
      });

    return () => {
      alive = false;
    };
  }, [repo.id, sha, locale]);

  async function runOnboardingAi() {
    if (onboardAiBusy || !sha) return;
    setOnboardAiBusy(true);
    try {
      const res = await api.aiTask(repo.id, {
        task: "onboarding_guide",
        lang: locale,
        commit_sha: sha,
      });
      setOnboardAi(res);
    } catch (err) {
      setError(messageOf(err, locale));
    } finally {
      setOnboardAiBusy(false);
    }
  }

  async function runSecurityAi(fd: SecurityFindingItem) {
    if (secAiBusyId || !sha) return;
    setSecAiBusyId(fd.id);
    try {
      const res = await api.aiTask(repo.id, {
        task: "security_explain",
        target_path: fd.path,
        line_start: fd.line_start,
        line_end: fd.line_end,
        finding_title: fd.title,
        finding_kind: fd.kind,
        lang: locale,
        commit_sha: sha,
      });
      setSecAiMap((prev) => ({ ...prev, [fd.id]: res }));
    } catch (err) {
      setError(messageOf(err, locale));
    } finally {
      setSecAiBusyId("");
    }
  }

  function copyCommand(cmd: string) {
    navigator.clipboard.writeText(cmd).catch(() => {});
    setCopiedCmd(cmd);
    setTimeout(() => setCopiedCmd(""), 2000);
  }

  const filteredFindings = useMemo(() => {
    const list = security?.findings ?? [];
    if (sevFilter === "all") return list;
    return list.filter((f) => f.severity === sevFilter);
  }, [security, sevFilter]);

  if (loading) {
    return (
      <div className="jewel-card" role="status">
        <span className="spinner" style={{ marginRight: 8 }} />
        {vi
          ? "Đang lập lộ trình tiếp quản & rà soát bảo mật cho mã nguồn..."
          : "Building onboarding runbook & security audit..."}
      </div>
    );
  }

  return (
    <div className="jewel-overview-stack">
      {/* Sub-mode switcher */}
      <div className="jewel-subtabs" role="tablist" aria-label={vi ? "Công cụ thiết yếu" : "Essential toolkit"}>
        <button
          type="button"
          className="jewel-subtab"
          aria-pressed={mode === "onboarding"}
          onClick={() => setMode("onboarding")}
        >
          <Icon name="compass" size={15} />
          {vi ? "Lộ trình Tiếp quản & .env Runbook" : "Onboarding & .env Runbook"}
          {onboarding ? ` (${onboarding.reading_steps.length})` : ""}
        </button>
        <button
          type="button"
          className="jewel-subtab"
          aria-pressed={mode === "security"}
          onClick={() => setMode("security")}
        >
          <Icon name="shield" size={15} />
          {vi ? "Quét Bảo mật & Lộ Secret" : "Security & Secret Audit"}
          {security ? ` (${security.counts.total})` : ""}
        </button>
      </div>

      {error && (
        <div className="notice error" role="alert">
          {error}
        </div>
      )}

      {/* SUB-VIEW 1: SMART ONBOARDING & .ENV RUNBOOK */}
      {mode === "onboarding" && onboarding && (
        <>
          <section className="jewel-card" style={{ display: "grid", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
              <div>
                <h2 className="jewel-section-h2" style={{ marginBottom: 4 }}>
                  {vi ? "Tiếp quản dự án mới trong 5 phút" : "5-Minute Codebase Onboarding Runbook"}
                </h2>
                <p className="muted" style={{ margin: 0, fontSize: 14 }}>
                  {vi
                    ? "Thứ tự đọc các tệp quan trọng nhất, các biến môi trường bắt buộc và lệnh chạy thật trích xuất từ cấu hình kho mã."
                    : "Ordered must-read files, required environment variables, and verified startup commands extracted from this snapshot."}
                </p>
              </div>
              <button
                type="button"
                className="jewel-cta-btn jewel-scan-cta"
                disabled={onboardAiBusy}
                onClick={runOnboardingAi}
              >
                {onboardAiBusy ? <span className="spinner" /> : <Icon name="sparkles" size={15} />}
                {onboardAiBusy
                  ? vi
                    ? "AI đang tổng hợp..."
                    : "Generating guide..."
                  : vi
                    ? "AI Hướng dẫn tiếp quản [E#]"
                    : "AI Onboarding Guide [E#]"}
              </button>
            </div>

            {onboardAi && (
              <div
                style={{
                  padding: "14px 16px",
                  borderRadius: 12,
                  background: "var(--jewel-glass-soft)",
                  border: "1px solid rgba(46, 229, 157, 0.35)",
                  display: "grid",
                  gap: 10,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                  <strong style={{ fontSize: 14, color: "var(--jewel-mint)" }}>
                    {onboardAi.mode === "trained_llm"
                      ? vi
                        ? `Archaeologist AI (${onboardAi.model})`
                        : `Archaeologist AI (${onboardAi.model})`
                      : vi
                        ? "Tóm tắt bằng chứng tĩnh (chưa bật LLM)"
                        : "Static Evidence Walkthrough (LLM not active)"}
                  </strong>
                  <span className="jewel-tech-chip">
                    {onboardAi.grounded ? (vi ? "Có dẫn chứng AI" : "AI Grounded") : vi ? "Fallback tĩnh" : "Static fallback"}
                  </span>
                </div>
                <GroundedCitationText result={onboardAi} onOpen={onOpen} />
              </div>
            )}
          </section>

          {/* Ordered File Reading Path */}
          <section className="jewel-card" style={{ display: "grid", gap: 12 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10 }}>
              <h3 className="jewel-section-h2" style={{ margin: 0 }}>
                {vi
                  ? `Thứ tự ${onboarding.reading_steps.length} tệp cần đọc đầu tiên`
                  : `Top ${onboarding.reading_steps.length} Files to Read First`}
              </h3>
            </div>

            <div style={{ display: "grid", gap: 10 }}>
              {onboarding.reading_steps.map((st) => (
                <div
                  key={st.path}
                  style={{
                    padding: "12px 14px",
                    borderRadius: 12,
                    background: "var(--jewel-glass-soft)",
                    border: "1px solid var(--jewel-border)",
                    display: "grid",
                    gap: 6,
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <span
                        className="jewel-tech-chip"
                        style={{ color: "var(--jewel-mint)", borderColor: "rgba(46, 229, 157, 0.35)" }}
                      >
                        {st.role}
                      </span>
                      <code style={{ color: "var(--jewel-aqua)", fontSize: 13.5 }}>{st.path}</code>
                    </div>

                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      {st.fan_in > 0 && (
                        <small className="muted">
                          {st.fan_in} {vi ? "tệp phụ thuộc" : "dependents"}
                        </small>
                      )}
                      <button
                        type="button"
                        className="jewel-evidence-btn"
                        onClick={() =>
                          onOpen?.({
                            path: st.path,
                            commit_sha: sha,
                            line_start: st.line_start || 1,
                            line_end: 25,
                          })
                        }
                      >
                        {vi ? "Mở tệp ↗" : "Open ↗"}
                      </button>
                    </div>
                  </div>

                  <p style={{ margin: 0, fontSize: 13.8, color: "var(--text-soft)" }}>{st.why_read}</p>

                  {st.key_symbols.length > 0 && (
                    <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 2 }}>
                      {st.key_symbols.map((sym) => (
                        <code
                          key={sym}
                          style={{
                            fontSize: 12,
                            padding: "2px 7px",
                            borderRadius: 6,
                            background: "rgba(255,255,255,0.04)",
                            color: "var(--jewel-gold)",
                          }}
                        >
                          {sym}
                        </code>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>

          {/* .env Variables & Runbook Commands */}
          <div className="overview-grid">
            <section className="jewel-card" style={{ display: "grid", gap: 12, alignContent: "start" }}>
              <h3 className="jewel-section-h2" style={{ margin: 0 }}>
                {vi
                  ? `Biến môi trường .env phát hiện (${onboarding.env_vars.length})`
                  : `Detected .env Variables (${onboarding.env_vars.length})`}
              </h3>
              {onboarding.env_vars.length === 0 ? (
                <p className="muted" style={{ margin: 0 }}>
                  {vi ? "Không phát hiện biến môi trường tùy chỉnh trong snapshot này." : "No custom environment variables detected."}
                </p>
              ) : (
                <div style={{ display: "grid", gap: 8, maxHeight: 420, overflowY: "auto", paddingRight: 4 }}>
                  {onboarding.env_vars.map((ev) => (
                    <div
                      key={ev.name}
                      style={{
                        padding: "9px 12px",
                        borderRadius: 10,
                        background: "var(--jewel-glass-soft)",
                        border: "1px solid var(--jewel-border)",
                        display: "grid",
                        gap: 5,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                        <code style={{ color: "var(--jewel-gold)", fontSize: 13, fontWeight: 700 }}>{ev.name}</code>
                        <div style={{ display: "flex", gap: 6 }}>
                          <span className="jewel-tech-chip" style={{ fontSize: 11.5 }}>
                            {ev.required ? (vi ? "Bắt buộc" : "Required") : vi ? "Tùy chọn" : "Optional"}
                          </span>
                          {ev.is_secret && (
                            <span
                              className="jewel-tech-chip"
                              style={{ fontSize: 11.5, color: "#FDA4AF", borderColor: "rgba(244, 63, 94, 0.4)" }}
                            >
                              {vi ? "Bí mật" : "Secret"}
                            </span>
                          )}
                        </div>
                      </div>
                      {ev.default_hint && (
                        <div className="muted" style={{ fontSize: 12 }}>
                          {vi ? "Mặc định / Mẫu:" : "Default / Sample:"} <code>{ev.default_hint}</code>
                        </div>
                      )}
                      {ev.references.length > 0 && (
                        <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                          {ev.references.map((ref, idx) => (
                            <button
                              key={`${ref.path}-${ref.line}-${idx}`}
                              type="button"
                              className="source-chip"
                              style={{ fontSize: 11.5 }}
                              onClick={() =>
                                onOpen?.({
                                  path: ref.path,
                                  commit_sha: sha,
                                  line_start: ref.line,
                                  line_end: ref.line + 4,
                                })
                              }
                            >
                              {ref.path}:{ref.line}
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="jewel-card" style={{ display: "grid", gap: 12, alignContent: "start" }}>
              <h3 className="jewel-section-h2" style={{ margin: 0 }}>
                {vi
                  ? `Lệnh cài đặt, chạy & kiểm thử (${onboarding.commands.length})`
                  : `Install, Run & Test Commands (${onboarding.commands.length})`}
              </h3>
              {onboarding.commands.length === 0 ? (
                <p className="muted" style={{ margin: 0 }}>
                  {vi ? "Không tìm thấy package.json, requirements.txt hoặc docker-compose.yml." : "No manifest run commands detected."}
                </p>
              ) : (
                <div style={{ display: "grid", gap: 8 }}>
                  {onboarding.commands.map((cmd, idx) => (
                    <div
                      key={`${cmd.command}-${idx}`}
                      style={{
                        padding: "10px 12px",
                        borderRadius: 10,
                        background: "var(--jewel-glass-soft)",
                        border: "1px solid var(--jewel-border)",
                        display: "grid",
                        gap: 6,
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <span style={{ fontSize: 13.5, fontWeight: 600 }}>{cmd.label}</span>
                        <span className="jewel-tech-chip" style={{ fontSize: 11.5 }}>
                          {cmd.category}
                        </span>
                      </div>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                        <code style={{ color: "var(--jewel-aqua)", fontSize: 13, wordBreak: "break-all" }}>{cmd.command}</code>
                        <button
                          type="button"
                          className="jewel-ghost-btn"
                          style={{ padding: "4px 10px", fontSize: 12 }}
                          onClick={() => copyCommand(cmd.command)}
                        >
                          {copiedCmd === cmd.command ? (vi ? "Đã chép" : "Copied") : vi ? "Chép" : "Copy"}
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </div>
        </>
      )}

      {/* SUB-VIEW 2: REAL-WORLD SECURITY & SECRET AUDIT */}
      {mode === "security" && security && (
        <>
          <section className="jewel-card" style={{ display: "grid", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 14 }}>
              <div>
                <h2 className="jewel-section-h2" style={{ marginBottom: 4 }}>
                  {vi ? "Kiểm định Bảo mật & Lộ Khóa Bí mật" : "Security & Secret Exposure Audit"}
                </h2>
                <p className="muted" style={{ margin: 0, fontSize: 14 }}>
                  {vi
                    ? "Tự động phát hiện API key/mật khẩu cứng (đã che an toàn), SQL Injection, Command Injection, XSS, CORS & mã băm yếu."
                    : "Detects exposed secrets (redacted), SQL Injection, Command Injection, DOM XSS, insecure CORS/TLS, and weak crypto."}
                </p>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                <div
                  style={{
                    padding: "10px 18px",
                    borderRadius: 14,
                    background: "var(--jewel-glass-soft)",
                    border: "1px solid var(--jewel-border)",
                    textAlign: "center",
                  }}
                >
                  <div className="muted" style={{ fontSize: 11.5, textTransform: "uppercase", letterSpacing: 0.6 }}>
                    {vi ? "Điểm an toàn" : "Security Score"}
                  </div>
                  <div style={{ fontSize: 26, fontWeight: 800, color: security.security_score >= 70 ? "var(--jewel-mint)" : "var(--jewel-gold)" }}>
                    {security.security_score}/100 · {security.grade}
                  </div>
                </div>
              </div>
            </div>

            {/* Severity filter pills */}
            <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
              {(
                [
                  ["all", vi ? `Tất cả (${security.counts.total})` : `All (${security.counts.total})`],
                  ["critical", `Critical (${security.counts.critical})`],
                  ["high", `High (${security.counts.high})`],
                  ["medium", `Medium (${security.counts.medium})`],
                  ["low", `Low / Test (${security.counts.low})`],
                ] as Array<[SeverityFilter, string]>
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className="jewel-subtab"
                  aria-pressed={sevFilter === key}
                  onClick={() => setSevFilter(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </section>

          {filteredFindings.length === 0 ? (
            <section className="jewel-card" style={{ textAlign: "center", padding: "28px 20px" }}>
              <Icon name="check" size={26} />
              <h3 style={{ margin: "10px 0 6px" }}>
                {vi ? "Không phát hiện lỗ hổng hay lộ khóa ở mức lọc này" : "No security issues found in this filter"}
              </h3>
              <p className="muted" style={{ margin: 0 }}>
                {vi
                  ? "Các mẫu kiểm tra tĩnh phổ biến đều sạch. Vẫn nên chạy kiểm thử phụ thuộc (npm audit / pip-audit) định kỳ."
                  : "Static secret and vulnerability checks passed for this view."}
              </p>
            </section>
          ) : (
            <div style={{ display: "grid", gap: 12 }}>
              {filteredFindings.map((fd) => {
                const palette = SEV_COLOR[fd.severity];
                const aiRes = secAiMap[fd.id];
                const aiLoading = secAiBusyId === fd.id;
                return (
                  <section key={fd.id} className="jewel-card" style={{ display: "grid", gap: 10 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10, flexWrap: "wrap" }}>
                      <div style={{ display: "grid", gap: 4 }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                          <span
                            style={{
                              padding: "2px 9px",
                              borderRadius: 999,
                              fontSize: 12,
                              fontWeight: 700,
                              textTransform: "uppercase",
                              background: palette.bg,
                              border: `1px solid ${palette.border}`,
                              color: palette.fg,
                            }}
                          >
                            {fd.severity}
                          </span>
                          <span className="jewel-tech-chip" style={{ fontSize: 12 }}>
                            {fd.cwe}
                          </span>
                          <strong style={{ fontSize: 15.5 }}>{fd.title}</strong>
                        </div>
                        <button
                          type="button"
                          className="source-chip"
                          style={{ width: "fit-content" }}
                          onClick={() =>
                            onOpen?.({
                              path: fd.path,
                              commit_sha: sha,
                              line_start: fd.line_start,
                              line_end: fd.line_end,
                            })
                          }
                        >
                          {fd.path}:{fd.line_start}
                        </button>
                      </div>

                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                        <button
                          type="button"
                          className="jewel-evidence-btn"
                          onClick={() =>
                            onOpen?.({
                              path: fd.path,
                              commit_sha: sha,
                              line_start: fd.line_start,
                              line_end: fd.line_end,
                            })
                          }
                        >
                          {vi ? "Mở dòng code ↗" : "Open code ↗"}
                        </button>
                        <button
                          type="button"
                          className="jewel-cta-btn jewel-scan-cta"
                          style={{ padding: "6px 12px", fontSize: 13 }}
                          disabled={!!secAiBusyId}
                          onClick={() => void runSecurityAi(fd)}
                        >
                          {aiLoading ? <span className="spinner" /> : <Icon name="sparkles" size={14} />}
                          {aiLoading
                            ? vi
                              ? "Đang phân tích..."
                              : "Diagnosing..."
                            : vi
                              ? "AI Chẩn đoán & Cách vá [E#]"
                              : "AI Diagnose & Fix [E#]"}
                        </button>
                      </div>
                    </div>

                    <p style={{ margin: 0, fontSize: 13.8, color: "var(--text-soft)" }}>{fd.description}</p>

                    <pre
                      style={{
                        margin: 0,
                        padding: "9px 12px",
                        borderRadius: 10,
                        background: "rgba(3, 12, 14, 0.72)",
                        border: "1px solid var(--jewel-border)",
                        fontFamily: "var(--mono)",
                        fontSize: 12.8,
                        color: "var(--jewel-gold)",
                        overflowX: "auto",
                      }}
                    >
                      {fd.snippet}
                    </pre>

                    <div
                      style={{
                        fontSize: 13.5,
                        color: "var(--jewel-mint)",
                        padding: "8px 12px",
                        borderRadius: 10,
                        background: "rgba(16, 185, 129, 0.08)",
                        border: "1px solid rgba(46, 229, 157, 0.22)",
                      }}
                    >
                      <strong>{vi ? "Khuyến nghị xử lý: " : "Recommended fix: "}</strong>
                      {fd.fix_guide}
                    </div>

                    {aiRes && (
                      <div
                        style={{
                          padding: "12px 14px",
                          borderRadius: 12,
                          background: "var(--jewel-glass-soft)",
                          border: "1px solid rgba(34, 211, 238, 0.35)",
                        }}
                      >
                        <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
                          {aiRes.mode === "trained_llm" ? `Archaeologist AI (${aiRes.model})` : "Grounded Static Evidence"}
                        </div>
                        <GroundedCitationText result={aiRes} onOpen={onOpen} />
                      </div>
                    )}
                  </section>
                );
              })}
            </div>
          )}
        </>
      )}
    </div>
  );
}
