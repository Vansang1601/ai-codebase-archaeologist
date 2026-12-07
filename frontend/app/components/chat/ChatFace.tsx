"use client";

import { useId } from "react";

/**
 * Renders the animated assistant face icon and strips its dark backing cleanly
 * so the glowing eyes & mouth tint to `--chat-eye` in both Light and Dark mode.
 */
export default function ChatFace({ size = 38 }: { size?: number }) {
  const uid = useId().replace(/:/g, "");
  const filterId = `chat-eye-tint-${uid}`;

  return (
    <span className="chat-face" style={{ width: size, height: size }} aria-hidden="true">
      <svg width="0" height="0" focusable="false" aria-hidden="true" style={{ position: "absolute" }}>
        <defs>
          <filter id={filterId} colorInterpolationFilters="sRGB">
            <feColorMatrix
              type="matrix"
              values="
                0 0 0 0 0
                0 0 0 0 0
                0 0 0 0 0
                1.4 1.8 1.4 0 -0.78"
              result="eyeMask"
            />
            <feFlood floodColor="var(--chat-eye, #047857)" />
            <feComposite in2="eyeMask" operator="in" />
          </filter>
        </defs>
      </svg>
      <picture style={{ width: size, height: size, display: "block" }}>
        <source media="(prefers-reduced-motion: reduce)" srcSet="/doi-mat-icon-still.png" />
        <img
          src="/doi-mat-icon.gif"
          width={size}
          height={size}
          alt=""
          style={{
            width: size,
            height: size,
            display: "block",
            borderRadius: "50%",
            objectFit: "cover",
            transform: "scale(1.14)",
            filter: `url(#${filterId})`,
          }}
        />
      </picture>
    </span>
  );
}
