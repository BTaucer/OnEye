import Link from "next/link";
import { Logo } from "@/components/shared/Logo";
import { ButtonLink } from "@/components/shared/Button";
import { RedirectIfSignedIn } from "./RedirectIfSignedIn";

export default function LandingPage() {
  return (
    <main className="container-app flex min-h-dvh flex-col items-center justify-center gap-8 py-10 text-center">
      <RedirectIfSignedIn />
      <Logo size={112} />
      <h1 className="text-4xl font-bold tracking-tight">OnEye</h1>
      <p className="max-w-md text-lg leading-relaxed">
        Svaki dan, kad ti odgovara, procijeni što bi smjelo proći u društveni feed, a što ne, pa odaberi
        AI sliku koja će po tvom mišljenju najbolje zavarati druge. Tko najbolje prepoznaje umjetno
        generirane objave?
      </p>
      <div className="flex w-full max-w-sm flex-col gap-3">
        <ButtonLink href="/login" fullWidth>
          Prijavi se putem Googlea
        </ButtonLink>
      </div>
      <nav aria-label="Informacije" className="flex flex-wrap justify-center gap-x-6 gap-y-1">
        <Link href="/pravila" className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4">
          Pravila igre
        </Link>
        <Link
          href="/o-eksperimentu"
          className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4"
        >
          O eksperimentu i privatnosti
        </Link>
      </nav>
    </main>
  );
}
