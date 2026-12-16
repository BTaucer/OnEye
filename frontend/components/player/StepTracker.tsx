const STEPS = ["Ocijeni", "Odaberi", "Rezultat"];

/** "1 Ocijeni → 2 Odaberi → 3 Rezultat". `current` is 1-3; steps before it are done. Text + icon, never colour only. */
export function StepTracker({ current }: { current: 1 | 2 | 3 }) {
  return (
    <ol aria-label="Koraci izazova" className="flex w-full items-center justify-center gap-1 text-sm">
      {STEPS.map((label, i) => {
        const n = i + 1;
        const done = n < current;
        const now = n === current;
        return (
          <li
            key={label}
            aria-current={now ? "step" : undefined}
            className={`flex items-center gap-1 rounded-full border px-2 py-1 font-semibold ${
              now ? "border-yellow bg-yellow text-navy" : done ? "border-ok text-ok" : "border-navy-500 text-muted"
            }`}
          >
            <span aria-hidden="true">{done ? "✓" : n}</span>
            {label}
            {done && <span className="sr-only"> (gotovo)</span>}
            {now && <span className="sr-only"> (trenutni korak)</span>}
          </li>
        );
      })}
    </ol>
  );
}
