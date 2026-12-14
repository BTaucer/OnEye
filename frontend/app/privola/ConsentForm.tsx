"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { AuthGuard } from "@/components/shared/AuthGuard";
import { Button } from "@/components/shared/Button";
import { Logo } from "@/components/shared/Logo";

function Inner() {
  const router = useRouter();
  const { me, setMe, logout } = useMe();
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (me?.has_consented) router.replace(me.is_staff ? "/admin" : "/pocetna");
  }, [me, router]);

  async function accept() {
    setBusy(true);
    setError(null);
    try {
      const m = await api.consent();
      setMe(m);
      router.replace(m.is_staff ? "/admin" : "/pocetna");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Privolu nije moguće spremiti.");
      setBusy(false);
    }
  }

  return (
    <main className="container-app flex min-h-dvh flex-col gap-5 py-8">
      <Logo size={56} withWordmark />
      <h1 className="text-2xl font-bold">Privola za sudjelovanje</h1>
      <div className="card prose-info">
        <p>
          OnEye je dobrovoljni studentski eksperiment (kolegij „Društvene mreže”). Prikupljamo e-adresu i
          nadimak, tvoje odabire, glasove i bodove te osnovnu aktivnost u aplikaciji. Analiza se provodi
          na pseudonimiziranim podacima, a ne prikupljamo posebne kategorije podataka. Račun i osobne
          podatke možeš obrisati u bilo kojem trenutku.
        </p>
        <p className="mt-3">
          <Link href="/o-eksperimentu" className="text-teal-300 underline underline-offset-4">
            Pročitaj više o eksperimentu
          </Link>{" "}
          ·{" "}
          <Link href="/pravila" className="text-teal-300 underline underline-offset-4">
            Pravila igre
          </Link>
        </p>
      </div>
      <label className="flex min-h-12 cursor-pointer items-start gap-3">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => setChecked(e.target.checked)}
          className="mt-1 h-6 w-6 shrink-0 accent-teal"
        />
        <span>
          Pročitao/la sam informacije i dobrovoljno pristajem na sudjelovanje u eksperimentu i obradu
          navedenih podataka.
        </span>
      </label>
      {error && (
        <p role="alert" className="font-semibold text-danger">
          <span aria-hidden="true">⚠ </span>
          {error}
        </p>
      )}
      <Button onClick={accept} disabled={!checked} loading={busy} fullWidth>
        Prihvaćam
      </Button>
      <Button
        variant="ghost"
        onClick={async () => {
          await logout();
          router.replace("/");
        }}
      >
        Ne pristajem – odjava
      </Button>
    </main>
  );
}

export function ConsentForm() {
  return (
    <AuthGuard allowUnconsented>
      <Inner />
    </AuthGuard>
  );
}
