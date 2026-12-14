"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Submission } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { ButtonLink } from "@/components/shared/Button";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ImageSelection } from "./ImageSelection";
import { SubmissionConfirmation } from "./SubmissionConfirmation";

function Options({ id }: { id: number }) {
  const { data, error, loading, reload } = useApi(() => api.options(id), [id]);
  const [done, setDone] = useState<Submission | null>(null);
  if (done) return <SubmissionConfirmation imageUrl={done.image_url} fresh />;
  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) return <ErrorMessage error={error} onRetry={reload} />;
  return <ImageSelection challengeId={id} options={data ?? []} onSubmitted={setDone} />;
}

export function ChallengePage() {
  const { data, error, loading, reload } = useApi(() => api.today(), []);
  const id = data?.challenge?.id;
  useEffect(() => {
    if (id != null) void api.trackEvent("challenge_view", id).catch(() => {});
  }, [id]);

  let body;
  if (loading && !data) body = <LoadingScreen fullScreen={false} />;
  else if (error && !data) body = <ErrorMessage error={error} onRetry={reload} />;
  else if (!data?.challenge)
    body = (
      <div className="card text-center">
        <p className="font-bold">Novi izazov uskoro</p>
        <p className="text-muted">Trenutno nema aktivnog izazova.</p>
      </div>
    );
  else if (data.my_submission) body = <SubmissionConfirmation imageUrl={data.my_submission.image_url} />;
  else if (data.challenge.status !== "selection")
    body = (
      <div className="card flex flex-col gap-3">
        <p>
          {data.challenge.status === "voting"
            ? "Odabir slike je završen. Porota trenutno glasa."
            : "Odabir za ovaj izazov nije otvoren."}
        </p>
        <ButtonLink href="/pocetna">Natrag na početnu</ButtonLink>
      </div>
    );
  else body = <Options id={data.challenge.id} />;

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-bold">Dnevni izazov</h1>
      {body}
    </div>
  );
}
