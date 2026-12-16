"use client";
import { useEffect } from "react";
import { api } from "@/lib/api";
import { useToday } from "@/lib/today";
import { fmtTime, formatDate } from "@/lib/time";
import type { Today } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { JudgeStep } from "@/components/jury/JudgeStep";
import { ButtonLink } from "@/components/shared/Button";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ImageSelection } from "./ImageSelection";
import { MyResultView } from "./MyResultView";
import { StepTracker } from "./StepTracker";

function Notice({ title, text, href = "/pocetna", label = "Natrag na početnu" }: { title: string; text: string; href?: string; label?: string }) {
  return (
    <div className="card flex flex-col gap-3 text-center">
      <p className="font-bold">{title}</p>
      <p className="text-muted">{text}</p>
      <ButtonLink href={href}>{label}</ButtonLink>
    </div>
  );
}

function PickStep({ challengeId, onPicked }: { challengeId: number; onPicked: () => Promise<void> }) {
  const { data, error, loading, reload } = useApi(() => api.options(challengeId), [challengeId]);
  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) {
    if (error.status === 400 || error.status === 403 || error.status === 404)
      return (
        <div className="card flex flex-col gap-3" role="alert">
          <p>{error.message}</p>
          <ButtonLink href="/pocetna">Natrag na početnu</ButtonLink>
        </div>
      );
    return <ErrorMessage error={error} onRetry={reload} />;
  }
  return <ImageSelection challengeId={challengeId} options={data ?? []} onSubmitted={onPicked} />;
}

function Flow({ data, refresh }: { data: Today; refresh: () => Promise<void> }) {
  const { step, challenge } = data;
  switch (step.key) {
    case "vote":
    case "pick":
    case "done": {
      if (!challenge) return null;
      return (
        <>
          <StepTracker current={step.key === "vote" ? 1 : step.key === "pick" ? 2 : 3} />
          {step.key === "vote" && <JudgeStep challengeId={challenge.id} onAllJudged={refresh} />}
          {step.key === "pick" && (
            <>
              <h2 className="text-lg font-bold">Odaberi AI sliku</h2>
              <PickStep challengeId={challenge.id} onPicked={refresh} />
            </>
          )}
          {step.key === "done" && <MyResultView challengeId={challenge.id} />}
        </>
      );
    }
    case "results": {
      const id = challenge?.status === "revealed" ? challenge.id : data.last_revealed_challenge_id;
      return id != null ? (
        <Notice title="Rezultati su objavljeni" text="Ovaj izazov je završen." href={`/otkrivanje/${id}`} label="Pogledaj rezultate" />
      ) : (
        <Notice title="Ovaj izazov je završen" text="Novi izazov stiže uskoro." />
      );
    }
    case "upcoming": {
      const when = step.deadline ?? data.next_challenge?.opens_at ?? null;
      const t = fmtTime(when);
      return (
        <Notice
          title="Novi izazov uskoro"
          text={when ? `Sljedeći izazov počinje ${formatDate(when)}${t && t !== "00:00" ? ` u ${t}` : ""}.` : "Sljedeći izazov počinje uskoro."}
        />
      );
    }
    case "admin":
      return <Notice title="Administratori ne sudjeluju u igri" text="Igra je namijenjena igračima." href="/admin" label="Otvori admin" />;
    default:
      return <Notice title="Trenutno nema izazova" text="Novi izazov stiže uskoro." />;
  }
}

export function ChallengePage() {
  const shared = useToday();
  const { data, error, loading, reload } = useApi(() => api.today(), []);
  const id = data?.challenge?.id;
  const open = data?.challenge?.status === "open";
  useEffect(() => {
    if (id != null && open) void api.trackEvent("challenge_view", id).catch(() => {});
  }, [id, open]);

  /** Refetch our state and the shared one (home page, nav dot). */
  async function refresh() {
    await Promise.all([reload(), shared?.reload()]);
  }

  let body;
  if (loading && !data) body = <LoadingScreen fullScreen={false} />;
  else if (error && !data) body = <ErrorMessage error={error} onRetry={reload} />;
  else if (data) body = <Flow data={data} refresh={refresh} />;

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-2xl font-bold">Dnevni izazov</h1>
      {body}
    </div>
  );
}
