"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import type { ChallengeStatus } from "@/lib/types";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { ErrorText } from "./helpers";

const STEPS: Partial<
  Record<ChallengeStatus, { label: string; text: string; run: (id: number) => Promise<unknown> }>
> = {
  draft: {
    label: "Pokreni odabir",
    text: "Igrači će odmah vidjeti AI slike i moći birati. Izazov se više neće moći uređivati.",
    run: (id) => api.bo.openChallenge(id),
  },
  selection: {
    label: "Pokreni glasanje",
    text: "Odabir se zatvara, sastavlja se i miješa skup za žiri te se automatski dodjeljuje žiri. Ovo se ne može poništiti.",
    run: (id) => api.bo.startVoting(id),
  },
  voting: {
    label: "Zaključi krug",
    text: "Glasanje se zatvara, boduje se i otkriva podrijetlo slika. Ovo se ne može poništiti.",
    run: (id) => api.bo.closeChallenge(id),
  },
};

/** The single next lifecycle action for a challenge, behind a confirm modal. */
export function LifecycleButtons({
  id,
  status,
  onDone,
}: {
  id: number;
  status: ChallengeStatus;
  onDone: () => void;
}) {
  const step = STEPS[status];
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  if (!step) return <p className="text-muted">Krug je zaključen, nema daljnjih radnji.</p>;

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      await step!.run(id);
      setOpen(false);
      onDone();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Button
        onClick={() => {
          setError(null);
          setOpen(true);
        }}
      >
        {step.label}
      </Button>
      <Modal
        open={open}
        onClose={() => !busy && setOpen(false)}
        title={`${step.label}?`}
        actions={
          <>
            <Button variant="secondary" onClick={() => setOpen(false)} disabled={busy}>
              Odustani
            </Button>
            <Button onClick={confirm} loading={busy}>
              Potvrdi
            </Button>
          </>
        }
      >
        <p>{step.text}</p>
        {error ? (
          <div className="mt-3">
            <ErrorText error={error} />
          </div>
        ) : null}
      </Modal>
    </>
  );
}
