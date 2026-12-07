"use client";
import React from "react";

export default function CodebaseVisual({ locale = "en" }: { locale?: string }) {
  const vi = locale === "vi";
  return (
    <svg
      className="arc-codebase-visual"
      viewBox="0 0 640 420"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      role="img"
      aria-label={vi ? "Minh họa cấu trúc mã nguồn và bằng chứng" : "Codebase architecture and evidence illustration"}
    >
      <defs>
        <pattern id="arc-tech-grid" width="24" height="24" patternUnits="userSpaceOnUse">
          <path d="M 24 0 L 0 0 0 24" stroke="var(--arc-visual-line)" strokeWidth="0.6" strokeOpacity="0.45" />
        </pattern>
      </defs>

      {/* Canvas */}
      <rect x="1" y="1" width="638" height="418" rx="12" fill="var(--arc-visual-bg)" stroke="var(--arc-visual-line)" strokeWidth="1.2" />
      <rect x="1" y="1" width="638" height="418" rx="12" fill="url(#arc-tech-grid)" />

      {/* Top Window Bar */}
      <rect x="1" y="1" width="638" height="36" rx="12" fill="var(--arc-visual-card)" />
      <line x1="1" y1="37" x2="639" y2="37" stroke="var(--arc-visual-line)" strokeWidth="1" />
      <circle cx="22" cy="19" r="4" fill="var(--arc-visual-line)" />
      <circle cx="36" cy="19" r="4" fill="var(--arc-visual-line)" />
      <circle cx="50" cy="19" r="4" fill="var(--arc-visual-accent)" />
      <text x="70" y="23" fontFamily="monospace" fontSize="11" fontWeight="600" fill="var(--arc-visual-muted)">
        ARCHAEOLOGIST // SNAPSHOT GRAPH
      </text>
      <rect x="524" y="10" width="98" height="18" rx="4" fill="var(--arc-visual-tint)" stroke="var(--arc-visual-accent)" strokeWidth="0.8" strokeOpacity="0.6" />
      <text x="573" y="22" textAnchor="middle" fontFamily="monospace" fontSize="9.5" fontWeight="700" fill="var(--arc-visual-accent)">
        SHA: 9F4A2C1
      </text>

      {/* Left Panel: File & Module Tree */}
      <rect x="20" y="54" width="176" height="262" rx="8" fill="var(--arc-visual-card)" stroke="var(--arc-visual-line)" strokeWidth="1" />
      <text x="34" y="76" fontFamily="monospace" fontSize="10" fontWeight="700" fill="var(--arc-visual-muted)">
        MODULES
      </text>
      <line x1="20" y1="86" x2="196" y2="86" stroke="var(--arc-visual-line)" strokeWidth="0.8" />
      <text x="34" y="108" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">app/</text>
      <text x="46" y="130" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">routes/auth.py</text>
      <rect x="28" y="142" width="160" height="26" rx="5" fill="var(--arc-visual-tint)" stroke="var(--arc-visual-accent)" strokeWidth="1" />
      <text x="46" y="159" fontFamily="monospace" fontSize="11" fontWeight="700" fill="var(--arc-visual-accent)">services/session.py</text>
      <text x="46" y="186" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">models/user.py</text>
      <text x="46" y="208" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">core/security.py</text>
      <text x="34" y="232" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">tests/</text>
      <text x="34" y="254" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">README.md</text>

      {/* Dependency Connector */}
      <path d="M 196 155 C 220 155, 212 122, 236 122" stroke="var(--arc-visual-accent)" strokeWidth="1.5" strokeDasharray="4 3" />
      <circle cx="196" cy="155" r="3" fill="var(--arc-visual-accent)" />
      <circle cx="236" cy="122" r="3" fill="var(--arc-visual-accent)" />

      {/* Right Top Panel: Source Slice */}
      <rect x="236" y="54" width="384" height="148" rx="8" fill="var(--arc-visual-card)" stroke="var(--arc-visual-line)" strokeWidth="1" />
      <text x="252" y="75" fontFamily="monospace" fontSize="10.5" fontWeight="700" fill="var(--arc-visual-ink)">
        services/session.py : L14-L18
      </text>
      <line x1="236" y1="84" x2="620" y2="84" stroke="var(--arc-visual-line)" strokeWidth="0.8" />
      <text x="252" y="106" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">14</text>
      <text x="278" y="106" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-accent)">def verify_session(token: str):</text>
      <text x="252" y="126" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">15</text>
      <text x="294" y="126" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-ink)">claims = decode_jwt(token)</text>
      <text x="252" y="146" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">16</text>
      <text x="294" y="146" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-ink)">if is_revoked(claims.jti):</text>
      <text x="252" y="166" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">17</text>
      <text x="310" y="166" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">raise AuthError(&quot;revoked&quot;)</text>
      <text x="252" y="186" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-muted)">18</text>
      <text x="294" y="186" fontFamily="monospace" fontSize="11" fill="var(--arc-visual-ink)">return claims</text>

      {/* Right Middle Panel: Analysis Pipeline */}
      <rect x="236" y="218" width="384" height="98" rx="8" fill="var(--arc-visual-card)" stroke="var(--arc-visual-line)" strokeWidth="1" />
      <text x="252" y="240" fontFamily="monospace" fontSize="10" fontWeight="700" fill="var(--arc-visual-muted)">
        {vi ? "ĐƯỜNG ỐNG PHÂN TÍCH TĨNH" : "STATIC INTELLIGENCE PIPELINE"}
      </text>
      {[
        { x: 252, label: "AST" },
        { x: 342, label: "GRAPH" },
        { x: 432, label: "GIT" },
        { x: 522, label: "RAG" },
      ].map((item) => (
        <g key={item.label}>
          <rect x={item.x} y="256" width="80" height="42" rx="6" fill="var(--arc-visual-tint)" stroke="var(--arc-visual-accent)" strokeWidth="0.9" strokeOpacity="0.65" />
          <text x={item.x + 40} y="281" textAnchor="middle" fontFamily="monospace" fontSize="11" fontWeight="700" fill="var(--arc-visual-accent)">
            {item.label}
          </text>
        </g>
      ))}

      {/* Bottom Evidence Bar */}
      <rect x="20" y="334" width="600" height="66" rx="8" fill="var(--arc-visual-card)" stroke="var(--arc-visual-accent)" strokeWidth="1" strokeOpacity="0.7" />
      <rect x="34" y="352" width="36" height="28" rx="5" fill="var(--arc-visual-accent)" />
      <text x="52" y="370" textAnchor="middle" fontFamily="monospace" fontSize="11" fontWeight="700" fill="var(--arc-visual-on-accent)">
        [E1]
      </text>
      <text x="84" y="362" fontFamily="sans-serif" fontSize="12.5" fontWeight="700" fill="var(--arc-visual-ink)">
        {vi ? "Dẫn chứng xác thực theo Snapshot" : "Snapshot-Verified Source Evidence"}
      </text>
      <text x="84" y="381" fontFamily="monospace" fontSize="10.5" fill="var(--arc-visual-muted)">
        services/session.py:14-18 · static_confirmed · 0 ungrounded claims
      </text>
    </svg>
  );
}
