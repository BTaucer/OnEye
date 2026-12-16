"use client";
import Link from "next/link";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import { useToday } from "@/lib/today";
import { StepTracker } from "./StepTracker";
import { addDays, fmtDayMonth, fmtTime, formatDate, isoToInput, todayYmd } from "@/lib/time";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ButtonLink } from "@/components/shared/Button";
import type { Today } from "@/lib/types";

type CardContent = {
  icon: string;
  title: string;
  text: string;
  action?: { href: string; label: string };
  note?: string;
  /** Step shown in the tracker; null hides it. */
  tracker: 1 | 2 | 3 | null;
};

/** "sutra", "danas" or "ponedjeljak, 15. 12." for an ISO datetime. */
function dayWord(iso: string): string {
  const ymd = isoToInput(iso).slice(0, 10);
  const today = todayYmd();
  if (ymd === today) return "danas";
  if (ymd === addDays(today, 1)) return "sutra";
  return new Intl.DateTimeFormat("hr-HR", { timeZone: "Europe/Zagreb", weekday: "long" }).format(new Date(iso)) +
    ` ${fmtDayMonth(iso)}`;
}

function content(data: Today): CardContent {
  const { step, challenge: ch, next_challenge: next, progress } = data;
  switch (step.key) {
    case "vote":
      return {
        icon: "⚖️",
        title: progress && progress.voted > 0 ? "Nastavi ocjenjivanje" : "Ocijeni slike",
        text: "Igraj kad želiš do ponoći. Za svaku sliku odluči: propustiti je u feed ili zaustaviti.",
        action: { href: "/izazov", label: progress && progress.voted > 0 ? "Nastavi" : "Igraj" },
        note: progress ? `Ocijenjeno ${progress.voted} od ${progress.total}` : undefined,
        tracker: 1,
      };
    case "pick":
      return {
        icon: "🖼️",
        title: "Odaberi AI sliku",
        text: "Sve slike si ocijenio/la. Odaberi AI sliku koja će najlakše zavarati druge. Igraj kad želiš do ponoći.",
        action: { href: "/izazov", label: "Odaberi sliku" },
        tracker: 2,
      };
    case "done":
      return {
        icon: "✅",
        title: "Gotovo za danas ✓",
        text: "Rezultati svih igrača stižu u ponoć.",
        tracker: 3,
      };
    case "results": {
      const id = ch?.status === "revealed" ? ch.id : data.last_revealed_challenge_id;
      return {
        icon: "🎉",
        title: "Rezultati su objavljeni!",
        text: "Pogledaj koje su slike bile AI, a koje stvarne, i koliko si bodova osvojio/la.",
        action: id != null ? { href: `/otkrivanje/${id}`, label: "Pogledaj rezultate" } : undefined,
        tracker: null,
      };
    }
    case "upcoming": {
      const when = step.deadline ?? next?.opens_at;
      const t = fmtTime(when);
      return {
        icon: "📅",
        title: "Novi izazov uskoro",
        text: when
          ? `Sljedeći izazov počinje ${dayWord(when)}${t && t !== "00:00" ? ` u ${t}` : ""}.`
          : "Sljedeći izazov počinje uskoro.",
        tracker: null,
      };
    }
    case "admin":
      return { icon: "🛠️", title: "Admin", text: "Upravljanje igrom.", action: { href: "/admin", label: "Otvori admin" }, tracker: null };
    default:
      return { icon: "🌙", title: "Trenutno nema izazova", text: "Javit ćemo se s novim izazovom.", tracker: null };
  }
}

/** Own score for today, shown once the player is done. */
function DoneScore({ challengeId }: { challengeId: number }) {
  const { data } = useApi(() => api.myResult(challengeId), [challengeId]);
  if (!data) return null;
  return <p className="text-lg font-bold text-yellow">{data.correct} od {data.total} točno</p>;
}

export function HomePage() {
  const ctx = useToday();
  if (!ctx) return null;
  const { data, error, loading, reload } = ctx;
  if (loading && !data) return <LoadingScreen fullScreen={false} />;
  if (error && !data) return <ErrorMessage error={error} onRetry={reload} />;
  if (!data) return null;
  const c = content(data);

  return (
    <div className="flex flex-col gap-4">
      <header>
        <h1 className="text-2xl font-bold">Početna</h1>
        <p className="mt-1 text-muted">{formatDate(data.challenge?.date ?? todayYmd())}</p>
      </header>

      <section className="card flex flex-col items-center gap-3 border-2 border-yellow py-6 text-center" aria-labelledby="home-h">
        {c.tracker && <StepTracker current={c.tracker} />}
        <span aria-hidden="true" className="text-5xl leading-none">{c.icon}</span>
        <h2 id="home-h" className="text-xl font-bold">{c.title}</h2>
        {data.step.key === "done" && data.challenge && <DoneScore challengeId={data.challenge.id} />}
        <p className="text-ink">{c.text}</p>
        {c.note && <p className="text-sm font-semibold text-muted">{c.note}</p>}
        {c.action && (
          <ButtonLink href={c.action.href} fullWidth>
            {c.action.label}
          </ButtonLink>
        )}
      </section>

      <div className="flex flex-col items-center">
        {data.last_revealed_challenge_id != null && data.step.key !== "results" && (
          <Link
            href={`/otkrivanje/${data.last_revealed_challenge_id}`}
            className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4"
          >
            Rezultati zadnjeg izazova
          </Link>
        )}
        <Link href="/poredak" className="inline-flex min-h-12 items-center text-ink underline underline-offset-4">
          Bodovi ukupno: {data.total_points}
          {data.rank != null && ` · ${data.rank}. mjesto ovaj mjesec`}
        </Link>
        <Link href="/pravila" className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4">
          Kako se igra?
        </Link>
      </div>
    </div>
  );
}
