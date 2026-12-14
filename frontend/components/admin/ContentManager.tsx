"use client";
/* eslint-disable @next/next/no-img-element */
import { useRef, useState } from "react";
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

function Uploader({ onUploaded }: { onUploaded: () => void }) {
  const [files, setFiles] = useState<File[]>([]);
  const [origin, setOrigin] = useState<Origin | "">("");
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [failures, setFailures] = useState<{ name: string; error: unknown }[]>([]);
  const [okCount, setOkCount] = useState<number | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const busy = progress !== null;

  function pick(list: FileList | null) {
    setProblem(null);
    setOkCount(null);
    const arr = Array.from(list ?? []);
    const bad = arr.find((f) => !TYPES.includes(f.type));
    if (bad) return setProblem(`„${bad.name}“ nije JPEG, PNG ili WebP.`), setFiles([]);
    const big = arr.find((f) => f.size > MAX_BYTES);
    if (big) return setProblem(`„${big.name}“ je veća od 10 MB.`), setFiles([]);
    setFiles(arr);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!origin) return setProblem("Odaberi podrijetlo (AI ili Stvarno).");
    if (files.length === 0) return setProblem("Odaberi barem jednu sliku.");
    setProblem(null);
    setFailures([]);
    setOkCount(null);
    const fails: { name: string; error: unknown }[] = [];
    let ok = 0;
    for (let i = 0; i < files.length; i++) {
      setProgress({ done: i, total: files.length });
      const f = files[i];
      const t = files.length === 1 && title.trim() ? title.trim() : title.trim() ? `${title.trim()} ${i + 1}` : f.name.replace(/\.[^.]+$/, "");
      try {
        await api.bo.createContent({ image: f, origin, title: t, category: category.trim() });
        ok++;
      } catch (err) {
        fails.push({ name: f.name, error: err });
      }
    }
    setProgress(null);
    setFailures(fails);
    setOkCount(ok);
    setFiles(fails.length ? files.filter((f) => fails.some((x) => x.name === f.name)) : []);
    if (!fails.length && inputRef.current) inputRef.current.value = "";
    if (ok) onUploaded();
  }

  return (
    <form onSubmit={submit} className="card space-y-4" aria-labelledby="upl">
      <h2 id="upl" className="text-lg font-bold">
        Dodaj sadržaj
      </h2>
      <div>
        <label htmlFor="up-file" className="mb-1 block font-semibold">
          Slika (JPEG, PNG ili WebP, do 10 MB; može više odjednom)
        </label>
        <input
          id="up-file"
          ref={inputRef}
          type="file"
          multiple
          accept="image/jpeg,image/png,image/webp"
          onChange={(e) => pick(e.target.files)}
          disabled={busy}
          className="input py-2"
        />
        {files.length > 0 && <p className="mt-1 text-sm text-muted">Odabrano datoteka: {files.length}</p>}
      </div>
      <OriginRadios name="up-origin" value={origin} onChange={setOrigin} />
      <div className="grid gap-3">
        <div>
          <label htmlFor="up-title" className="mb-1 block font-semibold">
            Naslov {files.length > 1 && <span className="font-normal text-muted">(prefiks; prazno = ime datoteke)</span>}
          </label>
          <input id="up-title" className="input" value={title} onChange={(e) => setTitle(e.target.value)} />
        </div>
        <div>
          <label htmlFor="up-cat" className="mb-1 block font-semibold">
            Kategorija
          </label>
          <input id="up-cat" className="input" value={category} onChange={(e) => setCategory(e.target.value)} />
        </div>
      </div>
      {problem && (
        <p role="alert" className="font-semibold text-danger">
          <span aria-hidden="true">⚠ </span>
          {problem}
        </p>
      )}
      {progress && (
        <div role="status" aria-live="polite">
          <p>
            Učitavanje {progress.done + 1} od {progress.total}…
          </p>
          <progress className="mt-1 h-3 w-full accent-teal" value={progress.done} max={progress.total} />
        </div>
      )}
      {okCount !== null && !busy && (
        <p role="status" className="text-ok">
          <span aria-hidden="true">✓ </span>
          Učitano: {okCount}
          {failures.length > 0 && `, neuspjelo: ${failures.length}`}
        </p>
      )}
      {failures.map((f) => (
        <div key={f.name}>
          <p className="mb-1 text-sm font-semibold">{f.name}</p>
          <ErrorText error={f.error} />
        </div>
      ))}
      <Button type="submit" loading={busy}>
        Učitaj {files.length > 1 ? `(${files.length})` : ""}
      </Button>
    </form>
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

      <ReportsList onContentChanged={reload} />
    </div>
  );
}
