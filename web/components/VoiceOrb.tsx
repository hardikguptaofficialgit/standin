/* The halftone sphere.

   Not a 3D render and not a stock asset: a sphere drawn the way a print shop shaded a ball
   before gradients existed. One light direction sets each dot's area, so there is no gradient
   fill, no glow, no highlight and no shadow: the shading is the dots themselves.

   It is also the voice control on a profile page, so it has to read as a control at button
   sizes, not just as a picture. Two things make that work: the lattice coarsens as the sphere
   gets smaller (a fine screen turns to grey mush under about 100 px), and the states are carried
   by things a person can see at a glance - a ring when it is listening, a slow pulse while it
   thinks, and a size that follows the voice level while it speaks. */

"use client";
import { useMemo } from "react";

const C = 190;
const R = 168;
const LIGHT = [-0.42, -0.62, 0.66];
const NORM = Math.hypot(LIGHT[0], LIGHT[1], LIGHT[2]);
const [LX, LY, LZ] = LIGHT.map((v) => v / NORM);

type State = "idle" | "listening" | "thinking" | "speaking";

function lattice(size: number) {
  // Coarser screens at smaller sizes keep the object readable instead of turning it to grey.
  if (size >= 240) return { step: 8, minR: 0.55 };
  if (size >= 120) return { step: 11, minR: 0.95 };
  if (size >= 84) return { step: 16, minR: 1.6 };
  return { step: 21, minR: 2.3 };
}

function dots(step: number, minR: number) {
  const out: { x: number; y: number; r: number }[] = [];
  for (let gy = -R; gy <= R; gy += step) {
    for (let gx = -R; gx <= R; gx += step) {
      const d = Math.hypot(gx, gy) / R;
      if (d > 1) continue;
      const z = Math.sqrt(Math.max(0, 1 - d * d));
      const lambert = Math.max(0, (gx / R) * LX + (gy / R) * LY + z * LZ);
      const shade = (1 - lambert) ** 1.35;
      const r = 0.3 + 3.3 * shade;
      if (r < minR) continue;
      out.push({ x: C + gx, y: C + gy, r: Math.round(r * 100) / 100 });
    }
  }
  return out;
}

export default function VoiceOrb({
  size = 380,
  state = "idle",
  level = 0,
  className = "",
  label,
}: {
  size?: number;
  state?: State;
  level?: number;
  className?: string;
  label?: string;
}) {
  const { step, minR } = lattice(size);
  const DOTS = useMemo(() => dots(step, minR), [step, minR]);
  const l = Math.min(1, Math.max(0, level));
  const active = state === "listening" || state === "speaking";
  const grow = 1 + (state === "speaking" ? 0.1 : 0.06) * l;

  return (
    <svg
      viewBox="0 0 380 380"
      width={size}
      height={size}
      role={label ? "img" : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      className={className}
    >
      {/* The ring is the control's edge: it is what says "this is a thing you press" at 56 px. */}
      <circle cx={C} cy={C} r={R + 10} fill="none" stroke="var(--color-ink)"
        strokeWidth={size >= 240 ? 0.75 : 2} opacity={active ? 0.9 : 0.35} />
      {state === "listening" && (
        <circle cx={C} cy={C} r={R + 18} fill="none" stroke="var(--color-ink)"
          strokeWidth={size >= 240 ? 0.5 : 1.5} opacity={0.18 + 0.32 * l} />
      )}
      <g
        style={{
          transform: `scale(${grow})`,
          transformOrigin: "190px 190px",
          transition: "transform 90ms linear, opacity 200ms linear",
          opacity: state === "thinking" ? 0.62 : 1,
        }}
        className={state === "thinking" ? "motion-safe:animate-pulse" : undefined}
      >
        {DOTS.map((d, i) => (
          <circle key={i} cx={d.x} cy={d.y} r={d.r} fill="var(--color-ink)" />
        ))}
      </g>
    </svg>
  );
}
