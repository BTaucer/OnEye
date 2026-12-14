"use client";
/* eslint-disable @next/next/no-img-element */
import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { BoChallengeDetail, Origin } from "@/lib/types";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { Button } from "@/components/shared/Button";
import { addDays, defaultSchedule, fmtDate, fmtDateTime, fmtDayAtTime, inputToApi, isoToInput, withDate } from "@/lib/time";
import { ErrorText, ChallengeStatusBadge, TableWrap, td, th } from "./helpers";
import { LifecycleButtons } from "./LifecycleButtons";

function ContentPicker({
  origin,
  selected,
  onChange,
  hint,
  warnOutside,
}: {
  origin: Origin;
  selected: number[];
  onChange: (ids: number[]) => void;
  hint: string;
  warnOutside: [number, number];
}) {
  const n = selected.length;
  const warn = n < warnOutside[0] || n > warnOutside[1];
  const { data, error, loading, reload } = useApi(() => api.bo.contents({ origin }), [origin]);
  const label = origin === "ai" ? "AI slike (opcije za odabir)" : "Stvarne slike";
  return (
    <fieldset className="space-y-2">
      <legend className="font-semibold">
        {label} — odabrano: {n}
      </legend>
      <p className="text-sm text-muted">{hint}</p>
      <p
        role="status"
        className={`text-sm font-semibold ${warn ? "text-yellow" : "text-ok"}`}
      >
        <span aria-hidden="true">{warn ? "! " : "✓ "}</span>
        {warn
          ? `Odabrano ${n}; preporuka je 4 (dopušteno ${warnOutside[0]}–${warnOutside[1]}).`
          : `Odabrano ${n} (preporuka 4).`}
      </p>
      {loading && !data ? (
        <LoadingScreen fullScreen={false} />
      ) : error && !data ? (
        <ErrorMessage error={error} onRetry={reload} />
      ) : data && data.length === 0 ? (
        <p className="text-muted">Nema sadržaja. Dodaj ga u odjeljku Sadržaj.</p>
      ) : (
        <ul className="grid grid-cols-2 gap-2">
          {data?.map((c) => {
            const on = selected.includes(c.id);
            return (
              <li key={c.id}>
                <label
                  className={`relative block cursor-pointer overflow-hidden rounded-xl border-2 ${on ? "border-teal ring-2 ring-teal/40" : "border-navy-500"}`}
                >
                  <input
                    type="checkbox"
                    className="absolute left-2 top-2 h-6 w-6 accent-teal"
                    checked={on}
                    onChange={() => onChange(on ? selected.filter((i) => i !== c.id) : [...selected, c.id])}
                    aria-label={`Odaberi ${c.title || "sadržaj " + c.id}`}
                  />
                  <img src={c.image_url} alt={c.title || `Sadržaj ${c.id}`} loading="lazy" className="aspect-square w-full object-cover" />
                  <span className="block truncate px-2 py-1 text-xs">{c.title || `#${c.id}`}</span>
                </label>
              </li>
            );
          })}
        </ul>
      )}
    </fieldset>
  );
}

type Prefill = { date: string; title: string; start: string; selEnd: string; voteEnd: string };

