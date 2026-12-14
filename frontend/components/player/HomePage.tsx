"use client";
import Link from "next/link";
import { useToday } from "@/lib/today";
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
  const { step, challenge: ch, next_challenge: next, my_submission: sub } = data;
  switch (step.key) {
    case "select":
      return {
        icon: "🖼️",
        title: "Odaberi sliku",
        text: "Od ponuđenih AI slika odaberi onu koja najviše izgleda kao prava fotografija.",
        action: { href: "/izazov", label: "Odaberi sliku" },
      };
    case "wait_voting":
      return {
        icon: "✅",
        title: "Slika je odabrana ✓",
        text: `Porota danas glasa o slikama. Rezultati večeras u ${fmtTime(ch?.voting_ends_at)}.`,
      };
    case "jury":
      return {
        icon: "⚖️",
        title: "Danas si u poroti",
        text: "Za svaku sliku odluči: propustiti je u feed ili zaustaviti.",
        action: { href: "/porota", label: "Glasaj" },
        note: data.jury_progress ? `${data.jury_progress.voted}/${data.jury_progress.total}` : undefined,
      };
    case "wait_results": {
      const at = fmtTime(step.deadline ?? ch?.voting_ends_at);
      return {
        icon: "⏳",
        title: "Gotovo za danas",
        text: sub ? `Rezultati večeras u ${at}.` : `Danas nisi odabrao/la sliku. Rezultati večeras u ${at}.`,
      };
    }
    case "results": {
      const id = ch?.status === "revealed" ? ch.id : data.last_revealed_challenge_id;
      return {
        icon: "🎉",
        title: "Rezultati su objavljeni!",
        text: "Pogledaj koje su slike bile AI, a koje stvarne, i koliko si bodova osvojio/la.",
        action: id != null ? { href: `/otkrivanje/${id}`, label: "Pogledaj rezultate" } : undefined,
      };
    }
    case "upcoming": {
      const when = step.deadline ?? next?.selection_starts_at;
      return {
        icon: "📅",
        title: "Novi izazov uskoro",
        text: when
          ? `Sljedeći izazov počinje ${dayWord(when)} u ${fmtTime(when)}.`
          : "Sljedeći izazov počinje uskoro.",
      };
    }
    case "admin":
      return { icon: "🛠️", title: "Admin", text: "Upravljanje igrom.", action: { href: "/admin", label: "Otvori admin" } };
    default:
      return { icon: "🌙", title: "Trenutno nema izazova", text: "Javit ćemo se s novim izazovom." };
  }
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
        <span aria-hidden="true" className="text-5xl leading-none">{c.icon}</span>
        <h2 id="home-h" className="text-xl font-bold">{c.title}</h2>
        <p className="text-ink">{c.text}</p>
        {c.note && <p className="text-sm font-semibold text-muted">{c.note}</p>}
        {c.action && (
          <ButtonLink href={c.action.href} fullWidth>
            {c.action.label}
          </ButtonLink>
        )}
      </section>

      <div className="flex flex-col items-center">
        <Link href="/poredak" className="inline-flex min-h-12 items-center text-ink underline underline-offset-4">
          Tvoji bodovi: {data.total_points}
          {data.rank != null && ` · ${data.rank}. mjesto`}
        </Link>
        <Link href="/pravila" className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4">
          Kako se igra?
        </Link>
      </div>
    </div>
  );
}
