import Image from "next/image";
import type { Locale } from "../../lib/i18n";
import "./topo.css";

export default function ArchitectureFigure({ locale }: { locale: Locale }) {
  const vi = locale === "vi";
  return (
    <figure className="architecture-figure">
      <Image src="/architecture-topo.webp" width={1440} height={1080} priority unoptimized
        alt={vi ? "Mặt cắt kho mã nguồn: ngọn núi đường đồng mức trên các lớp xếp chồng" : "Repository cross-section: a contour-line mountain on stacked layers"}
        sizes="(max-width: 850px) 94vw, 540px" />
      <figcaption className="topo-cap">
        <svg width="14" height="14" viewBox="0 0 14 14" fill="none" stroke="currentColor" strokeWidth="1.2" aria-hidden="true">
          <path d="M7 1.5 12.5 4.5 7 7.5 1.5 4.5zM1.5 7 7 10 12.5 7M1.5 9.5 7 12.5 12.5 9.5" />
        </svg>
        {vi ? "MẶT CẮT KHO MÃ NGUỒN" : "REPOSITORY CROSS-SECTION"}
      </figcaption>
    </figure>
  );
}
