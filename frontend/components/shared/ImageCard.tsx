/* eslint-disable @next/next/no-img-element -- user media is proxied same-origin; no optimiser needed */
import type { ReactNode } from "react";

type Props = {
  src: string;
  /** Default "Slika za procjenu" — never put hints about origin before reveal. */
  alt?: string;
  selected?: boolean;
  /** When set, the whole card is a button (accessible name = ariaLabel). */
  onClick?: () => void;
  ariaLabel?: string;
  ariaPressed?: boolean;
  disabled?: boolean;
  /** Overlay content (e.g. a "Odabrano" StatusBadge, reveal info) */
  overlay?: ReactNode;
  caption?: ReactNode;
  className?: string;
};

/** Square image card; selectable when `onClick` is given. */
export function ImageCard({
  src,
  alt = "Slika za procjenu",
  selected,
  onClick,
  ariaLabel,
  ariaPressed,
  disabled,
  overlay,
  caption,
  className,
}: Props) {
  const ring = selected ? "border-teal ring-4 ring-teal/40" : "border-navy-500";
  const inner = (
    <>
      <span className="relative block aspect-square w-full overflow-hidden bg-navy-600">
        <img src={src} alt={alt} loading="lazy" decoding="async" className="h-full w-full object-cover" />
        {overlay && <span className="absolute inset-x-0 top-0 flex flex-wrap gap-2 p-2">{overlay}</span>}
      </span>
      {caption && <span className="block p-3 text-left text-sm text-ink">{caption}</span>}
    </>
  );
  const cls = `block w-full overflow-hidden rounded-2xl border-2 bg-navy-700 ${ring} ${className ?? ""}`;
  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        disabled={disabled}
        aria-label={ariaLabel}
        aria-pressed={ariaPressed ?? selected}
        className={`${cls} transition-transform active:scale-[0.99] disabled:opacity-60`}
      >
        {inner}
      </button>
    );
  }
  return <div className={cls}>{inner}</div>;
}
