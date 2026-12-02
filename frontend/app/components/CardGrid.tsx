"use client";

import { useEffect, useRef, type ReactNode } from "react";

export default function CardGrid({ className, children }: { className: string; children: ReactNode }) {
  const grid = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!grid.current || !("IntersectionObserver" in window)) return;
    const observer = new IntersectionObserver(entries => {
      for (const { target, isIntersecting } of entries) {
        if (!isIntersecting) continue;
        target.setAttribute("data-arrived", "");
        observer.unobserve(target);
      }
    });
    for (const card of grid.current.children) {
      if (!card.hasAttribute("data-arrived")) observer.observe(card);
    }
    return () => observer.disconnect();
  }, [children]);

  return <div ref={grid} className={className + " motion-grid"}>{children}</div>;
}
