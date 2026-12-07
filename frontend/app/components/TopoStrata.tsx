"use client";

import { useEffect, useRef } from "react";
import type { Locale } from "../../lib/i18n";
import "./topo.css";

export default function TopoStrata({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let stop: (() => void) | undefined, dead = false;
    // Nạp three.js khi cần để không làm nặng bundle chính.
    import("./topoScene").then((m) => {
      if (dead || !host.current) return;
      try { stop = m.mountTopoScene(host.current); } catch { /* thiết bị không hỗ trợ WebGL: giữ nền lưới chấm */ }
    });
    return () => { dead = true; stop?.(); };
  }, []);

  return (
    <div className="topo-model">
      {["tl", "tr", "bl", "br"].map((c) => <i key={c} className={"topo-x " + c} aria-hidden="true" />)}
      <div ref={host} className="topo-stage" role="img"
        aria-label={vi ? "Mô hình núi địa hình trên các lớp xếp chồng, xoay vòng liên tục" : "Topographic mountain on stacked layers, rotating continuously"} />
      <p className="topo-cap">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
          <path d="M7 1.5 12.5 4.5 7 7.5 1.5 4.5zM1.5 7 7 10 12.5 7M1.5 9.5 7 12.5 12.5 9.5" />
        </svg>
        {vi ? "MẶT CẮT KHO MÃ NGUỒN" : "REPOSITORY CROSS-SECTION"}
      </p>
    </div>
  );
}
