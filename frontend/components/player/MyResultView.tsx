"use client";
/* eslint-disable @next/next/no-img-element */
import { api } from "@/lib/api";
import type { MyResultItem } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { ButtonLink } from "@/components/shared/Button";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { StatusBadge } from "@/components/shared/StatusBadge";

function ResultCard({ it }: { it: MyResultItem }) {
  return (
    <li className={`card flex flex-col gap-2 ${it.i_submitted ? "border-2 border-yellow" : ""}`}>
      <img
        src={it.image_url}
        alt={it.origin === "ai" ? "AI-generirana slika" : "Stvarna slika"}
        className="aspect-square w-full rounded-xl object-cover"
        loading="lazy"
      />
      <div className="flex flex-wrap gap-2">
        {it.origin === "ai" ? (
          <StatusBadge tone="info" icon="🤖">AI-generirano</StatusBadge>
        ) : (
          <StatusBadge tone="success" icon="📷">Stvarno</StatusBadge>
        )}
        {it.i_submitted && <StatusBadge tone="points" icon="★">Tvoj odabir</StatusBadge>}
      </div>
      {it.my_vote ? (
        <p className="text-sm">
          Tvoj glas: {it.my_vote === "accept" ? "Propusti u feed" : "Zaustavi objavu"}{" "}
          {it.my_vote_correct === true && <span className="font-bold text-ok">✓ Točno</span>}
          {it.my_vote_correct === false && <span className="font-bold text-danger">✗ Netočno</span>}
        </p>
      ) : (
        <p className="text-sm text-muted">Nisi glasao/la za ovu sliku.</p>
      )}
    </li>
  );
}

/** Own result after judging and picking. Everyone's results and the points come after midnight. */
export function MyResultView({ challengeId }: { challengeId: number }) {
  const { data, error, loading, reload } = useApi(() => api.myResult(challengeId), [challengeId]);
  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) return <ErrorMessage error={error} onRetry={reload} />;
  if (!data) return null;
  return (
    <div className="flex flex-col gap-4">
      <section className="card text-center" role="status" aria-labelledby="my-score">
        <h2 id="my-score" className="text-sm text-muted">Tvoj rezultat</h2>
        <p className="mt-1 text-3xl font-extrabold text-yellow">
          {data.correct} od {data.total} točno
        </p>
        <p className="mt-2">
          Rezultati svih igrača i bodovi stižu u ponoć.
        </p>
      </section>
      <ul className="grid grid-cols-1 gap-3">
        {data.items.map((it) => (
          <ResultCard key={it.item_id} it={it} />
        ))}
      </ul>
      <ButtonLink href="/pocetna">Početna</ButtonLink>
    </div>
  );
}
