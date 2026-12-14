/* eslint-disable @next/next/no-img-element */
import { ButtonLink } from "@/components/shared/Button";

export function SubmissionConfirmation({ imageUrl, fresh }: { imageUrl?: string; fresh?: boolean }) {
  return (
    <div className="card flex flex-col gap-3 text-center" role="status">
      <h2 className="text-xl font-bold text-ok">
        <span aria-hidden="true">✓ </span>
        {fresh ? "Odabir je predan!" : "Već si odabrao/la sliku"}
      </h2>
      {imageUrl && (
        <img src={imageUrl} alt="Tvoja odabrana slika" className="mx-auto w-48 rounded-xl border-2 border-teal" />
      )}
      <p>Što slijedi: nakon završetka odabira porota glasa o svim slikama.</p>
      <p className="text-muted">Rezultate i bodove vidjet ćeš kad glasanje završi.</p>
      <div className="flex flex-col gap-3">
        <ButtonLink href="/pocetna">Početna</ButtonLink>
        <ButtonLink href="/poredak" variant="secondary">Poredak</ButtonLink>
      </div>
    </div>
  );
}
