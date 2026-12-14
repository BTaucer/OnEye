import type { ChallengeStatus } from "@/lib/types";
import { StatusBadge } from "@/components/shared/StatusBadge";

export { formatDate } from "@/lib/time";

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
