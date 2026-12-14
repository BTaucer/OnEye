"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { formatDate } from "@/components/player/format";

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <div className="text-2xl font-extrabold text-yellow">{value}</div>
      <div className="text-sm text-muted">{label}</div>
    </div>
  );
}

export function ScoreboardPage() {
  const me = useApi(() => api.myScore(), []);
  const lb = useApi(() => api.leaderboard(), []);
  const hist = useApi(() => api.history(), []);
  const first = [me, lb, hist].find((x) => x.error && !x.data);
  if (first?.error) return <ErrorMessage error={first.error} onRetry={() => { void me.reload(); void lb.reload(); void hist.reload(); }} />;
  if (!me.data || !lb.data || !hist.data) return <LoadingScreen fullScreen={false} />;
  const s = me.data;

  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-2xl font-bold">Poredak</h1>
      <section className="card" aria-labelledby="my-h">
        <h2 id="my-h" className="mb-3 text-lg font-bold">Moja statistika</h2>
        <div className="grid grid-cols-2 gap-4">
          <Stat label="bodova" value={s.total_points} />
          <Stat label="mjesto" value={s.rank != null ? `#${s.rank}` : "–"} />
          <Stat label="odigranih izazova" value={s.challenges_played} />
          <Stat label="točnost porote" value={s.jury_accuracy != null ? `${Math.round(s.jury_accuracy * (s.jury_accuracy <= 1 ? 100 : 1))}%` : "–"} />
          <Stat label="puta zavarana porota" value={s.fooled_count} />
        </div>
      </section>

      <section aria-labelledby="lb-h">
        <h2 id="lb-h" className="mb-2 text-lg font-bold">Ljestvica</h2>
        {lb.data.length === 0 ? (
          <p className="text-muted">Još nema bodova.</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {lb.data.map((e) => (
              <li
                key={`${e.rank}-${e.nickname}`}
                className={`card flex items-center justify-between gap-3 ${e.is_me ? "border-2 border-yellow bg-navy-600" : ""}`}
              >
                <span className="min-w-0">
                  <span className="block truncate font-semibold">
                    {e.rank}. {e.nickname}
                    {e.is_me && <span className="ml-2 rounded bg-yellow px-2 py-0.5 text-sm font-bold text-navy">Ti</span>}
                  </span>
                  <span className="text-xs text-muted">Izazova: {e.challenges_played} · Zavarano: {e.fooled_count}</span>
                </span>
                <span className="shrink-0 text-lg font-extrabold text-yellow">{e.points} b.</span>
              </li>
            ))}
          </ol>
        )}
      </section>

      <section aria-labelledby="hist-h">
        <h2 id="hist-h" className="mb-2 text-lg font-bold">Povijest</h2>
        {hist.data.length === 0 ? (
          <p className="text-muted">Još nema objavljenih rezultata.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {hist.data.map((h) => (
              <li key={h.id}>
                <Link href={`/otkrivanje/${h.id}`} className="card flex min-h-14 items-center justify-between gap-3">
                  <span>
                    <span className="block font-semibold">{h.title}</span>
                    <span className="text-sm text-muted">{formatDate(h.date)}</span>
                  </span>
                  <span className="font-bold text-yellow">{h.my_points} b. <span aria-hidden="true">→</span></span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
