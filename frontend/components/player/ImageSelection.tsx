"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { ChallengeOption, Submission } from "@/lib/types";
import { Button, ButtonLink } from "@/components/shared/Button";
import { ImageCard } from "@/components/shared/ImageCard";
import { Modal } from "@/components/shared/Modal";
import { StatusBadge } from "@/components/shared/StatusBadge";

/* eslint-disable @next/next/no-img-element */
export function ImageSelection({
  challengeId,
  options,
  onSubmitted,
}: {
  challengeId: number;
  options: ChallengeOption[];
  onSubmitted: (s: Submission) => void | Promise<void>;
}) {
  const [selected, setSelected] = useState<number | null>(null);
  const [zoom, setZoom] = useState<ChallengeOption | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [closed, setClosed] = useState(false);
  const chosen = options.find((o) => o.id === selected) ?? null;

  async function submit() {
    if (!chosen || sending) return;
    setSending(true);
    setError(null);
    try {
      const sub = await api.submit(challengeId, chosen.id);
      setConfirm(false);
      await onSubmitted(sub);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Slanje nije uspjelo.");
      if (e instanceof ApiError && e.status === 400) setClosed(true);
      setConfirm(false);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <p className="card border-teal" role="note">
        Sve slike su generirane umjetnom inteligencijom — odaberi onu za koju misliš da će najlakše zavarati većinu.
      </p>
      {error && (
        <div role="alert" className="card flex flex-col gap-3 border-danger font-semibold text-danger">
          <p>
            <span aria-hidden="true">⚠ </span>
            {error}
          </p>
          {closed && <ButtonLink href="/pocetna" variant="secondary">Natrag na početnu</ButtonLink>}
        </div>
      )}
      <ul className="grid grid-cols-2 gap-3">
        {options.map((o, i) => (
          <li key={o.id} className="flex flex-col gap-2">
            <ImageCard
              src={o.image_url}
              alt={`AI slika ${i + 1}`}
              selected={selected === o.id}
              ariaPressed={selected === o.id}
              ariaLabel={`Odaberi sliku ${i + 1}`}
              onClick={() => setSelected(o.id)}
              overlay={selected === o.id ? <StatusBadge tone="info" icon="✓">Odabrano</StatusBadge> : undefined}
            />
            <Button variant="secondary" fullWidth onClick={() => setZoom(o)} aria-label={`Povećaj sliku ${i + 1}`}>
              <span aria-hidden="true">🔍</span> Povećaj
            </Button>
          </li>
        ))}
      </ul>
      <Button fullWidth disabled={!chosen} onClick={() => setConfirm(true)}>
        Potvrdi odabir
      </Button>

      <Modal open={!!zoom} onClose={() => setZoom(null)} title="Povećana slika">
        {zoom && <img src={zoom.image_url} alt="AI slika, povećano" className="w-full rounded-xl" />}
      </Modal>

      <Modal
        open={confirm}
        onClose={() => !sending && setConfirm(false)}
        title="Potvrdi odabir"
        actions={
          <>
            <Button variant="secondary" onClick={() => setConfirm(false)} disabled={sending}>Odustani</Button>
            <Button onClick={submit} loading={sending}>Potvrdi</Button>
          </>
        }
      >
        {chosen && <img src={chosen.image_url} alt="Odabrana slika" className="w-full rounded-xl" />}
        <p className="mt-3 font-semibold text-yellow">Odabir je konačan.</p>
      </Modal>
    </div>
  );
}