function ChallengeForm({
  initial,
  prefill,
  onSaved,
  onCancel,
}: {
  initial: BoChallengeDetail | null;
  prefill: Prefill | null;
  onSaved: (c: BoChallengeDetail) => void;
  onCancel: () => void;
}) {
  const [date, setDate] = useState(initial?.date ?? prefill?.date ?? "");
  const [title, setTitle] = useState(initial?.title ?? prefill?.title ?? "");
  const def = prefill?.date ? defaultSchedule(prefill.date) : null;
  const [start, setStart] = useState(isoToInput(initial?.selection_starts_at) || prefill?.start || def?.start || "");
  const [selEnd, setSelEnd] = useState(isoToInput(initial?.selection_ends_at) || prefill?.selEnd || def?.selEnd || "");
  const [voteEnd, setVoteEnd] = useState(isoToInput(initial?.voting_ends_at) || prefill?.voteEnd || def?.voteEnd || "");
  // times the admin edited by hand no longer follow the date
  const [touched, setTouched] = useState({ start: !!initial || !!prefill?.start, selEnd: !!initial || !!prefill?.selEnd, voteEnd: !!initial || !!prefill?.voteEnd });
  const [jury, setJury] = useState(initial?.jury_size != null ? String(initial.jury_size) : "");
  const [ai, setAi] = useState<number[]>(initial?.ai_option_ids ?? []);
  const [real, setReal] = useState<number[]>(initial?.real_content_ids ?? []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function changeDate(d: string) {
    setDate(d);
    if (!d) return;
    const sch = defaultSchedule(d);
    if (!touched.start) setStart(sch.start);
    if (!touched.selEnd) setSelEnd(sch.selEnd);
    if (!touched.voteEnd) setVoteEnd(sch.voteEnd);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const body = {
      date,
      title,
      ai_option_ids: ai,
      real_content_ids: real,
      selection_starts_at: inputToApi(start),
      selection_ends_at: inputToApi(selEnd),
      voting_ends_at: inputToApi(voteEnd),
      jury_size: jury.trim() === "" ? null : Number(jury),
    };
    try {
      const res = initial ? await api.bo.updateChallenge(initial.id, body) : await api.bo.createChallenge(body);
      onSaved(res);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  const timeField = (
    id: string,
    label: string,
    value: string,
    set: (v: string) => void,
    key: "start" | "selEnd" | "voteEnd",
  ) => (
    <div>
      <label htmlFor={id} className="mb-1 block font-semibold">
        {label} (HR vrijeme)
      </label>
      <input
        id={id}
        type="datetime-local"
        required
        className="input"
        value={value}
        onChange={(e) => {
          setTouched((t) => ({ ...t, [key]: true }));
          set(e.target.value);
        }}
      />
    </div>
  );

  return (
    <form onSubmit={submit} className="card space-y-4">
      <h2 className="text-lg font-bold">{initial ? "Uredi izazov (nacrt)" : "Novi izazov"}</h2>
      <div className="grid gap-3">
        <div>
          <label htmlFor="c-date" className="mb-1 block font-semibold">Datum</label>
          <input id="c-date" type="date" required className="input" value={date} onChange={(e) => changeDate(e.target.value)} />
        </div>
        <div>
          <label htmlFor="c-title" className="mb-1 block font-semibold">Naslov</label>
          <input id="c-title" required className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        {timeField("c-start", "Početak odabira", start, setStart, "start")}
        {timeField("c-sel", "Kraj odabira / početak glasanja", selEnd, setSelEnd, "selEnd")}
        {timeField("c-vote", "Kraj glasanja / otkrivanje", voteEnd, setVoteEnd, "voteEnd")}
        <p className="text-sm text-muted">Zadano: odabir 08:00–16:00, glasanje 16:00–21:00, rezultati u 21:00.</p>
        <div>
          <label htmlFor="c-jury" className="mb-1 block font-semibold">Veličina žirija</label>
          <input
            id="c-jury"
            type="number"
            min={1}
            className="input"
            placeholder="automatski (pola aktivnih igrača)"
            value={jury}
            onChange={(e) => setJury(e.target.value)}
          />
          <p className="mt-1 text-sm text-muted">Prazno = automatski (pola aktivnih igrača, najmanje 3).</p>
        </div>
      </div>
      <ContentPicker origin="ai" selected={ai} onChange={setAi} warnOutside={[3, 5]} hint="Preporuka: 4 AI slike (3–5)." />
      <ContentPicker origin="real" selected={real} onChange={setReal} warnOutside={[3, 6]} hint="Preporuka: 4 stvarne slike (3–6). Miješaju se u skup za žiri." />
      <p className="text-sm text-muted">
        Dodjela žirija i miješanje redoslijeda slika događaju se automatski pri pokretanju glasanja.
      </p>
      <ErrorText error={error} />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" loading={busy}>Spremi</Button>
        <Button variant="secondary" onClick={onCancel} disabled={busy}>Odustani</Button>
      </div>
    </form>
  );
}

function Detail({ id, onEdit, onCopy, onChanged }: { id: number; onEdit: (c: BoChallengeDetail) => void; onCopy: (c: BoChallengeDetail) => void; onChanged: () => void }) {
  const { data, error, loading, reload } = useApi(() => api.bo.challenge(id), [id]);
  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) return <ErrorMessage error={error} onRetry={reload} />;
  if (!data) return null;
  const done = () => {
    void reload();
    onChanged();
  };
  return (
    <section className="card space-y-4" aria-label={`Izazov ${data.title}`}>
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-bold">{data.title}</h2>
        <ChallengeStatusBadge status={data.status} />
      </div>
      {data.status === "draft" && data.selection_starts_at && (
        <p className="font-semibold text-yellow">
          <span aria-hidden="true">⏰ </span>
          Zakazano — otvara se {fmtDayAtTime(data.selection_starts_at)}
        </p>
      )}
      <dl className="grid grid-cols-2 gap-3">
        {[
          ["Datum", fmtDate(data.date)],
          ["Početak odabira (HR vrijeme)", fmtDateTime(data.selection_starts_at)],
          ["Kraj odabira (HR vrijeme)", fmtDateTime(data.selection_ends_at)],
          ["Kraj glasanja (HR vrijeme)", fmtDateTime(data.voting_ends_at)],
          ["Veličina žirija", data.jury_size ?? "automatski"],
          ["Odabira (prijava)", data.submissions],
          ["Stavki za žiri", data.items.length],
          ["AI opcija", data.ai_option_ids.length],
          ["Stvarnih slika", data.real_content_ids.length],
        ].map(([k, v]) => (
          <div key={String(k)}>
            <dt className="text-sm text-muted">{k}</dt>
            <dd className="text-lg font-semibold">{v}</dd>
          </div>
        ))}
      </dl>
      <div className="flex flex-wrap gap-3">
        <LifecycleButtons id={data.id} status={data.status} onDone={done} />
        {data.status === "draft" && (
          <Button variant="secondary" onClick={() => onEdit(data)}>Uredi</Button>
        )}
        <Button variant="secondary" onClick={() => onCopy(data)}>Kopiraj za sljedeći dan</Button>
      </div>
      <div>
        <h3 className="mb-2 font-bold">Porotnici ({data.jurors.length})</h3>
        {data.jurors.length === 0 ? (
          <p className="text-muted">Žiri još nije dodijeljen.</p>
        ) : (
          <TableWrap label="Porotnici">
            <thead>
              <tr>
                <th className={th}>Nadimak</th>
                <th className={th}>Glasovao</th>
                <th className={th}>Ukupno</th>
              </tr>
            </thead>
            <tbody>
              {data.jurors.map((j, i) => (
                <tr key={`${j.nickname}-${i}`}>
                  <td data-label="Nadimak" className={td}>{j.nickname}</td>
                  <td data-label="Glasovao" className={td}>{j.voted}{j.voted >= j.total && j.total > 0 ? " ✓" : ""}</td>
                  <td data-label="Ukupno" className={td}>{j.total}</td>
                </tr>
              ))}
            </tbody>
          </TableWrap>
        )}
      </div>
    </section>
  );
}

export function ChallengeManager() {
  const list = useApi(() => api.bo.challenges(), []);
  const [selected, setSelected] = useState<number | null>(null);
  const datum = useSearchParams().get("datum");
  const [form, setForm] = useState<{ initial: BoChallengeDetail | null; prefill: Prefill | null } | null>(() =>
    datum && /^\d{4}-\d{2}-\d{2}$/.test(datum)
      ? { initial: null, prefill: { date: datum, title: "", ...defaultSchedule(datum), start: defaultSchedule(datum).start } }
      : null,
  );

  function copyNextDay(c: BoChallengeDetail) {
    const date = addDays(c.date, 1);
    const sch = defaultSchedule(date);
    setSelected(null);
    setForm({
      initial: null,
      prefill: {
        date,
        title: c.title,
        start: withDate(isoToInput(c.selection_starts_at), date) || sch.start,
        selEnd: withDate(isoToInput(c.selection_ends_at), date) || sch.selEnd,
        voteEnd: withDate(isoToInput(c.voting_ends_at), date) || sch.voteEnd,
      },
    });
  }
  const [detailKey, setDetailKey] = useState(0);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold">Izazovi</h1>
        {!form && <Button onClick={() => setForm({ initial: null, prefill: null })}>Novi izazov</Button>}
      </div>
      <p className="text-sm text-muted">
        Dodjela žirija i miješanje redoslijeda slika događaju se automatski; ne treba ih podešavati ručno.
      </p>

      {form && (
        <ChallengeForm
          key={`${form.initial?.id ?? "new"}-${form.prefill?.date ?? ""}`}
          initial={form.initial}
          prefill={form.prefill}
          onCancel={() => setForm(null)}
          onSaved={(c) => {
            setForm(null);
            setSelected(c.id);
            setDetailKey((k) => k + 1);
            void list.reload();
          }}
        />
      )}

      {list.loading && !list.data ? (
        <LoadingScreen fullScreen={false} />
      ) : list.error && !list.data ? (
        <ErrorMessage error={list.error} onRetry={list.reload} />
      ) : list.data && list.data.length === 0 ? (
        <p className="text-muted">Još nema izazova.</p>
      ) : (
        <TableWrap label="Popis izazova">
          <thead>
            <tr>
              <th className={th}>Datum</th>
              <th className={th}>Naslov</th>
              <th className={th}>Status</th>
              <th className={th}>Odabira</th>
              <th className={th}>Porotnika</th>
              <th className={th}>Glasova</th>
              <th className={th}><span className="sr-only">Radnje</span></th>
            </tr>
          </thead>
          <tbody>
            {list.data?.map((c) => (
              <tr key={c.id} className={selected === c.id ? "bg-navy-600" : ""}>
                <td data-label="Datum" className={td}>{fmtDate(c.date)}</td>
                <td data-label="Naslov" className={td}>{c.title}</td>
                <td data-label="Status" className={td}><ChallengeStatusBadge status={c.status} /></td>
                <td data-label="Odabira" className={td}>{c.submissions}</td>
                <td data-label="Porotnika" className={td}>{c.jurors}</td>
                <td data-label="Glasova" className={td}>{c.votes}</td>
                <td data-label="" className={td}>
                  <Button
                    variant="secondary"
                    className="!min-h-12"
                    aria-pressed={selected === c.id}
                    onClick={() => {
                      setForm(null);
                      setSelected(c.id);
                    }}
                  >
                    Detalji
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </TableWrap>
      )}

      {selected !== null && !form && (
        <Detail
          key={`${selected}-${detailKey}`}
          id={selected}
          onEdit={(c) => setForm({ initial: c, prefill: null })}
          onCopy={copyNextDay}
          onChanged={() => void list.reload()}
        />
      )}
    </div>
  );
}
