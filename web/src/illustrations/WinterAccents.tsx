/**
 * Small winter-kitchen accents for the landing page. Original SVG,
 * decorative and hidden from assistive technology.
 */

interface Props {
  className?: string;
}

/** A brass diya with a softly flickering flame (CSS: .lp-flame). */
export function Diya({ className }: Props) {
  return (
    <svg className={className} viewBox="0 0 80 64" aria-hidden="true" focusable="false">
      <ellipse cx="67" cy="26" rx="9" ry="15" fill="#ffd58a" opacity="0.3" />
      <path d="M8 44 C14 58 58 58 64 44 C52 38 20 38 8 44z" fill="#c39041" />
      <path d="M12 44 C24 40 48 40 60 44" stroke="#f3d48e" strokeWidth="2" fill="none" />
      <path d="M58 42 l12 -5 -6 9z" fill="#a8762f" />
      <path className="lp-flame" d="M66 37 C60 29 63 17 67 10 C71 17 74 29 68 37z" fill="#ffb347" />
      <path className="lp-flame" d="M67 35 C65 30 66 24 67.5 20 C69 24 70 30 68 35z" fill="#fff1c2" />
    </svg>
  );
}

/** A steel katori with a measuring spoon: "how much is thoda sa?". */
export function KatoriSpoon({ className }: Props) {
  return (
    <svg className={className} viewBox="0 0 160 110" aria-hidden="true" focusable="false">
      <ellipse cx="62" cy="92" rx="54" ry="10" fill="#183d32" opacity="0.08" />
      <path d="M12 50 C14 86 110 86 112 50z" fill="#c9cdc8" />
      <ellipse cx="62" cy="50" rx="50" ry="12" fill="#eef0ee" stroke="#a8ada8" />
      <ellipse cx="62" cy="52" rx="40" ry="8" fill="#e5a747" />
      <g fill="#c7862a" opacity="0.7">
        <circle cx="50" cy="51" r="1.6" />
        <circle cx="66" cy="54" r="1.4" />
        <circle cx="78" cy="50" r="1.6" />
      </g>
      <g transform="translate(118 30) rotate(30)">
        <rect x="-3" y="-34" width="6" height="40" rx="3" fill="#a66b42" />
        <ellipse cx="0" cy="12" rx="11" ry="8" fill="#a66b42" />
        <ellipse cx="0" cy="11" rx="7" ry="5" fill="#c98a5d" />
      </g>
      {/* The question, drawn as a hand-lettered mark */}
      <path d="M134 74 c0 -8 12 -8 12 0 c0 5 -6 5 -6 10" stroke="#a4421e" strokeWidth="2.4" fill="none" strokeLinecap="round" />
      <circle cx="140" cy="91" r="1.8" fill="#a4421e" />
    </svg>
  );
}

/** The corner of a folded woollen shawl with a boteh border, for section edges. */
export function ShawlCorner({ className }: Props) {
  return (
    <svg className={className} viewBox="0 0 120 120" aria-hidden="true" focusable="false">
      <defs>
        <pattern id="lp-shawl-twill" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(35)">
          <rect width="6" height="6" fill="#8e2f2a" />
          <path d="M0 1.5h6M0 4.5h6" stroke="#a53a31" strokeWidth="1.3" />
        </pattern>
      </defs>
      <path d="M0 0 H120 L0 120z" fill="url(#lp-shawl-twill)" />
      <path d="M0 78 L78 0 H100 L0 100z" fill="#e5a747" />
      <path d="M0 82 L82 0 M0 96 L96 0" stroke="#183d32" strokeWidth="2" />
      {[18, 38, 58].map((t) => (
        <path
          key={t}
          d="M0 8 C-7 6 -8 -3 -2 -7 C3 -10 8 -6 6 0 C5 4 2 3 2 0"
          fill="none"
          stroke="#8e2f2a"
          strokeWidth="1.8"
          transform={`translate(${t} ${89 - t}) rotate(-45)`}
        />
      ))}
      <g stroke="#8e2f2a" strokeWidth="1.5" strokeLinecap="round">
        {Array.from({ length: 9 }, (_, k) => (
          <path key={k} d={`M${4 + k * 11} ${116 - k * 11} l5 5`} />
        ))}
      </g>
    </svg>
  );
}
