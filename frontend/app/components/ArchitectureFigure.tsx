import Image from "next/image";
import type { Locale } from "../../lib/i18n";
import "./topo.css";

export default function ArchitectureFigure({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  return (
    <figure className="architecture-figure architecture-figure-mascot">
      <div className="architecture-crop-box">
        <Image
          src="/final/Archie.webp"
          width={1536}
          height={1024}
          priority
          unoptimized
          className="archie-analysis-art"
          alt={vi ? "Robot Archie đồng hành trong quá trình phân tích mã nguồn" : "Archie mascot accompanying the code analysis process"}
          sizes="(max-width: 900px) 90vw, 360px"
        />
      </div>
      <figcaption className="topo-cap">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
          <path d="M7 1.5 12.5 4.5 7 7.5 1.5 4.5zM1.5 7 7 10 12.5 7M1.5 9.5 7 12.5 12.5 9.5" />
        </svg>
        {vi ? "ARCHIE ĐANG PHÂN TÍCH MÃ NGUỒN" : "ARCHIE IS ANALYZING THE CODEBASE"}
      </figcaption>
    </figure>
  );
}
