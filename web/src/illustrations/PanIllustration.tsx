/**
 * Original top-down illustration of a kadhai of gajar ka halwa.
 *
 * It is an illustration, not evidence: it explains the "spatula trail" cue
 * from the sample. Swap this component for real footage stills once
 * authentic, consented cooking photography is available; the props
 * (`state`, `progress`) describe what the picture must show.
 */
import { useId, useMemo } from "react";

export type PanState = "wet" | "ready";

interface Props {
  state: PanState;
  /** How far the spatula has been drawn through, 0 to 100. */
  progress: number;
  className?: string;
  /** Accessible title; describe what the viewer should notice. */
  title?: string;
}

type Pt = [number, number];
// The trail the spatula draws across the pan (cubic Bézier).
const TRAIL: [Pt, Pt, Pt, Pt] = [
  [92, 222],
  [160, 186],
  [242, 236],
  [308, 184],
];
const TRAIL_D = `M${TRAIL[0]} C${TRAIL[1]} ${TRAIL[2]} ${TRAIL[3]}`;

function bezier(t: number): Pt {
  const [a, b, c, d] = TRAIL;
  const u = 1 - t;
  const f = (i: 0 | 1) =>
    u * u * u * a[i] + 3 * u * u * t * b[i] + 3 * u * t * t * c[i] + t * t * t * d[i];
  return [f(0), f(1)];
}

// Arc-length table so the cut and the spatula stay aligned.
const SAMPLES = (() => {
  const pts: { p: Pt; len: number }[] = [];
  let len = 0;
  let prev = bezier(0);
  for (let i = 0; i <= 120; i++) {
    const p = bezier(i / 120);
    len += Math.hypot(p[0] - prev[0], p[1] - prev[1]);
    pts.push({ p, len });
    prev = p;
  }
  return pts;
})();
const TRAIL_LEN = SAMPLES[SAMPLES.length - 1].len;

function pointAt(fraction: number): { p: Pt; angle: number } {
  const target = fraction * TRAIL_LEN;
  let i = SAMPLES.findIndex((s) => s.len >= target);
  if (i < 1) i = 1;
  const a = SAMPLES[i - 1].p;
  const b = SAMPLES[i].p;
  return { p: b, angle: (Math.atan2(b[1] - a[1], b[0] - a[0]) * 180) / Math.PI };
}

