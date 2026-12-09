import Image from "next/image";
import type { Locale } from "../../lib/i18n";
import "./topo.css";

export default function ArchitectureFigure({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  return (
    <figure className="architecture-figure architecture-figure-cropped">
      <div className="architecture-crop-box">
        <Image
          src="/archaeologist-ui/hero-light.webp?v=4k2"
          width={4096}
          height={2304}
          priority
          unoptimized
          className="arc-art-light"
          alt={vi ? "Minh họa phân tích cấu trúc mã nguồn, AST và đồ thị phụ thuộc" : "Codebase structure, AST and dependency graph illustration"}
          sizes="(max-width: 850px) 94vw, 560px"
        />
        <Image
          src="/archaeologist-ui/hero-dark.webp?v=4k2"
          width={4096}
          height={2304}
          priority
          unoptimized
          className="arc-art-dark"
          alt={vi ? "Minh họa phân tích cấu trúc mã nguồn, AST và đồ thị phụ thuộc" : "Codebase structure, AST and dependency graph illustration"}
          sizes="(max-width: 850px) 94vw, 560px"
        />
      </div>
      <figcaption className="topo-cap">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
          <path d="M7 1.5 12.5 4.5 7 7.5 1.5 4.5zM1.5 7 7 10 12.5 7M1.5 9.5 7 12.5 12.5 9.5" />
        </svg>
        {vi ? "CẤU TRÚC MÃ NGUỒN & PHÂN TÍCH TĨNH" : "CODEBASE STRUCTURE & STATIC ANALYSIS"}
      </figcaption>
    </figure>
  );
}
