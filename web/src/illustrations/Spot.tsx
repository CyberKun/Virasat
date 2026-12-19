/**
 * Small original spot illustrations. Decorative unless a title is given.
 * Each can be replaced with authentic photography without changing callers.
 */
interface SpotProps {
  className?: string;
}

/** A steel spoon with a small heap of sugar: "Bas itni si cheeni." */
export function SpoonSpot({ className }: SpotProps) {
  return (
    <svg className={className} viewBox="0 0 240 160" aria-hidden="true">
      <ellipse cx="96" cy="96" rx="64" ry="40" fill="#cfc6b8" />
      <ellipse cx="96" cy="92" rx="58" ry="34" fill="#e9e3d8" />
      <ellipse cx="90" cy="84" rx="30" ry="10" fill="#fff" opacity=".6" />
      <path d="M150 104 C178 112 200 118 232 140" stroke="#bdb3a4" strokeWidth="14" strokeLinecap="round" fill="none" />
      <path d="M150 100 C178 108 200 114 230 134" stroke="#ddd5c8" strokeWidth="5" strokeLinecap="round" fill="none" />
      <path d="M58 92 q38 -42 78 0 q-38 14 -78 0z" fill="#fffaf0" stroke="#e8dcc6" />
      {[...Array(14)].map((_, i) => (
        <rect key={i} x={66 + ((i * 37) % 62)} y={78 + ((i * 13) % 14)} width="3" height="3" fill="#efe2c8" transform={`rotate(${i * 25} ${67 + ((i * 37) % 62)} ${79 + ((i * 13) % 14)})`} />
      ))}
      <g fill="none" stroke="#a8481f" strokeWidth="2.5" strokeLinecap="round" strokeDasharray="2 7">
        <path d="M30 40 q66 -40 132 0" />
      </g>
      <text x="96" y="30" textAnchor="middle" fontFamily="Fraunces Variable, Georgia, serif" fontSize="22" fill="#a8481f" fontStyle="italic">
        ?
      </text>
    </svg>
  );
}

/** A phone held over a pan: the photo checkpoint. */
export function PhoneSpot({ className }: SpotProps) {
  return (
    <svg className={className} viewBox="0 0 240 200" aria-hidden="true">
      <ellipse cx="120" cy="164" rx="100" ry="26" fill="#2d2623" />
      <ellipse cx="120" cy="158" rx="88" ry="20" fill="#c85a1e" />
      <path d="M60 156 q30 -8 60 0 t60 0" stroke="#e07a35" strokeWidth="4" fill="none" strokeLinecap="round" />
      <rect x="70" y="10" width="100" height="150" rx="16" fill="#201a17" />
      <rect x="77" y="22" width="86" height="118" rx="6" fill="#f7f0e3" />
      <circle cx="120" cy="80" r="34" fill="#38302c" />
      <circle cx="120" cy="80" r="27" fill="#c85a1e" />
      <path d="M98 84 C110 74 128 90 142 78" stroke="#5c514b" strokeWidth="7" strokeLinecap="round" fill="none" />
      <g stroke="#25472f" strokeWidth="2.5" fill="none" strokeLinecap="round">
        <path d="M84 34 h10 M84 34 v10" />
        <path d="M156 34 h-10 M156 34 v10" />
        <path d="M84 128 h10 M84 128 v-10" />
        <path d="M156 128 h-10 M156 128 v-10" />
      </g>
      <circle cx="120" cy="150" r="5" fill="#f7f0e3" />
    </svg>
  );
}

/** A grandmother's hands over a pan, being filmed: the original recording. */
export function RecordSpot({ className }: SpotProps) {
  return (
    <svg className={className} viewBox="0 0 240 200" aria-hidden="true">
      <ellipse cx="120" cy="150" rx="96" ry="34" fill="#2d2623" />
      <ellipse cx="120" cy="144" rx="84" ry="26" fill="#d8702c" />
      <g stroke="#f2a35a" strokeWidth="4" strokeLinecap="round" fill="none">
        <path d="M70 140 q8 -6 16 0" />
        <path d="M100 150 q8 -6 16 0" />
        <path d="M140 138 q8 -6 16 0" />
        <path d="M160 152 q8 -6 16 0" />
      </g>
      <path d="M30 40 C70 60 96 96 116 136" stroke="#a9773f" strokeWidth="9" strokeLinecap="round" fill="none" />
      <path d="M8 26 c18 -8 36 4 40 18 c4 14 -12 22 -26 18 c-14 -4 -26 -28 -14 -36z" fill="#8a5a3c" />
      <path d="M14 30 c10 -2 18 2 22 8" stroke="#e0a43a" strokeWidth="5" strokeLinecap="round" fill="none" />
      <g transform="translate(176 30)">
        <rect x="0" y="0" width="46" height="30" rx="6" fill="#25472f" />
        <circle cx="23" cy="15" r="9" fill="#f7f0e3" />
        <circle cx="23" cy="15" r="4" fill="#b4532a" />
        <circle cx="40" cy="7" r="2.5" fill="#e0a43a" />
      </g>
      <g stroke="#e0a43a" strokeWidth="2" strokeLinecap="round" strokeDasharray="3 6" fill="none">
        <path d="M176 50 L130 120" />
        <path d="M200 62 L170 126" />
      </g>
    </svg>
  );
}

export function SpeechIcon({ className }: SpotProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 5h16v10H9l-5 4z" />
      <path d="M8 9h8M8 12h5" />
    </svg>
  );
}

export function EyeIcon({ className }: SpotProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" />
      <circle cx="12" cy="12" r="3" />
    </svg>
  );
}

export function CameraIcon({ className }: SpotProps) {
  return (
    <svg className={className} viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
      <path d="M3 8h4l2-3h6l2 3h4v11H3z" />
      <circle cx="12" cy="13" r="3.5" />
    </svg>
  );
}

export function Flourish({ className }: SpotProps) {
  return (
    <svg className={className} viewBox="0 0 160 16" aria-hidden="true">
      <path d="M0 8 H62" stroke="currentColor" strokeWidth="1.2" />
      <path d="M98 8 H160" stroke="currentColor" strokeWidth="1.2" />
      <circle cx="80" cy="8" r="3.5" fill="currentColor" />
      <circle cx="70" cy="8" r="1.6" fill="currentColor" />
      <circle cx="90" cy="8" r="1.6" fill="currentColor" />
    </svg>
  );
}
