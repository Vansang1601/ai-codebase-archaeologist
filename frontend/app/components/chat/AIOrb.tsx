"use client";

export type OrbState = "idle" | "thinking" | "streaming";

export default function AIOrb({
  state = "idle",
  size = 28,
}: {
  state?: OrbState;
  size?: number;
}) {
  return (
    <span
      className={`ai-orb-wrap ${state}`}
      style={{ width: size, height: size }}
      aria-hidden="true"
    >
      <span className="ai-orb-sphere" />
      <span className="ai-orb-ring" />
    </span>
  );
}
