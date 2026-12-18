"use client";

import Image from "next/image";

export default function ArchieMascot({ size = 48 }: { size?: number }) {
  return (
    <span className="archie-mascot" aria-hidden="true" style={{ width: size, height: size }}>
      <Image unoptimized priority src="/final/chat.webp" alt="" width={size} height={size} />
    </span>
  );
}
