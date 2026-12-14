import Link from "next/link";
import { Logo } from "./Logo";

/** Shell for public info pages (rules, experiment): header with logo + back link. */
export function InfoPage({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-14 items-center justify-between border-b border-navy-500 px-4">
        <Link href="/" aria-label="OnEye – naslovnica">
          <Logo size={36} withWordmark />
        </Link>
        <Link href="/" className="inline-flex min-h-12 items-center px-2 text-teal-300 underline underline-offset-4">
          Natrag
        </Link>
      </header>
      <main className="container-app flex-1 py-6 pb-24">
        <h1 className="text-2xl font-bold">{title}</h1>
        <div className="prose-info mt-2">{children}</div>
      </main>
    </div>
  );
}
