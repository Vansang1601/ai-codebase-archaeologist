"use client";

import type { EvidenceItem, SourceLocation } from "../../../lib/api";

export default function EvidencePanel({
  evidence,
  onOpenSource,
}: {
  evidence: EvidenceItem[];
  onOpenSource?: (source: SourceLocation) => void;
}) {
  return (
    <aside className="chat-evidence-col" aria-label="Bằng chứng mã nguồn">
      <div style={{ fontSize: 13, fontWeight: 700, display: "flex", justifyContent: "space-between" }}>
        <span>Bằng chứng & Tệp liên quan</span>
        <span style={{ color: "var(--chat-accent-2)" }}>{evidence.length}</span>
      </div>

      {evidence.length === 0 ? (
        <div style={{ fontSize: 12.5, color: "var(--chat-muted)", padding: "12px", borderRadius: 12, border: "1px dashed var(--chat-glass-border)" }}>
          Các đoạn trích dẫn mã nguồn liên quan sẽ hiển thị tại đây để bạn bấm xem trực tiếp.
        </div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          {evidence.map((ev, i) => (
            <button
              key={`${ev.path}-${ev.line_start}-${i}`}
              type="button"
              onClick={() =>
                onOpenSource?.({
                  path: ev.path,
                  commit_sha: ev.commit_sha,
                  line_start: ev.line_start,
                  line_end: ev.line_end,
                })
              }
              style={{
                textAlign: "left",
                padding: "9px 11px",
                borderRadius: 11,
                border: "1px solid var(--chat-glass-border)",
                background: "color-mix(in srgb, var(--chat-accent-2) 10%, transparent)",
                color: "var(--chat-text)",
                cursor: "pointer",
              }}
            >
              <div style={{ fontSize: 11.5, fontWeight: 700, color: "var(--chat-accent-2)" }}>
                [E{i + 1}] {ev.path}
              </div>
              <div style={{ fontSize: 11, color: "var(--chat-muted)", marginTop: 2 }}>
                Dòng {ev.line_start}–{ev.line_end} {ev.symbol_name ? `· ${ev.symbol_name}` : ""}
              </div>
            </button>
          ))}
        </div>
      )}
    </aside>
  );
}
