"use client";

import { useEffect, useState } from "react";
import { useI18n } from "../../lib/i18n";

interface StratumLayer {
  id: string;
  labelVi: string;
  labelEn: string;
  file: string;
  snippet: string;
  depth: string;
}

const LAYERS: StratumLayer[] = [
  {
    id: "frontend",
    labelVi: "Tầng 1 · Frontend UI",
    labelEn: "Layer 1 · Frontend UI",
    file: "frontend/app/page.tsx",
    snippet: "export default function HomePage() { return <Hero />; }",
    depth: "0m",
  },
  {
    id: "api",
    labelVi: "Tầng 2 · API Gateway",
    labelEn: "Layer 2 · API Gateway",
    file: "backend/app/chat_router.py",
    snippet: '@router.post("/api/chat") def stream_rag(): ...',
    depth: "-12m",
  },
  {
    id: "backend",
    labelVi: "Tầng 3 · Backend Logic",
    labelEn: "Layer 3 · Backend Logic",
    file: "backend/app/llm/registry.py",
    snippet: "client = get_llm_client() # OpenAI / Mock / Custom",
    depth: "-24m",
  },
  {
    id: "database",
    labelVi: "Tầng 4 · Database & ORM",
    labelEn: "Layer 4 · Database & ORM",
    file: "backend/app/models.py",
    snippet: "class Snapshot(Base): __tablename__ = 'snapshots'",
    depth: "-36m",
  },
  {
    id: "config",
    labelVi: "Tầng 5 · Config & Env",
    labelEn: "Layer 5 · Config & Env",
    file: ".env.example",
    snippet: "LLM_PROVIDER=openai_compatible | TRASH_RETENTION_DAYS=30",
    depth: "-48m",
  },
  {
    id: "test",
    labelVi: "Tầng 6 · Tests & CI",
    labelEn: "Layer 6 · Tests & CI",
    file: "backend/tests/test_security.py",
    snippet: "assert canonicalize_github_url(url).startswith('https://')",
    depth: "-60m",
  },
];

export default function StrataFigure({ expanded = false }: { expanded?: boolean; phase?: string }) {
  const { locale } = useI18n();
  const vi = locale === "vi";
  const [hovered, setHovered] = useState<string | null>("backend");
  const [counts, setCounts] = useState({ files: 128, funcs: 460, lines: 14200 });

  // Đếm số liệu nhẹ nhàng khi mount (tôn trọng prefers-reduced-motion)
  useEffect(() => {
    if (typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
      return;
    }
    const target = { files: 128, funcs: 460, lines: 14200 };
    let step = 0;
    const totalSteps = 18;
    const timer = setInterval(() => {
      step += 1;
      const ratio = step / totalSteps;
      setCounts({
        files: Math.round(target.files * ratio),
        funcs: Math.round(target.funcs * ratio),
        lines: Math.round(target.lines * ratio),
      });
      if (step >= totalSteps) clearInterval(timer);
    }, 28);
    return () => clearInterval(timer);
  }, []);

  const activeLayer = LAYERS.find((l) => l.id === hovered) ?? LAYERS[0];

  return (
    <figure
      className="strata-codebase"
      data-open={expanded}
      aria-label={vi ? "Mặt cắt mã nguồn khảo cổ gồm 6 tầng" : "Archaeological 6-layer codebase cross-section"}
    >
      <div className="strata-header-row">
        <span className="strata-title">{vi ? "MẶT CẮT MÃ NGUỒN" : "CODEBASE STRATA"}</span>
        <span className="strata-depth-badge">{activeLayer.depth}</span>
      </div>

      <div className="strata-stack">
        <div className="strata-scan-beam" aria-hidden="true" />
        {LAYERS.map((layer, idx) => {
          const isActive = hovered === layer.id;
          return (
            <button
              key={layer.id}
              type="button"
              className={`strata-layer-card${isActive ? " active" : ""}`}
              style={{ ["--layer-idx" as string]: idx }}
              onMouseEnter={() => setHovered(layer.id)}
              onFocus={() => setHovered(layer.id)}
              onClick={() => setHovered(layer.id)}
            >
              <div className="strata-layer-top">
                <span className="strata-layer-name">{vi ? layer.labelVi : layer.labelEn}</span>
                <code className="strata-layer-file">{layer.file}</code>
              </div>
              {isActive && (
                <div className="strata-layer-code" aria-live="polite">
                  <code>{layer.snippet}</code>
                </div>
              )}
            </button>
          );
        })}
      </div>

      <figcaption className="strata-counters">
        <div>
          <strong>{counts.files.toLocaleString(vi ? "vi-VN" : "en-US")}</strong>
          <span>{vi ? "Tệp" : "Files"}</span>
        </div>
        <div>
          <strong>{counts.funcs.toLocaleString(vi ? "vi-VN" : "en-US")}</strong>
          <span>{vi ? "Hàm / Lớp" : "Functions"}</span>
        </div>
        <div>
          <strong>{counts.lines.toLocaleString(vi ? "vi-VN" : "en-US")}</strong>
          <span>{vi ? "Dòng mã" : "Lines"}</span>
        </div>
      </figcaption>
    </figure>
  );
}
