type Props = { size?: number; withWordmark?: boolean; className?: string };

/** OnEye logo: an eye inside a social-post frame, with a question mark in the pupil. */
export function Logo({ size = 48, withWordmark = false, className }: Props) {
  return (
    <span className={`inline-flex items-center gap-3 ${className ?? ""}`}>
      <svg
        width={size}
        height={size}
        viewBox="0 0 512 512"
        role="img"
        aria-label="OnEye logo"
        xmlns="http://www.w3.org/2000/svg"
      >
        <rect width="512" height="512" rx="96" fill="#0B1F3A" />
        <rect x="64" y="64" width="384" height="384" rx="48" fill="none" stroke="#14B8A6" strokeWidth="20" />
        <circle cx="108" cy="108" r="14" fill="#14B8A6" />
        <rect x="136" y="98" width="120" height="20" rx="10" fill="#14B8A6" />
        <path d="M96 280 Q256 150 416 280 Q256 410 96 280 Z" fill="#F1F5F9" />
        <circle cx="256" cy="280" r="68" fill="#14B8A6" />
        <text x="256" y="309" textAnchor="middle" fontFamily="Arial, Helvetica, sans-serif" fontWeight="700" fontSize="88" fill="#FACC15">
          ?
        </text>
      </svg>
      {withWordmark && <span className="text-2xl font-bold tracking-tight">OnEye</span>}
    </span>
  );
}
