// On browsers without View Transitions, sweep a luminous emerald lidar curtain across the viewport
// while applying the new palette underneath. Decorative and non-blocking.
async function sweepWithScanCurtain(apply: () => void, toDark: boolean) {
  const cover = document.createElement("div");
  cover.className = `theme-shutters ${toDark ? "to-dark" : "to-light"}`;
  cover.setAttribute("aria-hidden", "true");
  const beam = document.createElement("span");
  beam.className = "theme-scan-beam";
  cover.appendChild(beam);
  document.body.appendChild(cover);

  apply();

  const anim = cover.animate(
    [
      { clipPath: "inset(0 0 0 0)", opacity: 0.96 },
      { clipPath: "inset(0 0 0 0)", opacity: 0.92, offset: 0.14 },
      { clipPath: "inset(0 0 0 100%)", opacity: 0.85 },
    ],
    { duration: 1040, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" }
  );

  beam.animate(
    [
      { transform: "translateX(-8vw)", opacity: 0 },
      { transform: "translateX(12vw)", opacity: 1, offset: 0.15 },
      { transform: "translateX(104vw)", opacity: 0.9 },
    ],
    { duration: 1040, easing: "cubic-bezier(0.22, 1, 0.36, 1)", fill: "forwards" }
  );

  try {
    await anim.finished;
  } finally {
    cover.remove();
  }
}

export async function peelTheme(apply: () => void, origin?: { x: number; y: number }) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    apply();
    return;
  }

  const root = document.documentElement;
  const nextDark = !root.classList.contains("dark");

  if (!document.startViewTransition || !CSS.supports("clip-path", "circle(10px at 0 0)")) {
    if (typeof Element.prototype.animate === "function") await sweepWithScanCurtain(apply, nextDark);
    else apply();
    return;
  }

  const vw = window.innerWidth || 1280;
  const vh = window.innerHeight || 800;
  const ox = origin ? Math.round(origin.x) : Math.round(vw * 0.84);
  const oy = origin ? Math.round(origin.y) : 34;
  const radius = Math.ceil(Math.hypot(Math.max(ox, vw - ox), Math.max(oy, vh - oy)));

  root.style.setProperty("--theme-ox", `${ox}px`);
  root.style.setProperty("--theme-oy", `${oy}px`);
  root.style.setProperty("--theme-r", `${radius}px`);
  root.dataset.themePeel = nextDark ? "to-dark" : "to-light";

  try {
    const transition = document.startViewTransition(apply);
    await transition.finished;
  } finally {
    delete root.dataset.themePeel;
    root.style.removeProperty("--theme-ox");
    root.style.removeProperty("--theme-oy");
    root.style.removeProperty("--theme-r");
  }
}
