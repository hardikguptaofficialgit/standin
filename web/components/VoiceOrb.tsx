/* The one generated object on the clay variant.

   Not a 3D render and not a stock asset: it is a halftone sphere, the way a print shop would
   shade a ball before gradients existed. Dot area carries the light, so there is no gradient
   fill, no glow, no highlight, no shadow. Black dots on paper, one hairline ring, nothing else.

   It stands for the voice: a thing that answers when you talk to it. */

const R = 168;        // sphere radius in view units
const STEP = 8.4;     // dot lattice pitch
const C = 190;        // centre

function dots() {
  const out: { x: number; y: number; r: number }[] = [];
  for (let gy = -R; gy <= R; gy += STEP) {
    for (let gx = -R; gx <= R; gx += STEP) {
      const d = Math.hypot(gx, gy) / R;
      if (d > 1) continue;
      const z = Math.sqrt(1 - d * d);
      // Light from the upper left. Area, not colour, encodes how much of it lands here.
      const lit = 0.55 * z + 0.45 * Math.max(0, (-gx * 0.62 - gy * 0.78) / R);
      const r = 0.45 + 2.55 * Math.min(1, Math.max(0, lit + 0.18));
      if (r < 0.8) continue;
      out.push({ x: C + gx, y: C + gy, r: Math.round(r * 100) / 100 });
    }
  }
  return out;
}

const DOTS = dots();

export default function VoiceOrb({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 380 380" role="img" aria-label="A sphere drawn in black halftone dots" className={className}>
      <circle cx={C} cy={C} r={R + 10} fill="none" stroke="var(--color-ink)" strokeWidth="0.75" opacity="0.35" />
      {DOTS.map((d, i) => (
        <circle key={i} cx={d.x} cy={d.y} r={d.r} fill="var(--color-ink)" />
      ))}
    </svg>
  );
}