/** Deterministic pseudo-random numbers so the drawing is stable. */
function rng(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

interface Shred {
  d: string;
  tone: number;
  w: number;
}

function makeShreds(count: number, seed: number): Shred[] {
  const r = rng(seed);
  const out: Shred[] = [];
  for (let i = 0; i < count; i++) {
    const rad = Math.sqrt(r()) * 138;
    const th = r() * Math.PI * 2;
    const x = 200 + Math.cos(th) * rad;
    const y = 200 + Math.sin(th) * rad;
    const ang = r() * Math.PI * 2;
    const len = 9 + r() * 16;
    const bend = (r() - 0.5) * 10;
    const dx = Math.cos(ang) * len;
    const dy = Math.sin(ang) * len;
    const cx = x + dx / 2 - Math.sin(ang) * bend;
    const cy = y + dy / 2 + Math.cos(ang) * bend;
    out.push({
      d: `M${x.toFixed(1)} ${y.toFixed(1)} Q${cx.toFixed(1)} ${cy.toFixed(1)} ${(x + dx).toFixed(1)} ${(y + dy).toFixed(1)}`,
      tone: Math.floor(r() * 4),
      w: 3 + r() * 1.6,
    });
  }
  return out;
}

function blob(cx: number, cy: number, base: number, seed: number, wobble: number): string {
  const r = rng(seed);
  const phases = [r() * 6, r() * 6, r() * 6];
  const pts: Pt[] = [];
  for (let i = 0; i < 48; i++) {
    const th = (i / 48) * Math.PI * 2;
    const rr =
      base +
      Math.sin(th * 3 + phases[0]) * wobble +
      Math.sin(th * 5 + phases[1]) * wobble * 0.6 +
      Math.sin(th * 9 + phases[2]) * wobble * 0.3;
    pts.push([cx + Math.cos(th) * rr, cy + Math.sin(th) * rr]);
  }
  return `M${pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" L")} Z`;
}

const SHREDS = makeShreds(190, 7);
const POOLS = [
  blob(200, 204, 108, 3, 16),
  blob(150, 150, 22, 11, 6),
  blob(262, 270, 18, 19, 5),
];
const GLOSS = makeShreds(26, 41);

const TONES = {
  wet: ["#e98a3f", "#f2a35a", "#d8702c", "#f6b878"],
  ready: ["#c85a1e", "#b24914", "#d8692a", "#e07a35"],
};

export function PanIllustration({ state, progress, className, title }: Props) {
  const uid = useId().replace(/:/g, "");
  const p = Math.max(0, Math.min(100, progress)) / 100;
  const cut = p * TRAIL_LEN;
  // When too wet, milk rushes back in behind the spatula.
  const refill = state === "wet" ? Math.max(0, (p - 0.3) / 0.7) * TRAIL_LEN : 0;
  const tip = pointAt(Math.max(0.01, p));
  const tones = TONES[state];
  const shreds = useMemo(() => SHREDS, []);
  const label =
    title ??
    (state === "wet"
      ? "Illustration: carrots sitting in a pool of milk. The spatula trail fills back with milk."
      : "Illustration: thick, glossy carrots. The spatula leaves a clear strip of pan showing.");

  return (
    <svg
      className={className}
      viewBox="0 0 400 400"
      role="img"
      aria-labelledby={`${uid}-t`}
      data-state={state}
    >
      <title id={`${uid}-t`}>{label}</title>
      <defs>
        <radialGradient id={`${uid}-iron`} cx="45%" cy="40%" r="65%">
          <stop offset="0%" stopColor="#5c514b" />
          <stop offset="70%" stopColor="#38302c" />
          <stop offset="100%" stopColor="#241e1b" />
        </radialGradient>
        <radialGradient id={`${uid}-base`} cx="50%" cy="45%" r="55%">
          <stop offset="0%" stopColor="#7b6d63" />
          <stop offset="100%" stopColor="#51463f" />
        </radialGradient>
        <radialGradient id={`${uid}-milk`} cx="45%" cy="40%" r="60%">
          <stop offset="0%" stopColor="#fbf4e6" />
          <stop offset="100%" stopColor="#ecdcbf" />
        </radialGradient>
        <clipPath id={`${uid}-inside`}>
          <circle cx="200" cy="200" r="150" />
        </clipPath>
        <mask id={`${uid}-trail`} maskUnits="userSpaceOnUse" x="0" y="0" width="400" height="400">
          <rect width="400" height="400" fill="#fff" />
          <path
            d={TRAIL_D}
            fill="none"
            stroke="#000"
            strokeWidth="24"
            strokeLinecap="round"
            strokeDasharray={`${cut} ${TRAIL_LEN + 40}`}
          />
        </mask>
      </defs>

      {/* Handles and body of the kadhai */}
      <g fill="none" stroke="#2d2623" strokeWidth="12" strokeLinecap="round">
        <path d="M22 182 q-14 18 0 36" />
        <path d="M378 182 q14 18 0 36" />
      </g>
      <circle cx="200" cy="200" r="182" fill="#2a2320" />
      <circle cx="200" cy="200" r="172" fill={`url(#${uid}-iron)`} />
      <circle cx="200" cy="200" r="171" fill="none" stroke="#7a6d65" strokeOpacity=".35" strokeWidth="2" />

      <g clipPath={`url(#${uid}-inside)`}>
        {/* Bare pan, visible only where the spatula clears a path */}
        <circle cx="200" cy="200" r="150" fill={`url(#${uid}-base)`} />
        <path d={TRAIL_D} fill="none" stroke="#8f8178" strokeOpacity=".35" strokeWidth="6" strokeLinecap="round" />

        <g mask={`url(#${uid}-trail)`}>
          <path d={blob(200, 200, 140, 5, 6)} fill={state === "wet" ? "#e6873f" : "#c15a20"} className="pan-fade" />
          <g className="pan-fade" style={{ opacity: state === "wet" ? 1 : 0 }}>
            {POOLS.map((d, i) => (
              <path key={i} d={d} fill={`url(#${uid}-milk)`} opacity={i === 0 ? 0.62 : 0.85} />
            ))}
          </g>
          <g fill="none" strokeLinecap="round">
            {shreds.map((s, i) => (
              <path key={i} d={s.d} stroke={tones[s.tone]} strokeWidth={s.w} className="pan-fade" />
            ))}
          </g>
          {/* Ghee gloss on the ready mixture */}
          <g
            fill="none"
            stroke="#fff4d8"
            strokeLinecap="round"
            strokeWidth="1.6"
            className="pan-fade"
            style={{ opacity: state === "ready" ? 0.55 : 0 }}
          >
            {GLOSS.map((s, i) => (
              <path key={i} d={s.d} />
            ))}
          </g>
        </g>

        {/* Raised edges along the cut, only meaningful when thick */}
        <g mask={`url(#${uid}-trail)`} style={{ opacity: state === "ready" ? 1 : 0.25 }} className="pan-fade">
          <path
            d={TRAIL_D}
            fill="none"
            stroke="#9c3f12"
            strokeWidth="32"
            strokeLinecap="round"
            strokeDasharray={`${cut} ${TRAIL_LEN + 40}`}
            opacity=".55"
          />
        </g>

        {/* Milk flowing back into the trail */}
        {state === "wet" && refill > 0 && (
          <path
            d={TRAIL_D}
            fill="none"
            stroke="#f1e5cf"
            strokeWidth="25"
            strokeLinecap="round"
            strokeDasharray={`${refill} ${TRAIL_LEN + 40}`}
            opacity=".92"
          />
        )}
      </g>

      {/* Wooden spatula, blade at the end of the trail */}
      <g
        transform={`translate(${tip.p[0].toFixed(1)} ${tip.p[1].toFixed(1)}) rotate(${(tip.angle + 140).toFixed(1)})`}
        style={{ opacity: p > 0 ? 1 : 0.95 }}
      >
        <rect x="-4" y="-150" width="8" height="140" rx="4" fill="#a9773f" />
        <rect x="-3" y="-150" width="2" height="138" rx="1" fill="#c99a5f" opacity=".7" />
        <path d="M-15 -16 h30 v12 a6 6 0 0 1 -6 6 h-18 a6 6 0 0 1 -6 -6 z" fill="#b8854b" stroke="#7d5428" strokeWidth="1.5" />
      </g>
    </svg>
  );
}
