"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { formatDate } from "@/components/player/format";
import { formatMonth } from "@/lib/time";
import { useDailyBoard } from "@/lib/use-daily-board";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { Button } from "@/components/shared/Button";
import type { DailyLeaderboard } from "@/lib/types";

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <div className="text-2xl font-extrabold text-yellow">{value}</div>
      <div className="text-sm text-muted">{label}</div>
    </div>
  );
}

function MeBadge() {
  return <span className="ml-2 rounded bg-yellow px-2 py-0.5 text-sm font-bold text-navy">Ti</span>;
}

function DailyBoard({ board }: { board: ReturnType<typeof useDailyBoard> }) {
  const { data, error, stale, reload } = board;
  let body: React.ReactNode;
  if (!data) {
    body = error ? (
      <div className="card">
        <p className="font-semibold text-danger">
          <span aria-hidden="true">⚠ </span>
          {error.message}
        </p>
        <div className="mt-3">
          <Button variant="secondary" onClick={() => void reload()}>
            Pokušaj ponovno
          </Button>
        </div>
      </div>
    ) : (
      <p className="text-muted">Učitavanje…</p>
    );
  } else if (data.challenge_id == null) {
    body = <p className="text-muted">Trenutno nema otvorenog izazova. Poredak se ponovno otvara s novim izazovom.</p>;
  } else {
    body = <DailyOpen data={data} />;
  }
  return (
    <section aria-labelledby="day-h">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 id="day-h" className="text-lg font-bold">Današnji poredak</h2>
        {data?.challenge_id != null && (
          <StatusBadge tone="info" icon="◷">
            privremeno
          </StatusBadge>
        )}
      </div>
      {data?.challenge_id != null && (
        <p className="mb-3 text-sm text-muted">
          Bodovi se računaju prema dosadašnjim glasovima i mogu se promijeniti do ponoći. Konačni bodovi stižu u ponoć.
        </p>
      )}
      {body}
      {data && stale && (
        <p className="mt-2 text-sm text-muted">
          <span aria-hidden="true">⚠ </span>
          Osvježavanje nije uspjelo, prikazani su zadnji podaci.
        </p>
      )}
    </section>
  );
}

function DailyOpen({ data }: { data: DailyLeaderboard }) {
  if (data.finished < data.required || data.rows.length === 0) {
    return (
      <p className="card text-ink">
        Otvara se kad odigra {data.required} igrača ({Math.min(data.finished, data.required)}/{data.required})
      </p>
    );
  }
  return (
    <ol className="flex flex-col gap-2">
      {data.rows.map((e) => (
        <li
          key={`${e.rank}-${e.nickname}`}
          className={`card flex items-center justify-between gap-3 ${e.is_me ? "border-2 border-yellow bg-navy-600" : ""}`}
        >
          <span className="block min-w-0 truncate font-semibold">
            {e.rank}. {e.nickname}
            {e.is_me && <MeBadge />}
          </span>
          <span className="shrink-0 text-lg font-extrabold text-yellow">{e.points} b.</span>
        </li>
      ))}
    </ol>
  );
}

export function ScoreboardPage() {
  const me = useApi(() => api.myScore(), []);
  const lb = useApi(() => api.leaderboard(), []);
  const hist = useApi(() => api.history(), []);
  const daily = useDailyBoard();
  const first = [me, lb, hist].find((x) => x.error && !x.data);
  if (first?.error) return <ErrorMessage error={first.error} onRetry={() => { void me.reload(); void lb.reload(); void hist.reload(); }} />;
  if (!me.data || !lb.data || !hist.data) return <LoadingScreen fullScreen={false} />;
  const s = me.data;
  const month = formatMonth(lb.data.month);

  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-2xl font-bold">Poredak</h1>

      <section aria-labelledby="lb-h">
        <h2 id="lb-h" className="mb-2 text-lg font-bold">Poredak za {month}</h2>
        {lb.data.is_previous_month && (
          <p className="card mb-3 border-yellow text-sm text-ink">
            <span aria-hidden="true">ℹ </span>
            Ovo su konačni rezultati prošlog mjeseca. Prvi bodovi ovog mjeseca stižu u ponoć nakon prve odigrane runde.
          </p>
        )}
        {lb.data.rows.length === 0 ? (
          <p className="text-muted">Još nema bodova.</p>
        ) : (
          <ol className="flex flex-col gap-2">
            {lb.data.rows.map((e) => (
              <li
                key={`${e.rank}-${e.nickname}`}
                className={`card flex items-center justify-between gap-3 ${e.is_me ? "border-2 border-yellow bg-navy-600" : ""}`}
              >
                <span className="min-w-0">
                  <span className="block truncate font-semibold">
                    {e.rank}. {e.nickname}
                    {e.is_me && <MeBadge />}
                  </span>
                  <span className="text-xs text-muted">Izazova: {e.challenges_played} · Zavarano: {e.fooled_count}</span>
                </span>
                <span className="shrink-0 text-lg font-extrabold text-yellow">{e.points} b.</span>
              </li>
            ))}
          </ol>
        )}
      </section>

      <DailyBoard board={daily} />

      <section className="card" aria-labelledby="my-h">
        <h2 id="my-h" className="mb-3 text-lg font-bold">Moja statistika</h2>
        <div className="grid grid-cols-2 gap-4">
          <Stat label="bodova ukupno (od početka)" value={s.total_points} />
          <Stat label={`mjesto u poretku za ${month}`} value={s.rank != null ? `#${s.rank}` : "–"} />
          <Stat label="odigranih izazova" value={s.challenges_played} />
          <Stat label="točnost ocjena" value={s.jury_accuracy != null ? `${Math.round(s.jury_accuracy * (s.jury_accuracy <= 1 ? 100 : 1))}%` : "–"} />
          <Stat label="puta zavarana većina" value={s.fooled_count} />
        </div>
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
