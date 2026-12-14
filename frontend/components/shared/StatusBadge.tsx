export type BadgeTone = "neutral" | "success" | "danger" | "warning" | "info" | "points";

const tones: Record<BadgeTone, { cls: string; icon: string }> = {
  neutral: { cls: "bg-navy-600 text-ink border-navy-500", icon: "•" },
  success: { cls: "bg-navy text-ok border-ok", icon: "✓" },
  danger: { cls: "bg-navy text-danger border-danger", icon: "✕" },
  warning: { cls: "bg-navy text-yellow border-yellow", icon: "!" },
  info: { cls: "bg-navy text-teal-300 border-teal", icon: "i" },
  points: { cls: "bg-yellow text-navy border-yellow", icon: "★" },
};

/** Badge with icon AND text (never colour only). Do NOT use it to hint AI vs real before reveal. */
export function StatusBadge({
  tone = "neutral",
  children,
  icon,
}: {
  tone?: BadgeTone;
  children: React.ReactNode;
  icon?: string;
}) {
  const t = tones[tone];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm font-semibold ${t.cls}`}
    >
      <span aria-hidden="true">{icon ?? t.icon}</span>
      {children}
    </span>
  );
}
