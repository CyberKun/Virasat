/**
 * Original decorative SVGs for the upload page. Hidden from assistive tech;
 * all meaning is carried by the surrounding text. Colours come from CSS
 * variables so the art follows the shared palette.
 */

/** Empty state: a video frame above a brass kadhai with rising steam and a small frost star. */
export function UploadArt({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 200 150" width="200" height="150" aria-hidden="true" focusable="false">
      {/* frosted window light */}
      <circle cx="100" cy="72" r="66" fill="var(--frost, #e7eff0)" />
      {/* small frost star, top right */}
      <g className="uart-frost" stroke="var(--winter-ink, #365862)" strokeWidth="1.6" strokeLinecap="round">
        <path d="M164 26v16M156 34h16M158.5 28.5l11 11M169.5 28.5l-11 11" />
      </g>
      {/* video frame */}
      <rect x="62" y="16" width="76" height="50" rx="8" fill="#fff" stroke="var(--forest, #183d32)" strokeWidth="2.5" />
      <path d="M93 31v20l17-10z" fill="var(--terracotta, #a4421e)" />
      <path d="M70 58h60" stroke="var(--line, #dedcd3)" strokeWidth="2" strokeLinecap="round" />
      <path d="M70 58h22" stroke="var(--forest, #183d32)" strokeWidth="2" strokeLinecap="round" />
      {/* steam */}
      <g className="uart-steam" fill="none" stroke="var(--winter-ink, #365862)" strokeWidth="2" strokeLinecap="round" opacity=".55">
        <path d="M84 98c-5-6 5-9 0-15" />
        <path d="M100 96c-5-6 5-9 0-15" />
        <path d="M116 98c-5-6 5-9 0-15" />
      </g>
      {/* kadhai with handles */}
      <path d="M44 104h112c0 20-24 32-56 32s-56-12-56-32z" fill="var(--saffron, #e5a747)" stroke="var(--forest, #183d32)"
        strokeWidth="2.5" strokeLinejoin="round" />
      <path d="M56 112c12 8 76 8 88 0" fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" opacity=".5" />
      <path d="M30 104c0-8 14-8 14 0M156 104c0-8 14-8 14 0" fill="none" stroke="var(--forest, #183d32)" strokeWidth="2.5" strokeLinecap="round" />
      {/* woven cloth under the pan */}
      <path d="M36 142h128" stroke="var(--terracotta, #a4421e)" strokeWidth="3" strokeDasharray="6 4" strokeLinecap="round" />
    </svg>
  );
}

/** Processing: a covered handi whose steam drifts. Static when reduced motion is preferred. */
export function SteamingPot({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 120 110" width="120" height="110" aria-hidden="true" focusable="false">
      <g className="upot-steam" fill="none" stroke="var(--winter-ink, #365862)" strokeWidth="2.4" strokeLinecap="round">
        <path className="upot-wisp upot-wisp--1" d="M46 40c-6-7 6-11 0-18" />
        <path className="upot-wisp upot-wisp--2" d="M60 36c-6-7 6-11 0-18" />
        <path className="upot-wisp upot-wisp--3" d="M74 40c-6-7 6-11 0-18" />
      </g>
      <path d="M30 54h60" stroke="var(--forest, #183d32)" strokeWidth="3" strokeLinecap="round" />
      <path d="M54 48h12" stroke="var(--forest, #183d32)" strokeWidth="4" strokeLinecap="round" />
      <path d="M26 58h68c4 26-12 42-34 42S22 84 26 58z" fill="var(--terracotta, #a4421e)" stroke="var(--forest, #183d32)"
        strokeWidth="2.5" strokeLinejoin="round" />
      <path d="M32 70h56" stroke="var(--saffron, #e5a747)" strokeWidth="3" strokeDasharray="5 3" />
      <path d="M38 104h44" stroke="var(--forest, #183d32)" strokeWidth="2.5" strokeLinecap="round" />
    </svg>
  );
}

/** Small marker for alerts: an exclamation in a ring. */
export function AlertMark({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 32 32" width="32" height="32" aria-hidden="true" focusable="false">
      <circle cx="16" cy="16" r="15" fill="#fff" stroke="currentColor" strokeWidth="2" />
      <path d="M16 8v10" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      <circle cx="16" cy="23.5" r="1.9" fill="currentColor" />
    </svg>
  );
}
