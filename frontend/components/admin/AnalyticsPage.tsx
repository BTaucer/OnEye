"use client";
/* eslint-disable @next/next/no-img-element */
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { BoAccuracyDay, BoAnalytics, BoContentAccuracy, BoLearning, ExportTable } from "@/lib/types";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { fmtDayMonth } from "@/lib/time";
import { TableWrap, td, th, pct, fmtDate, ORIGIN_LABEL } from "./helpers";

type Metric = "active_users" | "submissions" | "votes";
const METRICS: { key: Metric; label: string }[] = [
  { key: "active_users", label: "Aktivni korisnici" },
  { key: "submissions", label: "Odabiri" },
  { key: "votes", label: "Glasovi" },
];

function BarChart({ rows, metric }: { rows: BoAnalytics["participation_by_day"]; metric: Metric }) {
  const label = METRICS.find((m) => m.key === metric)!.label;
  const max = Math.max(1, ...rows.map((r) => r[metric]));
  const W = 360;
  const H = 200;
  const pad = { l: 36, r: 8, t: 12, b: 28 };
  const bw = (W - pad.l - pad.r) / Math.max(rows.length, 1);
  const h = (v: number) => ((H - pad.t - pad.b) * v) / max;
  const step = Math.ceil(rows.length / 8);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Stupčasti graf: ${label} po danima. Točni podaci nalaze se u tablici ispod.`}>
      <line x1={pad.l} y1={H - pad.b} x2={W - pad.r} y2={H - pad.b} stroke="#b6c4d8" />
      <text x={pad.l - 6} y={pad.t + 8} textAnchor="end" fontSize="11" fill="#b6c4d8">{max}</text>
      <text x={pad.l - 6} y={H - pad.b} textAnchor="end" fontSize="11" fill="#b6c4d8">0</text>
      {rows.map((r, i) => {
        const x = pad.l + i * bw;
        const bh = h(r[metric]);
        return (
          <g key={r.date}>
            <rect x={x + bw * 0.12} y={H - pad.b - bh} width={bw * 0.76} height={bh} fill="#14b8a6">
              <title>{`${fmtDate(r.date)}: ${r[metric]}`}</title>
            </rect>
            {i % step === 0 && (
              <text x={x + bw / 2} y={H - 10} textAnchor="middle" fontSize="10" fill="#b6c4d8">
                {fmtDayMonth(r.date)}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

function LearningChart({ rows }: { rows: BoAccuracyDay[] }) {
  const W = 360;
  const H = 200;
  const pad = { l: 36, r: 10, t: 12, b: 28 };
  const n = rows.length;
  const x = (i: number) => pad.l + (n === 1 ? (W - pad.l - pad.r) / 2 : (i * (W - pad.l - pad.r)) / (n - 1));
  const y = (v: number) => pad.t + (1 - v) * (H - pad.t - pad.b);
  const series = [
    { key: "jury_accuracy" as const, color: "#14b8a6", dash: undefined, mark: "●" },
    { key: "fooled_share" as const, color: "#facc15", dash: "5 4", mark: "◆" },
  ];
  const step = Math.ceil(n / 6);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label="Linijski graf: točnost porote i udio zavaravanja po danima. Točni podaci nalaze se u tablici ispod.">
      {[0, 0.5, 1].map((t) => (
        <g key={t}>
          <line x1={pad.l} x2={W - pad.r} y1={y(t)} y2={y(t)} stroke="#33486a" />
          <text x={pad.l - 6} y={y(t) + 4} textAnchor="end" fontSize="11" fill="#b6c4d8">{t * 100}%</text>
        </g>
      ))}
      {series.map((s) => {
        const pts = rows.map((r, i) => (r[s.key] == null ? null : ([x(i), y(r[s.key] as number)] as const)));
        let d = "";
        let pen = false;
        pts.forEach((p) => {
          if (!p) return void (pen = false);
          d += `${pen ? "L" : "M"}${p[0]},${p[1]} `;
          pen = true;
        });
        return (
          <g key={s.key}>
            <path d={d} fill="none" stroke={s.color} strokeWidth="2.5" strokeDasharray={s.dash} />
            {pts.map((p, i) =>
              p ? (
                <circle key={i} cx={p[0]} cy={p[1]} r="4" fill={s.color}>
                  <title>{`${fmtDate(rows[i].date)}: ${pct(rows[i][s.key])}`}</title>
                </circle>
              ) : null,
            )}
          </g>
        );
      })}
      {rows.map((r, i) =>
        i % step === 0 ? (
          <text key={r.date} x={x(i)} y={H - 8} textAnchor="middle" fontSize="10" fill="#b6c4d8">{fmtDayMonth(r.date)}</text>
        ) : null,
      )}
    </svg>
  );
}

function LearningSection({ days, learning }: { days: BoAccuracyDay[]; learning: BoLearning | null | undefined }) {
  const l = learning;
  return (
    <section aria-labelledby="learn" className="space-y-3">
      <h2 id="learn" className="text-lg font-bold">Učenje kroz dane</h2>
      {l && l.users_compared > 0 ? (
        <p className="card">
          <strong>{l.users_improved}</strong> od <strong>{l.users_compared}</strong> korisnika poboljšalo je točnost;
          prosjek prvi dan <strong className="text-yellow">{pct(l.first_day_accuracy)}</strong>, zadnji dan{" "}
          <strong className="text-yellow">{pct(l.last_day_accuracy)}</strong>.
        </p>
      ) : (
        <p className="text-muted">Za usporedbu je potrebno da korisnici glasaju barem na dva različita dana.</p>
      )}
      {days.length === 0 ? (
        <p className="text-muted">Još nema otkrivenih izazova.</p>
      ) : (
        <>
          <div className="card">
            <ul className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
              <li><span aria-hidden="true" className="text-teal">●━ </span>Točnost porote (puna crta)</li>
              <li><span aria-hidden="true" className="text-yellow">◆╌ </span>Udio zavaravanja (isprekidana crta)</li>
            </ul>
            <LearningChart rows={days} />
          </div>
          <details>
            <summary className="min-h-12 cursor-pointer py-3 font-semibold text-teal-300">Tablica podataka</summary>
            <TableWrap label="Točnost po danima">
              <thead>
                <tr>
                  <th className={th}>Datum</th>
                  <th className={th}>Glasova</th>
                  <th className={th}>Točnost porote</th>
                  <th className={th}>Odabira</th>
                  <th className={th}>Udio zavaravanja</th>
                </tr>
              </thead>
              <tbody>
                {days.map((r) => (
                  <tr key={r.date}>
                    <td data-label="Datum" className={td}>{fmtDate(r.date)}</td>
                    <td data-label="Glasova" className={td}>{r.votes}</td>
                    <td data-label="Točnost porote" className={td}>{pct(r.jury_accuracy)}</td>
                    <td data-label="Odabira" className={td}>{r.picks}</td>
                    <td data-label="Udio zavaravanja" className={td}>{pct(r.fooled_share)}</td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          </details>
        </>
      )}
    </section>
  );
}

function ContentAccuracySection({ items }: { items: BoContentAccuracy[] }) {
  return (
    <section aria-labelledby="ca" className="space-y-3">
      <h2 id="ca" className="text-lg font-bold">Točnost po slici</h2>
      <p className="text-sm text-muted">Poredano od najtežih (najmanje točnih) slika.</p>
      {items.length === 0 ? (
        <p className="text-muted">Još nema podataka.</p>
      ) : (
        <ul className="grid grid-cols-2 gap-3">
          {items.map((m) => (
            <li key={m.content_id} className="card flex flex-col gap-2 !p-2">
              <img src={m.image_url} alt={`Sadržaj ${m.content_id}`} loading="lazy" className="aspect-square w-full rounded-lg object-cover" />
              <StatusBadge tone="info" icon={m.origin === "ai" ? "AI" : "★"}>{ORIGIN_LABEL[m.origin]}</StatusBadge>
              <p className="text-sm">
                Točno: <strong className="text-yellow">{pct(m.correct_share)}</strong>
              </p>
              <p className="text-xs text-muted">Glasova: {m.votes} · krugova: {m.rounds}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Kpi({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="card">
      <p className="text-sm text-muted">{label}</p>
      <p className="mt-1 text-2xl font-bold text-yellow">{value}</p>
    </div>
  );
}

const EXPORTS: { table: ExportTable; label: string }[] = [
  { table: "votes", label: "Glasovi" },
  { table: "submissions", label: "Odabiri" },
  { table: "events", label: "Događaji" },
  { table: "scores", label: "Bodovi" },
];

export function AnalyticsPage() {
  const { data, error, loading, reload } = useApi(() => api.bo.analytics(), []);
  const [metric, setMetric] = useState<Metric>("votes");

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">Analitika</h1>

      <section aria-labelledby="exp" className="card">
        <h2 id="exp" className="mb-2 text-lg font-bold">Izvoz (CSV)</h2>
        <p className="mb-3 text-sm text-muted">Korisnici su u izvozu samo pod pseudonimom.</p>
        <ul className="flex flex-wrap gap-3">
          {EXPORTS.map((e) => (
            <li key={e.table}>
              <a
                href={api.bo.exportUrl(e.table)}
                download
                className="inline-flex min-h-12 items-center rounded-xl border-2 border-teal bg-navy-600 px-5 font-semibold hover:bg-navy-500"
              >
                <span aria-hidden="true">⬇&nbsp;</span>
                {e.label}
              </a>
            </li>
          ))}
        </ul>
      </section>

      {loading && !data ? (
        <LoadingScreen fullScreen={false} label="Učitavanje analitike…" />
      ) : error && !data ? (
        <ErrorMessage
          error={
            error.status === 404 || error.status === 501
              ? "Analitika još nije dostupna na poslužitelju."
              : error
          }
          onRetry={reload}
        />
      ) : data ? (
        <>
          <section aria-labelledby="acc" className="space-y-3">
            <h2 id="acc" className="text-lg font-bold">Točnost</h2>
            <div className="grid grid-cols-2 gap-3">
              <Kpi label="Točnost detekcije (ukupno)" value={pct(data.detection_accuracy.overall)} />
              <Kpi label="AI slike" value={pct(data.detection_accuracy.ai)} />
              <Kpi label="Stvarne slike" value={pct(data.detection_accuracy.real)} />
              <Kpi label="Slaganje porotnika" value={pct(data.juror_agreement)} />
              <Kpi label="Stavki: točno" value={data.items.correct} />
              <Kpi label="Stavki: netočno" value={data.items.incorrect} />
              <Kpi label="Stavki: bez većine" value={data.items.no_majority} />
            </div>
          </section>

          <LearningSection days={data.accuracy_by_day ?? []} learning={data.learning} />

          <section aria-labelledby="part" className="space-y-3">
            <h2 id="part" className="text-lg font-bold">Sudjelovanje po danima</h2>
            {data.participation_by_day.length === 0 ? (
              <p className="text-muted">Još nema podataka.</p>
            ) : (
              <>
                <fieldset className="flex flex-wrap gap-2">
                  <legend className="sr-only">Prikazana mjera</legend>
                  {METRICS.map((m) => (
                    <label
                      key={m.key}
                      className="flex min-h-12 cursor-pointer items-center gap-2 rounded-xl border-2 border-navy-500 px-3 has-[:checked]:border-teal has-[:checked]:bg-navy-600"
                    >
                      <input type="radio" name="metric" className="accent-teal" checked={metric === m.key} onChange={() => setMetric(m.key)} />
                      {m.label}
                    </label>
                  ))}
                </fieldset>
                <div className="card">
                  <BarChart rows={data.participation_by_day} metric={metric} />
                </div>
                <details>
                  <summary className="min-h-12 cursor-pointer py-3 font-semibold text-teal-300">Tablica podataka</summary>
                  <TableWrap label="Sudjelovanje po danima">
                    <thead>
                      <tr>
                        <th className={th}>Datum</th>
                        <th className={th}>Aktivni korisnici</th>
                        <th className={th}>Odabiri</th>
                        <th className={th}>Glasovi</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.participation_by_day.map((r) => (
                        <tr key={r.date}>
                          <td data-label="Datum" className={td}>{fmtDate(r.date)}</td>
                          <td data-label="Aktivni korisnici" className={td}>{r.active_users}</td>
                          <td data-label="Odabiri" className={td}>{r.submissions}</td>
                          <td data-label="Glasovi" className={td}>{r.votes}</td>
                        </tr>
                      ))}
                    </tbody>
                  </TableWrap>
                </details>
              </>
            )}
          </section>

          <section aria-labelledby="ua" className="space-y-3">
            <h2 id="ua" className="text-lg font-bold">Točnost korisnika (pseudonim)</h2>
            <TableWrap label="Točnost korisnika">
              <thead>
                <tr>
                  <th className={th}>Pseudonim</th>
                  <th className={th}>Glasova</th>
                  <th className={th}>Točnost</th>
                </tr>
              </thead>
              <tbody>
                {data.user_accuracy.map((u) => (
                  <tr key={u.pseudonym}>
                    <td data-label="Pseudonim" className={td}>{u.pseudonym}</td>
                    <td data-label="Glasova" className={td}>{u.votes}</td>
                    <td data-label="Točnost" className={td}>{pct(u.accuracy)}</td>
                  </tr>
                ))}
              </tbody>
            </TableWrap>
          </section>

          <section aria-labelledby="mf" className="space-y-3">
            <h2 id="mf" className="text-lg font-bold">Najviše zavaravajući sadržaj</h2>
            {data.most_fooling.length === 0 ? (
              <p className="text-muted">Još nema podataka.</p>
            ) : (
              <ul className="grid grid-cols-2 gap-3">
                {data.most_fooling.map((m) => (
                  <li key={m.content_id} className="card flex flex-col gap-2 !p-2">
                    <img src={m.image_url} alt={`Sadržaj ${m.content_id}`} loading="lazy" className="aspect-square w-full rounded-lg object-cover" />
                    <StatusBadge tone="info">{ORIGIN_LABEL[m.origin]}</StatusBadge>
                    <p className="text-sm">
                      Zavarano: <strong className="text-yellow">{pct(m.fooled_share)}</strong>
                    </p>
                    <p className="text-xs text-muted">Glasova: {m.votes}</p>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <ContentAccuracySection items={data.content_accuracy ?? []} />
        </>
      ) : null}
    </div>
  );
}
