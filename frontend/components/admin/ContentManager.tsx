"use client";
/* eslint-disable @next/next/no-img-element */
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { BoContent, Origin } from "@/lib/types";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { ErrorText, ORIGIN_LABEL, fmtDate } from "./helpers";
import { ReportsList } from "./ReportsList";

const MAX_BYTES = 10 * 1024 * 1024;
const TYPES = ["image/jpeg", "image/png", "image/webp"];

function OriginRadios({ value, onChange, name }: { value: Origin | ""; onChange: (o: Origin) => void; name: string }) {
  return (
    <fieldset>
      <legend className="mb-1 font-semibold">Podrijetlo (obavezno)</legend>
      <div className="flex gap-3">
        {(["ai", "real"] as Origin[]).map((o) => (
          <label
            key={o}
            className="flex min-h-12 flex-1 cursor-pointer items-center gap-2 rounded-xl border-2 border-navy-500 px-3 has-[:checked]:border-teal has-[:checked]:bg-navy-600"
          >
            <input
              type="radio"
              name={name}
              value={o}
              checked={value === o}
              onChange={() => onChange(o)}
              className="h-5 w-5 accent-teal"
            />
            {ORIGIN_LABEL[o]}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

type Pending = { file: File; origin: Origin };
type Skipped = { name: string; reason: string };
const PILES: { origin: Origin; label: string }[] = [
  { origin: "ai", label: "AI slike" },
  { origin: "real", label: "Stvarne slike" },
];
const PARALLEL = 2; // leaves a backend worker free for players during a big upload

function Uploader({ onUploaded }: { onUploaded: () => void }) {
  const [pending, setPending] = useState<Pending[]>([]);
  const [skipped, setSkipped] = useState<Record<Origin, Skipped[]>>({ ai: [], real: [] });
  const [category, setCategory] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [failures, setFailures] = useState<{ name: string; error: unknown }[]>([]);
  const [okCount, setOkCount] = useState<number | null>(null);
  const [inputKey, setInputKey] = useState(0); // a new key empties the file inputs
  const busy = progress !== null;
  const skippedAll = [...skipped.ai, ...skipped.real];

  function pick(origin: Origin, list: FileList | null) {
    setProblem(null);
    setOkCount(null);
    setFailures([]);
    const good: Pending[] = [];
    const bad: Skipped[] = [];
    for (const file of Array.from(list ?? [])) {
      if (!TYPES.includes(file.type)) bad.push({ name: file.name, reason: "nije JPEG, PNG ili WebP" });
      else if (file.size > MAX_BYTES) bad.push({ name: file.name, reason: "veća od 10 MB" });
      else good.push({ file, origin });
    }
    setPending((p) => [...p.filter((x) => x.origin !== origin), ...good]);
    setSkipped((s) => ({ ...s, [origin]: bad }));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (pending.length === 0) return setProblem("Odaberi barem jednu sliku.");
    setProblem(null);
    setFailures([]);
    setOkCount(null);
    setProgress({ done: 0, total: pending.length });
    const failed: (Pending & { error: unknown })[] = [];
    // Shuffled, because the scheduler may prepare a round while the upload is still running.
    const queue = pending
      .map((item) => ({ item, key: Math.random() }))
      .sort((x, y) => x.key - y.key)
      .map(({ item }) => item);
    let done = 0;
    async function worker() {
      for (let next = queue.shift(); next; next = queue.shift()) {
        const { file, origin } = next;
        try {
          const title = file.name.replace(/\.[^.]+$/, "").slice(0, 200);
          await api.bo.createContent({ image: file, origin, title, category: category.trim() });
        } catch (error) {
          failed.push({ file, origin, error });
        }
        done++;
        setProgress({ done, total: pending.length });
      }
    }
    await Promise.all(Array.from({ length: PARALLEL }, worker));
    setProgress(null);
    setFailures(failed.map((f) => ({ name: f.file.name, error: f.error })));
    setOkCount(pending.length - failed.length);
    setPending(failed.map(({ file, origin }) => ({ file, origin }))); // only these are sent on a retry
    setSkipped({ ai: [], real: [] });
    setInputKey((k) => k + 1);
    if (failed.length < pending.length) onUploaded();
  }

  return (
    <form onSubmit={submit} className="card space-y-4" aria-labelledby="upl">
      <h2 id="upl" className="text-lg font-bold">
        Dodaj slike u zalihu
      </h2>
      <p className="text-sm text-muted">
        Učitaj sve slike odjednom. Aplikacija svaki dan sama nasumično odabere 4 AI i 4 stvarne slike, iste za sve igrače,
        i svi ih ocjenjuju. Slika se ponovno koristi tek kad su iskorištene sve slike iste vrste (ciklus). Nove slike
        ulaze u ciklus koji je u tijeku.
      </p>
      {PILES.map(({ origin, label }) => {
        const n = pending.filter((p) => p.origin === origin).length;
        return (
          <div key={origin}>
            <label htmlFor={`up-${origin}`} className="mb-1 block font-semibold">
              {label}
            </label>
            <input
              key={inputKey}
              id={`up-${origin}`}
              type="file"
              multiple
              accept={TYPES.join(",")}
              onChange={(e) => pick(origin, e.target.files)}
              disabled={busy}
              className="input py-2"
            />
            {n > 0 && <p className="mt-1 text-sm text-muted">Spremno za učitavanje: {n}</p>}
          </div>
        );
      })}
      <p className="text-sm text-muted">JPEG, PNG ili WebP, do 10 MB po slici.</p>
      <div>
        <label htmlFor="up-cat" className="mb-1 block font-semibold">
          Kategorija (neobavezno)
        </label>
        <input id="up-cat" className="input" value={category} onChange={(e) => setCategory(e.target.value)} disabled={busy} />
      </div>
      {skippedAll.length > 0 && (
        <div role="status" className="text-sm text-yellow">
          <p className="font-semibold">
            <span aria-hidden="true">! </span>
            Preskočeno: {skippedAll.length}
          </p>
          <ul className="list-disc break-words pl-5">
            {skippedAll.map((s, i) => (
              <li key={i}>
                {s.name}: {s.reason}
              </li>
            ))}
          </ul>
        </div>
      )}
      {problem && (
        <p role="alert" className="font-semibold text-danger">
          <span aria-hidden="true">⚠ </span>
          {problem}
        </p>
      )}
      {progress && (
        <div role="status" aria-live="polite">
          <p>
            Učitano {progress.done} od {progress.total}… Ne zatvaraj stranicu.
          </p>
          <progress className="mt-1 h-3 w-full accent-teal" value={progress.done} max={progress.total} />
        </div>
      )}
      {okCount !== null && !busy && (
        <p role="status" className="text-ok">
          <span aria-hidden="true">✓ </span>
          Učitano: {okCount}
          {failures.length > 0 && `, neuspjelo: ${failures.length} (pritisni Učitaj za ponovni pokušaj)`}
        </p>
      )}
      {failures.map((f, i) => (
        <div key={i}>
          <p className="mb-1 break-words text-sm font-semibold">{f.name}</p>
          <ErrorText error={f.error} />
        </div>
      ))}
      <Button type="submit" loading={busy}>
        Učitaj {pending.length > 0 ? `(${pending.length})` : ""}
      </Button>
    </form>
  );
}

function imagesWord(n: number): string {
  const m10 = n % 10;
  const m100 = n % 100;
  if (m10 === 1 && m100 !== 11) return "sliku";
  if (m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14)) return "slike";
  return "slika";
}

function RemoveAll({ onDone }: { onDone: () => Promise<void> | void }) {
  const dash = useApi(() => api.bo.dashboard(), []);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [result, setResult] = useState<{ removed: number; drafts_deleted: number } | null>(null);
  const total = dash.data ? dash.data.pool.ai_total + dash.data.pool.real_total : null;

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      const r = await api.bo.removeAllContents();
      setResult(r);
      setOpen(false);
      await Promise.all([onDone(), dash.reload()]);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="rm-all" className="card space-y-3 border-danger">
      <h2 id="rm-all" className="text-lg font-bold">
        Zamjena svih slika
      </h2>
      <p className="text-sm text-muted">Uklanja svu zalihu odjednom, na primjer prije učitavanja novih slika.</p>
      {result && (
        <p role="status" className="text-ok">
          <span aria-hidden="true">✓ </span>
          Uklonjeno slika: {result.removed}, obrisanih pripremljenih dana: {result.drafts_deleted}.
        </p>
      )}
      {!open && error ? <ErrorText error={error} /> : null}
      <Button
        variant="danger"
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
        disabled={total === null || total === 0}
      >
        Ukloni sve slike
      </Button>
      <Modal
        open={open}
        onClose={() => !busy && setOpen(false)}
        title="Ukloniti sve slike?"
        actions={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)} disabled={busy}>
              Odustani
            </Button>
            <Button variant="danger" onClick={confirm} loading={busy}>
              Ukloni sve slike
            </Button>
          </>
        }
      >
        <p>
          Ukloniti sve slike ({total} {imagesWord(total ?? 0)})?
        </p>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm">
          <li>Pripremljeni dani koji još nisu počeli bit će obrisani.</li>
          <li>Izazov koji je otvoren igra se do kraja, sa svojim slikama.</li>
          <li>Prošli rezultati ostaju.</li>
        </ul>
        {error ? (
          <div className="mt-3">
            <ErrorText error={error} />
          </div>
        ) : null}
      </Modal>
    </section>
  );
}

function EditModal({ item, onClose, onSaved }: { item: BoContent | null; onClose: () => void; onSaved: () => void }) {
  return item ? <EditForm key={item.id} item={item} onClose={onClose} onSaved={onSaved} /> : null;
}
function EditForm({ item, onClose, onSaved }: { item: BoContent; onClose: () => void; onSaved: () => void }) {
  const [title, setTitle] = useState(item.title);
  const [category, setCategory] = useState(item.category);
  const [origin, setOrigin] = useState<Origin>(item.origin);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.bo.updateContent(item.id, { title, category, origin });
      onSaved();
      onClose();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      open
      onClose={onClose}
      title="Uredi sadržaj"
      actions={
        <>
          <Button variant="secondary" onClick={onClose}>
            Odustani
          </Button>
          <Button onClick={save} loading={busy}>
            Spremi
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <img src={item.image_url} alt={item.title || "Sadržaj"} className="mx-auto max-h-48 rounded-xl" />
        <div>
          <label htmlFor="ed-title" className="mb-1 block font-semibold">
            Naslov
          </label>
          <input id="ed-title" className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div>
          <label htmlFor="ed-cat" className="mb-1 block font-semibold">
            Kategorija
          </label>
          <input id="ed-cat" className="input" value={category} onChange={(e) => setCategory(e.target.value)} />
        </div>
        <OriginRadios name="ed-origin" value={origin} onChange={setOrigin} />
        <p className="text-sm text-muted">Promjena podrijetla nije moguća nakon korištenja u pokrenutom izazovu.</p>
        <ErrorText error={error} />
      </div>
    </Modal>
  );
}

export function ContentManager() {
  const [origin, setOrigin] = useState<Origin | "">("");
  const [removed, setRemoved] = useState(false);
  const [unused, setUnused] = useState(false);
  const { data, error, loading, reload } = useApi(
    () => api.bo.contents({ origin: origin || undefined, include_removed: removed, unused: unused || undefined }),
    [origin, removed, unused],
  );
  const [editing, setEditing] = useState<BoContent | null>(null);
  const [removing, setRemoving] = useState<BoContent | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);

  async function doRemove() {
    if (!removing) return;
    setBusy(true);
    setActionError(null);
    try {
      await api.bo.removeContent(removing.id);
      setRemoving(null);
      await reload();
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">Sadržaj</h1>
      <Uploader onUploaded={reload} />

      <section aria-labelledby="lst" className="space-y-4">
        <h2 id="lst" className="text-lg font-bold">
          Sav sadržaj
        </h2>
        <div className="flex flex-wrap items-center gap-4">
          <div>
            <label htmlFor="f-origin" className="mr-2 font-semibold">
              Podrijetlo
            </label>
            <select
              id="f-origin"
              className="input !w-auto"
              value={origin}
              onChange={(e) => setOrigin(e.target.value as Origin | "")}
            >
              <option value="">Sve</option>
              <option value="ai">AI</option>
              <option value="real">Stvarno</option>
            </select>
          </div>
          <button
            type="button"
            aria-pressed={unused}
            onClick={() => setUnused((u) => !u)}
            className={`inline-flex min-h-12 items-center gap-2 rounded-full border-2 px-4 font-semibold ${
              unused ? "border-teal bg-navy-600 text-teal-300" : "border-navy-500 text-ink"
            }`}
          >
            <span aria-hidden="true">{unused ? "✓" : "○"}</span>
            Neiskorištene
          </button>
          <label className="flex min-h-12 items-center gap-2">
            <input
              type="checkbox"
              className="h-5 w-5 accent-teal"
              checked={removed}
              onChange={(e) => setRemoved(e.target.checked)}
            />
            Prikaži uklonjene
          </label>
        </div>
        {actionError ? <ErrorText error={actionError} /> : null}
        {loading && !data ? (
          <LoadingScreen fullScreen={false} />
        ) : error && !data ? (
          <ErrorMessage error={error} onRetry={reload} />
        ) : data && data.length === 0 ? (
          <p className="text-muted">Nema sadržaja.</p>
        ) : (
          <ul className="grid grid-cols-2 gap-3">
            {data?.map((c) => (
              <li key={c.id} className={`card flex flex-col gap-2 !p-2 ${c.is_removed ? "opacity-70" : ""}`}>
                <img src={c.image_url} alt={c.title || `Sadržaj ${c.id}`} loading="lazy" className="aspect-square w-full rounded-lg object-cover" />
                <div className="flex flex-wrap gap-1">
                  <StatusBadge tone={c.origin === "ai" ? "info" : "success"} icon={c.origin === "ai" ? "AI" : "★"}>
                    {ORIGIN_LABEL[c.origin]}
                  </StatusBadge>
                  {!c.is_removed && (
                    <StatusBadge tone={c.served ? "neutral" : "success"} icon={c.served ? "✓" : "○"}>
                      {c.served ? "Iskorišteno u ciklusu" : "Slobodno u ciklusu"}
                    </StatusBadge>
                  )}
                  {c.is_removed && <StatusBadge tone="danger">Uklonjeno</StatusBadge>}
                </div>
                <p className="truncate text-sm font-semibold" title={c.title}>
                  {c.title || "(bez naslova)"}
                </p>
                <p className="text-xs text-muted">
                  {c.category || "bez kategorije"} · {fmtDate(c.created_at)} · u izazovima: {c.used_in_count}
                </p>
                {!c.is_removed && (
                  <div className="mt-auto flex gap-2">
                    <Button variant="secondary" className="!min-h-12 flex-1 !px-2" onClick={() => setEditing(c)}>
                      Uredi
                    </Button>
                    <Button
                      variant="danger"
                      className="!min-h-12 flex-1 !px-2"
                      onClick={() => {
                        setActionError(null);
                        setRemoving(c);
                      }}
                    >
                      Ukloni
                    </Button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <EditModal item={editing} onClose={() => setEditing(null)} onSaved={reload} />
      <Modal
        open={removing !== null}
        onClose={() => !busy && setRemoving(null)}
        title="Ukloniti sadržaj?"
        actions={
          <>
            <Button variant="secondary" onClick={() => setRemoving(null)} disabled={busy}>
              Odustani
            </Button>
            <Button variant="danger" onClick={doRemove} loading={busy}>
              Ukloni
            </Button>
          </>
        }
      >
        <p>Sadržaj „{removing?.title || removing?.id}“ bit će uklonjen (meko brisanje) i neće se moći koristiti u novim izazovima.</p>
        {actionError ? (
          <div className="mt-3">
            <ErrorText error={actionError} />
          </div>
        ) : null}
      </Modal>

      <RemoveAll onDone={reload} />

      <ReportsList onContentChanged={reload} />
    </div>
  );
}
