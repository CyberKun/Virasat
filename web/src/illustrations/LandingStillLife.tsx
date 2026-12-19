/**
 * Landing hero: an Indian kitchen on a winter evening. Original SVG.
 *
 * - A frosted window onto a blue winter evening, with gentle snowfall.
 * - Warm indoor light from a brass diya and a coal angithi.
 * - A brass handi with steam rising, heritage utensils on a shelf.
 * - A folded woollen shawl with a boteh (paisley) border.
 * - An open, handwritten family recipe book (scribbles only, no recipe).
 *
 * Decorative and hidden from assistive technology. Motion is CSS-only and
 * switched off by prefers-reduced-motion (see landing.css).
 */
import { useId } from "react";
import type { CSSProperties } from "react";

interface Props {
  className?: string;
}

/** Deterministic pseudo-random numbers so the drawing is stable between renders. */
function rng(seed: number) {
  return () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
}

// Window glass: x 72–288, y 62–288.
const flakeRand = rng(23);
const FLAKES = Array.from({ length: 18 }, () => ({
  x: 78 + flakeRand() * 204,
  y: 80 + flakeRand() * 190,
  r: 1.1 + flakeRand() * 1.6,
  dur: 9 + flakeRand() * 7,
  delay: -flakeRand() * 14,
  drift: (flakeRand() - 0.5) * 16,
}));

/** A boteh (paisley) motif for the shawl border, drawn around the origin. */
const BOTEH = "M0 8 C-7 6 -8 -3 -2 -7 C3 -10 8 -6 6 0 C5 4 2 3 2 0";

/** Handwriting-like scribble lines for the recipe book: no real words. */
function scribble(x: number, y: number, w: number, seed: number) {
  const n = rng(seed);
  let d = `M${x} ${y}`;
  let cx = x;
  while (cx < x + w) {
    const step = 5 + n() * 6;
    const up = (n() - 0.5) * 5;
    d += ` q${(step / 2).toFixed(1)} ${(-3 - n() * 3).toFixed(1)} ${step.toFixed(1)} ${up.toFixed(1)}`;
    cx += step;
    if (n() < 0.16) {
      cx += 5;
      d += ` m5 ${(-up).toFixed(1)}`;
    }
  }
  return d;
}

