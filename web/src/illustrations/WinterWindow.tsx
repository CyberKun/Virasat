/**
 * Decorative winter kitchen pieces for the landing page. All original SVG,
 * hidden from assistive technology. Replace freely with real photography.
 */
import { useId } from "react";

interface Props {
  className?: string;
}

/** A frosted kitchen window with soft blue morning light and a bare branch outside. */
export function WinterWindow({ className }: Props) {
  const uid = useId().replace(/:/g, "");
  return (
    <svg className={className} viewBox="0 0 320 240" aria-hidden="true" focusable="false" preserveAspectRatio="xMidYMid meet">
      <defs>
        <linearGradient id={`${uid}-sky`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#c9dbe3" />
          <stop offset="0.6" stopColor="#dce9ef" />
          <stop offset="1" stopColor="#eef4f5" />
        </linearGradient>
        <radialGradient id={`${uid}-frost`} cx="50%" cy="50%" r="72%">
          <stop offset="0.55" stopColor="#ffffff" stopOpacity="0" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0.85" />
        </radialGradient>
        <linearGradient id={`${uid}-wood`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#7d5134" />
          <stop offset="1" stopColor="#5c3a25" />
        </linearGradient>
      </defs>

      {/* Frame */}
      <rect x="6" y="6" width="308" height="228" rx="4" fill={`url(#${uid}-wood)`} />
      <rect x="20" y="20" width="280" height="200" fill={`url(#${uid}-sky)`} />

      {/* Outside: a pale sun behind haze, a distant roofline and a bare branch */}
      <circle cx="226" cy="70" r="22" fill="#fbf3df" opacity="0.8" />
      <path d="M20 168 h60 v-18 l18 -12 l18 12 v18 h44 v-26 h40 v26 h100 v52 H20z" fill="#b5c7cf" opacity="0.7" />
      <g fill="none" stroke="#6f7f86" strokeLinecap="round" opacity="0.55">
        <path d="M20 60 C70 66 110 82 150 112" strokeWidth="3" />
        <path d="M74 68 C84 52 96 46 112 42" strokeWidth="2" />
        <path d="M112 90 C122 76 136 70 150 70" strokeWidth="1.6" />
        <path d="M58 64 C52 52 50 44 52 34" strokeWidth="1.6" />
      </g>

      {/* Frost gathering at the edges of each pane */}
      <rect x="20" y="20" width="138" height="98" fill={`url(#${uid}-frost)`} />
      <rect x="162" y="20" width="138" height="98" fill={`url(#${uid}-frost)`} />
      <rect x="20" y="122" width="138" height="98" fill={`url(#${uid}-frost)`} />
      <rect x="162" y="122" width="138" height="98" fill={`url(#${uid}-frost)`} />
      <g fill="#ffffff" opacity="0.7">
        <circle cx="34" cy="206" r="1.6" />
        <circle cx="44" cy="210" r="1" />
        <circle cx="286" cy="34" r="1.4" />
        <circle cx="276" cy="30" r="0.9" />
        <circle cx="290" cy="206" r="1.2" />
      </g>

      {/* Muntins */}
      <rect x="156" y="20" width="8" height="200" fill="#6a442c" />
      <rect x="20" y="116" width="280" height="8" fill="#6a442c" />
      {/* Sill */}
      <rect x="0" y="226" width="320" height="14" rx="2" fill="#5c3a25" />
      <rect x="0" y="226" width="320" height="3" fill="#a66b42" opacity="0.8" />
    </svg>
  );
}

/** Three soft wisps of steam. Animated only by CSS, which honours reduced motion. */
export function SteamWisps({ className }: Props) {
  return (
    <svg className={className} viewBox="0 0 120 90" aria-hidden="true" focusable="false">
      <g fill="none" stroke="#ffffff" strokeLinecap="round" strokeWidth="5">
        <path className="wl-wisp wl-wisp--1" d="M30 86 C18 70 42 58 30 42 C20 30 34 20 30 8" />
        <path className="wl-wisp wl-wisp--2" d="M60 86 C48 68 72 56 60 38 C50 26 66 16 60 4" />
        <path className="wl-wisp wl-wisp--3" d="M90 86 C78 72 100 60 90 46 C82 34 94 26 90 14" />
      </g>
    </svg>
  );
}
