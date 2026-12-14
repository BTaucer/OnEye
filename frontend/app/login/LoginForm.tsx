"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { useApi } from "@/lib/use-api";
import type { Me } from "@/lib/types";
import { Button } from "@/components/shared/Button";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { Logo } from "@/components/shared/Logo";
import { LoadingScreen } from "@/components/shared/LoadingScreen";

type GoogleId = {
  initialize: (o: { client_id: string; callback: (r: { credential: string }) => void }) => void;
  renderButton: (el: HTMLElement, o: Record<string, unknown>) => void;
};
declare global {
  interface Window {
    google?: { accounts: { id: GoogleId } };
  }
}

const GSI_SRC = "https://accounts.google.com/gsi/client";

export function LoginForm() {
  const router = useRouter();
  const { me, setMe } = useMe();
  const config = useApi(() => api.authConfig(), []);
  const [invite, setInvite] = useState("");
  const [email, setEmail] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const inviteRef = useRef("");
  const btnRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    inviteRef.current = invite;
  }, [invite]);

  useEffect(() => {
    if (me) router.replace(me.has_consented ? (me.is_staff ? "/admin" : "/pocetna") : "/privola");
  }, [me, router]);

  const done = useCallback(
    (m: Me) => {
      setMe(m);
      router.replace(m.has_consented ? (m.is_staff ? "/admin" : "/pocetna") : "/privola");
    },
    [router, setMe],
  );

  const clientId = config.data?.google_client_id ?? null;
  useEffect(() => {
    if (!clientId) return;
    function init() {
      const g = window.google?.accounts.id;
      if (!g || !btnRef.current) return;
      g.initialize({
        client_id: clientId!,
        callback: async ({ credential }) => {
          setError(null);
          setBusy(true);
          try {
            done(await api.googleLogin(credential, inviteRef.current.trim()));
          } catch (e) {
            setError(e instanceof ApiError ? e.message : "Prijava nije uspjela.");
            setBusy(false);
          }
        },
      });
      g.renderButton(btnRef.current, {
        theme: "filled_blue",
        size: "large",
        text: "signin_with",
        locale: "hr",
        width: 280,
      });
    }
    if (window.google?.accounts) {
      init();
      return;
    }
    let script = document.querySelector<HTMLScriptElement>(`script[src="${GSI_SRC}"]`);
    if (!script) {
      script = document.createElement("script");
      script.src = GSI_SRC;
      script.async = true;
      document.head.appendChild(script);
    }
    script.addEventListener("load", init);
    return () => script?.removeEventListener("load", init);
  }, [clientId, done]);

  async function onDevLogin(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      done(await api.devLogin(email.trim(), invite.trim()));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Prijava nije uspjela.");
      setBusy(false);
    }
  }

  if (config.loading) return <LoadingScreen />;

  const cfg = config.data;
  return (
    <main className="container-app flex min-h-dvh flex-col items-center justify-center gap-6 py-10">
      <Logo size={80} />
      <h1 className="text-3xl font-bold">Prijava</h1>
      {config.error && <ErrorMessage error={config.error} onRetry={config.reload} />}
      {cfg && (
        <div className="flex w-full max-w-sm flex-col gap-6">
          {cfg.invite_required && (
            <div>
              <label htmlFor="invite" className="mb-1 block font-semibold">
                Pozivni kod
              </label>
              <input
                id="invite"
                className="input"
                value={invite}
                onChange={(e) => setInvite(e.target.value)}
                autoComplete="off"
                aria-describedby="invite-help"
              />
              <p id="invite-help" className="mt-1 text-sm text-muted">
                Potreban je samo za prvu prijavu (novi račun).
              </p>
            </div>
          )}
          {cfg.google_client_id && (
            <div className="flex flex-col items-center gap-2" aria-busy={busy}>
              <div ref={btnRef} className="min-h-11" />
              <p className="text-sm text-muted">Prijava se obavlja putem Google računa.</p>
            </div>
          )}
          {cfg.dev_login_enabled && (
            <form onSubmit={onDevLogin} className="card flex flex-col gap-3">
              <h2 className="font-bold text-yellow">Razvojna prijava</h2>
              <label htmlFor="email" className="font-semibold">
                E-pošta
              </label>
              <input
                id="email"
                type="email"
                required
                className="input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
              />
              <Button type="submit" loading={busy} fullWidth>
                Prijavi se
              </Button>
            </form>
          )}
          {!cfg.google_client_id && !cfg.dev_login_enabled && (
            <p role="alert" className="card">
              Prijava trenutno nije dostupna.
            </p>
          )}
          {error && (
            <p role="alert" className="font-semibold text-danger">
              <span aria-hidden="true">⚠ </span>
              {error}
            </p>
          )}
        </div>
      )}
      <Link href="/" className="inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4">
        Natrag
      </Link>
    </main>
  );
}
