// On browsers without page snapshots, cover the old palette with five shutters
// before changing it. The panels are decorative and never intercept input.
async function peelWithShutters(apply: () => void) {
  const cover = document.createElement("div");
  cover.className = "theme-shutters";
  cover.setAttribute("aria-hidden", "true");
  const panels = Array.from({ length: 5 }, () => cover.appendChild(document.createElement("span")));
  document.body.appendChild(cover);

  const sweep = (opening: boolean) => Promise.all(panels.map((panel, i) => {
    const side = i % 2 === 0 ? -1 : 1;
    const outside = `translateX(${side * (opening ? -105 : 105)}%)`;
    const frames = opening ? ["translateX(0)", outside] : [outside, "translateX(0)"];
    return panel.animate(frames.map(transform => ({ transform })), {
      duration: 280, delay: i * 30, easing: "cubic-bezier(.45,0,.25,1)", fill: "both",
    }).finished;
  }));

  try {
    // Even if the cover animation is interrupted, apply the requested palette.
    try { await sweep(false); } finally { apply(); }
    await sweep(true);
  } finally {
    cover.remove();
  }
}

export async function peelTheme(apply: () => void) {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    apply();
    return;
  }
  if (!document.startViewTransition || !CSS.supports("mask-image", "linear-gradient(black, transparent)")) {
    if (typeof Element.prototype.animate === "function") await peelWithShutters(apply);
    else apply();
    return;
  }

  const root = document.documentElement;
  root.dataset.themePeel = "";
  try {
    const transition = document.startViewTransition(apply);
    await transition.finished;
  } finally {
    delete root.dataset.themePeel;
  }
}
