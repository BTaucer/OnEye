"use client";
import Link from "next/link";
/* eslint-disable @next/next/no-img-element */
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { ButtonLink } from "@/components/shared/Button";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { ChallengeStatusBadge, formatDate, Points } from "./format";
import { FirstVisitCard } from "./FirstVisitCard";

export function HomePage() {
  const { data, error, loading, reload } = useApi(() => api.today(), []);
  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) return <ErrorMessage error={error} onRetry={reload} />;
  if (!data) return null;
  const { challenge: ch, my_submission: sub } = data;
  const revealId = ch?.status === "revealed" ? ch.id : data.last_revealed_challenge_id;

  return (
    <div className="flex flex-col gap-4">
      <header>
        <h1 className="text-2xl font-bold">Početna</h1>
        <p className="mt-1 text-muted">{formatDate(ch?.date ?? new Date().toISOString().slice(0, 10))}</p>
      </header>

      <FirstVisitCard />

      {revealId != null && (
        <Link
          href={`/otkrivanje/${revealId}`}
          className="card flex min-h-16 items-center justify-between gap-3 border-2 border-yellow"
        >
          <span>
            <span className="block text-lg font-bold text-yellow">★ Rezultati su objavljeni</span>
            <span className="text-sm text-ink">Pogledaj što je bilo stvarno, a što AI.</span>
          </span>
          <span aria-hidden="true" className="text-2xl text-yellow">→</span>
        </Link>
      )}

      <section className="card" aria-labelledby="stat-h">
        <h2 id="stat-h" className="sr-only">Tvoji bodovi</h2>
        <div className="flex items-end justify-between gap-4">
          <Points value={data.total_points} label="bodova" />
          <Points value={data.rank != null ? `#${data.rank}` : "–"} label="mjesto na ljestvici" />
        </div>
      </section>

      {!ch ? (
        <section className="card text-center">
          <h2 className="text-lg font-bold">Novi izazov uskoro</h2>
          <p className="mt-1 text-muted">Trenutno nema aktivnog izazova. Navrati kasnije.</p>
        </section>
      ) : (
        <section className="card flex flex-col gap-3" aria-labelledby="ch-h">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 id="ch-h" className="text-lg font-bold">{ch.title || "Dnevni izazov"}</h2>
            <ChallengeStatusBadge status={ch.status} />
          </div>

          {data.tasks.length > 0 && (
            <ul className="flex flex-col gap-2">
              {data.tasks.map((t) => (
                <li key={t.key} className="flex items-center gap-2">
                  <StatusBadge tone={t.done ? "success" : "neutral"} icon={t.done ? "✓" : "○"}>
                    {t.done ? "Gotovo" : "Preostalo"}
                  </StatusBadge>
                  <span>{t.label}</span>
                </li>
              ))}
            </ul>
          )}

          {sub && (
            <div className="flex items-center gap-3">
              <img
                src={sub.image_url}
                alt="Slika koju si odabrao/la"
                className="h-20 w-20 rounded-xl border-2 border-teal object-cover"
              />
              <p className="text-ink">Tvoj odabir je predan.</p>
            </div>
          )}

          {ch.status === "selection" && !sub && (
            <ButtonLink href="/izazov" fullWidth>Započni izazov</ButtonLink>
          )}
          {ch.status === "selection" && sub && (
            <p className="text-muted">Porota glasa nakon završetka odabira.</p>
          )}
          {ch.status === "voting" && !sub && (
            <p className="text-muted">Odabir je završen. Porota trenutno glasa.</p>
          )}
          {ch.status === "voting" && sub && (
            <p className="text-muted">Porota glasa. Rezultati stižu nakon glasanja.</p>
          )}
        </section>
      )}

      {ch?.status === "voting" && data.is_juror && (
        <Link href="/porota" className="card flex min-h-16 items-center justify-between gap-3 border-2 border-teal">
          <span>
            <span className="block text-lg font-bold">Sudjeluj u poroti</span>
            <span className="text-sm text-muted">
              {data.jury_progress
                ? `Glasano: ${data.jury_progress.voted}/${data.jury_progress.total}`
                : "Odluči koje slike ulaze u feed."}
            </span>
          </span>
          <span aria-hidden="true" className="text-2xl text-teal-300">→</span>
        </Link>
      )}

      <section className="card" aria-labelledby="lb-h">
        <div className="flex items-center justify-between">
          <h2 id="lb-h" className="text-lg font-bold">Top 5</h2>
          <Link href="/poredak" className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4">
            Cijeli poredak
          </Link>
        </div>
        {data.leaderboard_top.length === 0 ? (
          <p className="text-muted">Još nema bodova.</p>
        ) : (
          <ol className="mt-1 flex flex-col gap-1">
            {data.leaderboard_top.map((e) => (
              <li
                key={`${e.rank}-${e.nickname}`}
                className={`flex items-center justify-between rounded-lg px-3 py-2 ${e.is_me ? "bg-navy-600 font-bold" : ""}`}
              >
                <span>
                  {e.rank}. {e.nickname}
                  {e.is_me && " (Ti)"}
                </span>
                <span className="font-bold text-yellow">{e.points} b.</span>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
