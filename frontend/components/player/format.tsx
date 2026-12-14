import type { ChallengeStatus } from "@/lib/types";
import { StatusBadge } from "@/components/shared/StatusBadge";

export function formatDate(iso: string): string {
  const d = new Date(iso.length === 10 ? `${iso}T12:00:00` : iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString("hr-HR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

export function formatDateTime(iso: string | null): string | null {
  if (!iso) return null;
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return null;
  return d.toLocaleString("hr-HR", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function ChallengeStatusBadge({ status }: { status: ChallengeStatus }) {
  switch (status) {
    case "selection":
      return <StatusBadge tone="info" icon="🖼">Odabir slike</StatusBadge>;
    case "voting":
      return <StatusBadge tone="warning" icon="⚖">Porota glasa</StatusBadge>;
    case "revealed":
      return <StatusBadge tone="points" icon="★">Rezultati objavljeni</StatusBadge>;
    default:
      return <StatusBadge tone="neutral">Uskoro</StatusBadge>;
  }
}

export function Points({ value, label }: { value: number | string; label: string }) {
  return (
    <div className="flex flex-col">
      <span className="text-3xl font-extrabold text-yellow">{value}</span>
      <span className="text-sm text-muted">{label}</span>
    </div>
  );
}