export function LandingStillLife({ className }: Props) {
  const uid = useId().replace(/:/g, "");
  const id = (name: string) => `${uid}-${name}`;
  const url = (name: string) => `url(#${id(name)})`;

  return (
    <svg className={className} viewBox="0 0 600 600" aria-hidden="true" focusable="false">
      <defs>
        <linearGradient id={id("wall")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#e8dcc6" />
          <stop offset="1" stopColor="#f1e4cb" />
        </linearGradient>
        <radialGradient id={id("glow")} cx="62%" cy="58%" r="62%">
          <stop offset="0" stopColor="#ffd590" stopOpacity="0.75" />
          <stop offset="0.55" stopColor="#f6c27a" stopOpacity="0.22" />
          <stop offset="1" stopColor="#f6c27a" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={id("sky")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1f3442" />
          <stop offset="0.55" stopColor="#365862" />
          <stop offset="1" stopColor="#6f8f97" />
        </linearGradient>
        {/* Frost creeps up from the bottom of each pane and lightly along its top. */}
        <linearGradient id={id("frost")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#e7eff0" stopOpacity="0.28" />
          <stop offset="0.18" stopColor="#e7eff0" stopOpacity="0" />
          <stop offset="0.72" stopColor="#e7eff0" stopOpacity="0" />
          <stop offset="1" stopColor="#e7eff0" stopOpacity="0.6" />
        </linearGradient>
        <radialGradient id={id("moon")} cx="50%" cy="50%" r="50%">
          <stop offset="0" stopColor="#fbf4dd" />
          <stop offset="0.45" stopColor="#fbf4dd" stopOpacity="0.5" />
          <stop offset="1" stopColor="#fbf4dd" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={id("wood")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#9a6a43" />
          <stop offset="1" stopColor="#6e4730" />
        </linearGradient>
        <linearGradient id={id("brass")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#e7bf6a" />
          <stop offset="0.5" stopColor="#c39041" />
          <stop offset="1" stopColor="#8a5f24" />
        </linearGradient>
        <linearGradient id={id("copper")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#d98a5a" />
          <stop offset="1" stopColor="#94502c" />
        </linearGradient>
        <linearGradient id={id("steel")} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#eef0ee" />
          <stop offset="1" stopColor="#a8ada8" />
        </linearGradient>
        <radialGradient id={id("coal")} cx="50%" cy="40%" r="60%">
          <stop offset="0" stopColor="#ffcf6b" />
          <stop offset="0.6" stopColor="#e2702d" />
          <stop offset="1" stopColor="#8f2f17" />
        </radialGradient>
        {/* Woollen twill: fine diagonal threads over the shawl colour. */}
        <pattern id={id("twill")} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
          <rect width="6" height="6" fill="#8e2f2a" />
          <path d="M0 1.5h6M0 4.5h6" stroke="#a53a31" strokeWidth="1.3" />
        </pattern>
        <clipPath id={id("glass")}>
          <rect x="72" y="62" width="216" height="226" />
        </clipPath>
      </defs>

      {/* ---------- Room ---------- */}
      <rect width="600" height="600" rx="20" fill={url("wall")} />
      <rect width="600" height="600" rx="20" fill={url("glow")} />

      {/* ---------- Window onto a winter evening ---------- */}
      <rect x="56" y="46" width="248" height="258" rx="4" fill="#5e3d29" />
      <g clipPath={url("glass")}>
        <rect x="72" y="62" width="216" height="226" fill={url("sky")} />
        <circle cx="236" cy="104" r="34" fill={url("moon")} />
        <circle cx="236" cy="104" r="11" fill="#f6efd9" />
        {/* Bare branch */}
        <g fill="none" stroke="#132430" strokeLinecap="round" opacity="0.8">
          <path d="M72 118 C112 124 140 140 168 170" strokeWidth="3" />
          <path d="M110 126 C118 110 128 102 142 98" strokeWidth="1.8" />
          <path d="M140 146 C152 134 164 130 176 132" strokeWidth="1.5" />
        </g>
        {/* Rooftops with a few lit windows, snow along the edges */}
        <path d="M72 288 V232 h38 l20 -16 l20 16 v-8 h34 v-22 h46 v30 l22 -14 l22 14 v-6 h14 v54z" fill="#15252f" />
        <path d="M72 232 h38 l20 -16 l20 16 M150 224 h34 M184 202 h46 M230 232 l22 -14 l22 14" stroke="#e7eff0" strokeWidth="3" fill="none" strokeLinejoin="round" opacity="0.85" />
        <g fill="#f2b85a">
          <rect x="88" y="246" width="7" height="9" rx="1" />
          <rect x="196" y="216" width="7" height="9" rx="1" />
          <rect x="212" y="242" width="7" height="9" rx="1" opacity="0.7" />
          <rect x="248" y="248" width="7" height="9" rx="1" />
        </g>
        {/* Snowfall: each flake drifts down and fades; static when motion is reduced. */}
        <g fill="#ffffff">
          {FLAKES.map((f, i) => (
            <circle
              key={i}
              className="lp-flake"
              cx={f.x.toFixed(1)}
              cy={f.y.toFixed(1)}
              r={f.r.toFixed(1)}
              style={
                {
                  "--lp-dur": `${f.dur.toFixed(1)}s`,
                  "--lp-delay": `${f.delay.toFixed(1)}s`,
                  "--lp-drift": `${f.drift.toFixed(1)}px`,
                } as CSSProperties
              }
            />
          ))}
        </g>
        {/* Frost gathering at the edges of each pane */}
        <rect x="72" y="62" width="106" height="111" fill={url("frost")} />
        <rect x="182" y="62" width="106" height="111" fill={url("frost")} />
        <rect x="72" y="177" width="106" height="111" fill={url("frost")} />
        <rect x="182" y="177" width="106" height="111" fill={url("frost")} />
      </g>
      <rect x="176" y="62" width="8" height="226" fill="#5e3d29" />
      <rect x="72" y="171" width="216" height="8" fill="#5e3d29" />
      {/* Sill */}
      <rect x="44" y="300" width="272" height="14" rx="3" fill="#7d5236" />
      <rect x="44" y="300" width="272" height="3" fill="#b07a4c" />

      {/* Brass diya on the sill */}
      <g transform="translate(104 300) scale(1.35)">
        <ellipse cx="20" cy="-18" rx="9" ry="13" fill="#ffd58a" opacity="0.35" />
        <path d="M-16 -6 C-12 2 12 2 16 -6 C10 -10 -10 -10 -16 -6z" fill={url("brass")} />
        <path d="M14 -7 l7 -3 -4 5z" fill="#a8762f" />
        <path className="lp-flame" d="M19 -11 C15 -16 17 -24 20 -28 C23 -24 25 -16 21 -11z" fill="#ffb347" />
        <path className="lp-flame" d="M19.8 -12 C18.5 -15 19 -19 20.2 -21 C21.4 -19 21.8 -15 20.6 -12z" fill="#fff1c2" />
      </g>

      {/* ---------- Shelf with heritage utensils ---------- */}
      <rect x="352" y="142" width="214" height="10" rx="2" fill="#7d5236" />
      <path d="M370 152 v18 h10 M546 152 v18 h-10" stroke="#5e3d29" strokeWidth="4" fill="none" />
      {/* Brass lota */}
      <g transform="translate(392 142)">
        <ellipse cx="0" cy="-20" rx="20" ry="18" fill={url("brass")} />
        <rect x="-7" y="-46" width="14" height="12" fill="#b9873a" />
        <ellipse cx="0" cy="-46" rx="11" ry="3.5" fill="#d9ad59" />
        <path d="M-12 -28 C-6 -32 4 -32 10 -27" stroke="#f3d48e" strokeWidth="2" fill="none" opacity="0.8" />
      </g>
      {/* Copper pateela */}
      <g transform="translate(456 142)">
        <path d="M-26 -34 h52 l-4 32 a6 6 0 0 1 -6 2 h-32 a6 6 0 0 1 -6 -2z" fill={url("copper")} />
        <ellipse cx="0" cy="-34" rx="27" ry="5" fill="#b4693d" />
        <path d="M-20 -24 h40" stroke="#e7a67a" strokeWidth="1.5" opacity="0.7" />
      </g>
      {/* Stacked steel katoris */}
      <g transform="translate(522 142)">
        {[0, 1, 2].map((k) => (
          <path key={k} d={`M-20 ${-8 - k * 8} q20 14 40 0 z`} fill={url("steel")} stroke="#9aa09a" strokeWidth="0.8" />
        ))}
      </g>
      {/* Hanging ladle and karchi */}
      <g stroke="#5e3d29" strokeWidth="2" fill="none">
        <path d="M410 152 v8" />
        <path d="M444 152 v8" />
      </g>
      <g transform="translate(410 160)">
        <rect x="-2.5" y="0" width="5" height="64" rx="2.5" fill={url("brass")} />
        <ellipse cx="0" cy="72" rx="12" ry="9" fill={url("brass")} />
      </g>
      <g transform="translate(444 160)">
        <rect x="-2.5" y="0" width="5" height="58" rx="2.5" fill={url("steel")} />
        <path d="M-10 58 h20 v12 a4 4 0 0 1 -4 4 h-12 a4 4 0 0 1 -4 -4z" fill={url("steel")} />
      </g>

      {/* ---------- Counter ---------- */}
      <rect x="0" y="388" width="600" height="212" fill={url("wood")} />
      <rect x="0" y="388" width="600" height="6" fill="#b8865a" />
      <g stroke="#5a3a26" strokeOpacity="0.25" strokeWidth="1.2" fill="none">
        <path d="M0 430 C150 424 300 436 600 428" />
        <path d="M0 488 C180 482 380 494 600 486" />
        <path d="M0 548 C120 544 420 554 600 546" />
      </g>

      {/* Angithi (coal stove) with its warm glow */}
      <g transform="translate(330 470)">
        <ellipse cx="0" cy="40" rx="96" ry="14" fill="#3a2418" opacity="0.35" />
        <path d="M-62 -6 h124 l-12 46 h-100z" fill="#3b2a22" />
        <rect x="-62" y="-12" width="124" height="10" rx="3" fill="#4d382d" />
        <g fill={url("coal")}>
          <rect x="-40" y="8" width="16" height="10" rx="3" />
          <rect x="-8" y="8" width="16" height="10" rx="3" />
          <rect x="24" y="8" width="16" height="10" rx="3" />
        </g>
        <ellipse cx="0" cy="-12" rx="70" ry="10" fill="#ff9a45" opacity="0.35" />
      </g>

      {/* Brass handi on the angithi */}
      <g transform="translate(330 400)">
        <ellipse cx="0" cy="22" rx="86" ry="62" fill={url("brass")} />
        <path d="M-58 -26 C-30 -36 30 -36 58 -26 L66 -6 C30 4 -30 4 -66 -6z" fill="#a8772f" />
        <ellipse cx="0" cy="-28" rx="58" ry="12" fill="#3b2a22" />
        <ellipse cx="0" cy="-26" rx="50" ry="8" fill="#d4874a" />
        <path d="M-60 6 C-30 18 30 18 60 6" stroke="#f3d48e" strokeWidth="2.5" fill="none" opacity="0.6" />
        <path d="M-70 30 C-62 54 -40 70 -12 76" stroke="#f3d48e" strokeWidth="3" fill="none" opacity="0.35" />
        {/* Wooden spoon resting in the handi */}
        <rect x="18" y="-92" width="9" height="78" rx="4.5" fill="#9d6a3a" transform="rotate(24 22 -50)" />
      </g>

      {/* Steam rising from the handi */}
      <g fill="none" stroke="#ffffff" strokeLinecap="round" strokeWidth="6">
        <path className="lp-steam lp-steam--1" d="M300 358 C288 336 312 318 300 294 C292 278 304 264 300 248" />
        <path className="lp-steam lp-steam--2" d="M332 352 C320 328 346 310 334 284 C326 268 340 254 334 234" />
        <path className="lp-steam lp-steam--3" d="M362 360 C352 340 372 324 362 302 C356 290 366 278 362 266" />
      </g>

      {/* ---------- Woollen shawl, folded over the counter edge ---------- */}
      <g>
        <path d="M0 404 C40 396 120 398 186 410 L196 600 H0z" fill={url("twill")} />
        {/* Fold shading */}
        <path d="M60 404 C70 470 64 540 72 600" stroke="#6e2420" strokeWidth="10" opacity="0.35" fill="none" />
        <path d="M130 404 C138 480 132 540 142 600" stroke="#6e2420" strokeWidth="8" opacity="0.3" fill="none" />
        {/* Border band with boteh motifs */}
        <path d="M150 408 C162 410 176 412 186 412 L196 600 H156z" fill="#e5a747" />
        <path d="M158 408 L166 600" stroke="#183d32" strokeWidth="3" />
        <path d="M182 412 L190 600" stroke="#183d32" strokeWidth="3" />
        {[440, 480, 520, 560].map((y, k) => (
          <path
            key={y}
            d={BOTEH}
            fill="none"
            stroke="#8e2f2a"
            strokeWidth="2"
            transform={`translate(${173 + k * 1.6} ${y}) scale(1.1)`}
          />
        ))}
        {/* Fringe */}
        <g stroke="#8e2f2a" strokeWidth="1.6" strokeLinecap="round">
          {Array.from({ length: 12 }, (_, k) => (
            <path key={k} d={`M${156 + k * 3.4} 596 l1 -8`} />
          ))}
        </g>
      </g>

      {/* ---------- Handwritten family recipe book ---------- */}
      <g transform="translate(408 470) rotate(-6)">
        <path d="M-4 4 h184 v96 h-184z" fill="#5c2a24" />
        <path d="M0 0 h86 c4 0 4 92 0 94 h-86z" fill="#f6edd8" />
        <path d="M90 0 h86 v94 h-86 c-4 -2 -4 -94 0 -94z" fill="#fbf3e2" />
        <path d="M86 0 v94" stroke="#d7c6a2" strokeWidth="2" />
        <g stroke="#e1d2b2" strokeWidth="0.8">
          {[18, 30, 42, 54, 66, 78].map((y) => (
            <path key={y} d={`M8 ${y} h72 M98 ${y} h70`} />
          ))}
        </g>
        <g fill="none" stroke="#2f3d66" strokeWidth="1.2" strokeLinecap="round" opacity="0.8">
          <path d={scribble(10, 16, 52, 3)} strokeWidth="1.6" />
          <path d={scribble(10, 28, 66, 5)} />
          <path d={scribble(10, 40, 60, 7)} />
          <path d={scribble(10, 52, 64, 9)} />
          <path d={scribble(10, 64, 40, 11)} />
          <path d={scribble(100, 28, 62, 13)} />
          <path d={scribble(100, 40, 54, 17)} />
          <path d={scribble(100, 52, 64, 19)} />
        </g>
        {/* A small sketch of a chilli on the right page */}
        <path d="M118 74 C128 66 142 66 152 72" stroke="#a4421e" strokeWidth="3" fill="none" strokeLinecap="round" />
        <path d="M152 72 l5 -3" stroke="#3f7a35" strokeWidth="2" strokeLinecap="round" />
        {/* Ribbon bookmark */}
        <path d="M128 0 v104 l-5 -6 -5 6 v-104z" fill="#a4421e" />
      </g>

    </svg>
  );
}
