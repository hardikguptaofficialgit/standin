/* The one generated object on the clay variant.

   Not a 3D render and not a stock asset: a halftone sphere, the way a print shop shaded a ball
   before gradients existed. A single light direction sets each dot's area, so there is no
   gradient fill, no glow, no highlight and no shadow: the shading is the dots themselves.
   Black on paper, one hairline ring, nothing else.

   It stands for the voice: a thing that answers when you talk to it. */

const R = 168;          // sphere radius, view units
const STEP = 8;         // dot lattice pitch
const C = 190;          // centre
const LIGHT = [-0.42, -0.62, 0.66];
const NORM = Math.hypot(LIGHT[0], LIGHT[1], LIGHT[2]);
const [LX, LY, LZ] = LIGHT.map((v) => v / NORM);

function dots() {
  const out: { x: number; y: number; r: number }[] = [];
  for (let gy = -R; gy <= R; gy += STEP) {
    for (let gx = -R; gx <= R; gx += STEP) {
      const d = Math.hypot(gx, gy) / R;
      if (d > 1) continue;
      const z = Math.sqrt(Math.max(0, 1 - d * d));
      const lambert = Math.max(0, (gx / R) * LX + (gy / R) * LY + z * LZ);
      const shade = (1 - lambert) ** 1.35;
      const r = 0.3 + 3.3 * shade;
      if (r < 0.55) continue;
      out.push({ x: C + gx, y: C + gy, r: Math.round(r * 100) / 100 });
    }
  }
  return out;
}

const DOTS = dots();

export default function VoiceOrb({ className = "" }: { className?: string }) {
  return (
    <svg viewBox="0 0 380 380" role="img" aria-label="A sphere drawn in black halftone dots, lit from the upper left" className={className}>
      <circle cx={C} cy={C} r={R + 10} fill="none" stroke="var(--color-ink)" strokeWidth="0.75" opacity="0.35" />
      {DOTS.map((d, i) => (
        <circle key={i} cx={d.x} cy={d.y} r={d.r} fill="var(--color-ink)" />
      ))}
    </svg>
  );
}
