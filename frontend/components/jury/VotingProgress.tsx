export function VotingProgress({ voted, total }: { voted: number; total: number }) {
  const pct = total > 0 ? Math.round((voted / total) * 100) : 0;
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span>Ocijenjeno: {voted}/{total}</span>
        <span className="font-semibold">Preostalo: {Math.max(total - voted, 0)}</span>
      </div>
      <div
        role="progressbar"
        aria-label="Napredak ocjenjivanja"
        aria-valuemin={0}
        aria-valuemax={total}
        aria-valuenow={voted}
        className="mt-1 h-3 overflow-hidden rounded-full bg-navy-600"
      >
        <div className="h-full bg-teal" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
