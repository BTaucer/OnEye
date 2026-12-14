"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { VoteDecision } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Button, ButtonLink } from "@/components/shared/Button";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { Modal } from "@/components/shared/Modal";
import { ImageVotingCard } from "./ImageVotingCard";
import { VotingProgress } from "./VotingProgress";

function Notice({ text }: { text: string }) {
  return (
    <div className="card flex flex-col gap-3">
      <p>{text}</p>
      <ButtonLink href="/pocetna">Natrag na početnu</ButtonLink>
    </div>
  );
}

function Voting({ challengeId }: { challengeId: number }) {
  const { data, error, loading, reload } = useApi(() => api.jury(challengeId), [challengeId]);
  const [voted, setVoted] = useState<Record<number, VoteDecision>>({});
  const [sending, setSending] = useState(false);
  const [voteError, setVoteError] = useState<string | null>(null);
  const [announce, setAnnounce] = useState("");
  const [reporting, setReporting] = useState(false);
  const [reason, setReason] = useState("");
  const [reportMsg, setReportMsg] = useState<string | null>(null);
  const [reportBusy, setReportBusy] = useState(false);

  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) {
    if (error.status === 403 || error.status === 404 || error.status === 400)
      return <Notice text={error.message || "Trenutno ne možeš sudjelovati u poroti."} />;
    return <ErrorMessage error={error} onRetry={reload} />;
  }
  if (!data) return null;

  const isVoted = (id: number, mine: VoteDecision | null) => mine != null || id in voted;
  const doneCount = data.items.filter((i) => isVoted(i.item_id, i.my_vote)).length;
  const total = data.total || data.items.length;
  const current = data.items.find((i) => !isVoted(i.item_id, i.my_vote));
  const upcoming = data.items.filter((i) => i !== current && !isVoted(i.item_id, i.my_vote));
  const shownVoted = Math.max(doneCount, Math.min(data.voted, total));

  async function onVote(d: VoteDecision, confidence?: 1 | 2 | 3): Promise<boolean> {
    if (!current || sending) return false;
    setSending(true);
    setVoteError(null);
    try {
      await api.vote(challengeId, current.item_id, d, confidence);
      setVoted((v) => ({ ...v, [current.item_id]: d }));
      setAnnounce(`Glas zabilježen: ${d === "accept" ? "propušteno" : "zaustavljeno"}`);
      return true;
    } catch (e) {
      setVoteError(e instanceof ApiError ? e.message : "Glas nije spremljen.");
      if (e instanceof ApiError && e.status === 400) void reload();
      return false;
    } finally {
      setSending(false);
    }
  }

  async function sendReport() {
    if (!current || !reason.trim()) return;
    setReportBusy(true);
    try {
      await api.juryReport(challengeId, current.item_id, reason.trim());
      setReporting(false);
      setReason("");
      setReportMsg("Hvala, prijava je poslana.");
    } catch (e) {
      setReportMsg(e instanceof ApiError ? e.message : "Prijava nije poslana.");
    } finally {
      setReportBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <VotingProgress voted={current ? shownVoted : total} total={total} />
      <p className="sr-only" role="status" aria-live="polite">{announce}</p>
      {voteError && (
        <p role="alert" className="card border-danger font-semibold text-danger">
          <span aria-hidden="true">⚠ </span>
          {voteError}
        </p>
      )}
      {reportMsg && (
        <p role="status" className="card text-ink">
          {reportMsg}
        </p>
      )}
      {current ? (
        <ImageVotingCard
          key={current.item_id}
          imageUrl={current.image_url}
          nextImageUrl={upcoming[0]?.image_url}
          sending={sending}
          onVote={onVote}
          onReport={() => {
            setReportMsg(null);
            setReporting(true);
          }}
        />
      ) : (
        <div className="card flex flex-col gap-3 text-center" role="status">
          <h2 className="text-xl font-bold text-ok">
            <span aria-hidden="true">✓ </span>Gotovo, hvala!
          </h2>
          <p>Glasao/la si za sve slike. Rezultate vidiš kad glasanje završi.</p>
          <ButtonLink href="/pocetna">Natrag na početnu</ButtonLink>
        </div>
      )}
      <Modal
        open={reporting}
        onClose={() => setReporting(false)}
        title="Prijavi neprikladan sadržaj"
        actions={
          <>
            <Button variant="secondary" onClick={() => setReporting(false)}>Odustani</Button>
            <Button onClick={sendReport} loading={reportBusy} disabled={!reason.trim()}>Pošalji prijavu</Button>
          </>
        }
      >
        <label htmlFor="report-reason" className="mb-1 block text-sm">Razlog prijave</label>
        <textarea
          id="report-reason"
          className="input"
          rows={3}
          maxLength={500}
          value={reason}
          onChange={(e) => setReason(e.target.value)}
        />
      </Modal>
    </div>
  );
}

export function JuryPage() {
  const { data, error, loading, reload } = useApi(() => api.today(), []);
  let body;
  if (loading && !data) body = <LoadingScreen fullScreen={false} />;
  else if (error && !data) body = <ErrorMessage error={error} onRetry={reload} />;
  else if (!data?.challenge || data.challenge.status !== "voting")
    body = <Notice text="Glasanje trenutno nije otvoreno. Navrati kad porota krene." />;
  else if (!data.is_juror) body = <Notice text="Ovaj put nisi u poroti. Rezultate ćeš vidjeti nakon glasanja." />;
  else body = <Voting challengeId={data.challenge.id} />;
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-bold">Porota</h1>
      {body}
    </div>
  );
}
