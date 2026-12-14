"use client";
/* eslint-disable @next/next/no-img-element */
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { RevealItem } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Button, ButtonLink } from "@/components/shared/Button";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { formatDate } from "@/components/player/format";

const DECISION: Record<string, string> = {
  accepted: "Propušteno u feed",
  rejected: "Zaustavljeno",
  no_majority: "Bez većine",
  pending: "Bez većine",
};

function ItemCard({ it }: { it: RevealItem }) {
  return (
    <li className={`card flex flex-col gap-2 ${it.i_submitted ? "border-2 border-yellow" : ""}`}>
      <img src={it.image_url} alt={it.origin === "ai" ? "AI-generirana slika" : "Stvarna slika"} className="aspect-square w-full rounded-xl object-cover" loading="lazy" />
      <div className="flex flex-wrap gap-2">
        {it.origin === "ai" ? (
          <StatusBadge tone="info" icon="🤖">AI-generirano</StatusBadge>
        ) : (
          <StatusBadge tone="success" icon="📷">Stvarno</StatusBadge>
        )}
        {it.i_submitted && <StatusBadge tone="points" icon="★">Tvoj odabir</StatusBadge>}
      </div>
      <p className="font-semibold">{DECISION[it.decision] ?? it.decision}</p>
      <p className="text-sm text-muted">
        Propusti: {it.accept_count} · Zaustavi: {it.reject_count}
        {it.origin === "ai" && it.submitted_by_count > 0 && ` · Odabrali: ${it.submitted_by_count}`}
      </p>
      {it.my_vote && (
        <p className="text-sm">
          Tvoj glas: {it.my_vote === "accept" ? "Propusti u feed" : "Zaustavi objavu"}{" "}
          {it.my_vote_correct === true && <span className="font-bold text-ok">✓ Točno</span>}
          {it.my_vote_correct === false && <span className="font-bold text-danger">✗ Netočno</span>}
        </p>
      )}
    </li>
  );
}

function Section({ title, items, id }: { title: string; items: RevealItem[]; id: string }) {
  if (items.length === 0) return null;
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="text-lg font-bold text-yellow">{title}</h2>
      <ul className="grid grid-cols-1 gap-3 min-[480px]:grid-cols-2">
        {items.map((it) => <ItemCard key={it.item_id} it={it} />)}
      </ul>
    </section>
  );
}

export function RevealPage({ id }: { id: number }) {
  const { data, error, loading, reload } = useApi(() => api.reveal(id), [id]);
  const [shareMsg, setShareMsg] = useState<string | null>(null);
  useEffect(() => {
    void api.trackEvent("reveal_view", id).catch(() => {});
  }, [id]);

  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) return <ErrorMessage error={error} onRetry={reload} />;
  if (!data) return null;
  const { items, my_points: p } = data;

  async function share() {
    const text = `Osvojio/la sam ${p.total} bodova u OnEye izazovu!`;
    try {
      if (typeof navigator.share === "function") {
        await navigator.share({ title: "OnEye", text, url: window.location.origin });
      } else {
        await navigator.clipboard.writeText(`${text} ${window.location.origin}`);
        setShareMsg("Tekst je kopiran.");
      }
    } catch (e) {
      if (!(e instanceof DOMException && e.name === "AbortError")) setShareMsg("Dijeljenje nije uspjelo.");
    }
  }

  return (
    <div className="flex flex-col gap-5">
      <header>
        <h1 className="text-2xl font-bold">Rezultati</h1>
        <p className="text-muted">{data.challenge.title} · {formatDate(data.challenge.date)}</p>
      </header>

      <section className="card" aria-labelledby="pts-h">
        <h2 id="pts-h" className="sr-only">Tvoji bodovi</h2>
        <div className="grid grid-cols-3 gap-2 text-center">
          <div><div className="text-3xl font-extrabold text-yellow">{p.player}</div><div className="text-sm text-muted">igrač</div></div>
          <div><div className="text-3xl font-extrabold text-yellow">{p.juror}</div><div className="text-sm text-muted">porota</div></div>
          <div><div className="text-3xl font-extrabold text-yellow">{p.total}</div><div className="text-sm text-muted">ukupno</div></div>
        </div>
        <div className="mt-3">
          <Button variant="yellow" fullWidth onClick={share}>Podijeli rezultat</Button>
          {shareMsg && <p role="status" className="mt-2 text-sm text-muted">{shareMsg}</p>}
        </div>
      </section>

      <Section id="fooled-h" title="Zavarali su porotu" items={items.filter((i) => i.origin === "ai" && i.decision === "accepted")} />
      <Section id="unfair-h" title="Nepravedno zaustavljeno" items={items.filter((i) => i.origin === "real" && i.decision === "rejected")} />
      <Section id="feed-h" title="Zajednički feed" items={items.filter((i) => i.decision === "accepted")} />
      <Section id="all-h" title="Sve slike" items={items} />

      <ButtonLink href="/poredak" variant="secondary">Poredak</ButtonLink>
    </div>
  );
}
