"use client";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import Link from "next/link";
import { fmtWeekdayDay } from "@/lib/time";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { ButtonLink } from "@/components/shared/Button";
import { ChallengeStatusBadge } from "./helpers";
import { LifecycleButtons } from "./LifecycleButtons";

function Stat({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="card">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-3xl font-bold text-yellow">{value}</p>
    </div>
  );
}

export function AdminDashboard() {
  const { data, error, loading, reload } = useApi(() => api.bo.dashboard(), []);
  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) return <ErrorMessage error={error} onRetry={reload} />;
  if (!data) return null;
  const c = data.challenge;
  const poolLow = data.pool.ai_total < 4 || data.pool.real_total < 4;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">Pregled</h1>
      <div className="grid grid-cols-2 gap-3">
        <Stat label="Korisnika ukupno" value={data.users_total} />
        <Stat label="Aktivnih (7 dana)" value={data.users_active_7d} />
        {c && <Stat label="Odabira (prijava)" value={c.submissions} />}
        {c && <Stat label="Glasova" value={c.votes} />}
      </div>
      <section className="card space-y-3" aria-labelledby="pool">
        <h2 id="pool" className="text-lg font-bold">Zaliha slika</h2>
        <p>
          U ovom ciklusu preostalo: <strong>{data.pool.ai}</strong> od {data.pool.ai_total} AI,{" "}
          <strong>{data.pool.real}</strong> od {data.pool.real_total} stvarnih slika.
        </p>
        <p className="text-muted">
          Ciklus se ponovno pokreće za {data.pool.days} {data.pool.days % 10 === 1 && data.pool.days % 100 !== 11 ? "dan" : "dana"}. Svaki dan
          troši 4 AI i 4 stvarne slike; kad se ciklus završi, slike se ponovno koriste.
        </p>
        {poolLow && (
          <p role="alert" className="font-semibold text-yellow">
            <span aria-hidden="true">! </span>
            Ukupno je premalo slika ({data.pool.ai_total} AI, {data.pool.real_total} stvarnih). Za izazov
            treba najmanje 4 slike svake vrste, inače se dan ne priprema.
          </p>
        )}
        <ButtonLink href="/admin/sadrzaj" variant="secondary">Dodaj slike</ButtonLink>
      </section>
      <section className="card space-y-3" aria-labelledby="up">
        <h2 id="up" className="text-lg font-bold">Sljedećih 7 dana</h2>
        {(data.upcoming ?? []).length === 0 ? (
          <p className="text-muted">Nema podataka o rasporedu.</p>
        ) : (
          <ul className="divide-y divide-navy-500">
            {data.upcoming.map((d) => (
              <li key={d.date} className="flex flex-col gap-1 py-3">
                <span className="font-semibold">{fmtWeekdayDay(d.date)}</span>
                {d.challenge_id != null ? (
                  <span className="flex flex-wrap items-center gap-2">
                    <span>{d.title || "Bez naslova"}</span>
                    {d.status && <ChallengeStatusBadge status={d.status} />}
                  </span>
                ) : (
                  <span className="flex flex-wrap items-center gap-3">
                    {d.auto ? <StatusBadge tone="info">Automatski iz slika</StatusBadge> : <StatusBadge tone="warning">Nije pripremljeno</StatusBadge>}
                    <Link
                      href={`/admin/izazovi?datum=${d.date}`}
                      className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4"
                    >
                      {d.auto ? "Pripremi ručno" : "Pripremi izazov"}
                    </Link>
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section className="card space-y-3" aria-labelledby="cur">
        <h2 id="cur" className="text-lg font-bold">
          Trenutni izazov
        </h2>
        {!c ? (
          <>
            <p className="text-muted">Trenutno nema aktivnog izazova.</p>
            <ButtonLink href="/admin/izazovi">Izradi izazov</ButtonLink>
          </>
        ) : (
          <>
            <p className="flex flex-wrap items-center gap-3">
              <span className="font-semibold">{c.title}</span>
              <ChallengeStatusBadge status={c.status} />
            </p>
            <p>
              Igrači koji su ocijenili sve slike: <strong>{c.jurors_done}</strong> od {c.jurors_total} koji su počeli
            </p>
            <div className="flex flex-wrap gap-3">
              <LifecycleButtons id={c.id} status={c.status} onDone={reload} />
              <ButtonLink href="/admin/izazovi" variant="secondary">
                Upravljanje izazovima
              </ButtonLink>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
