"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import { useMe } from "@/lib/auth";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";

export function ProfileView() {
  const { me, setMe, logout } = useMe();
  const router = useRouter();
  const [nickname, setNickname] = useState(me?.nickname ?? "");
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [delError, setDelError] = useState<string | null>(null);

  if (!me) return null;

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setMsg(null);
    try {
      setMe(await api.updateNickname(nickname.trim()));
      setMsg({ ok: true, text: "Nadimak je spremljen." });
    } catch (err) {
      const fields = err instanceof ApiError ? Object.values(err.fields).flat().join(" ") : "";
      setMsg({ ok: false, text: fields || (err instanceof ApiError ? err.message : "Spremanje nije uspjelo.") });
    } finally {
      setSaving(false);
    }
  }

  async function doLogout() {
    await logout();
    router.replace("/");
  }

  async function doDelete() {
    setDeleting(true);
    setDelError(null);
    try {
      await api.deleteAccount();
      setMe(null);
      router.replace("/");
    } catch (err) {
      setDelError(err instanceof ApiError ? err.message : "Brisanje nije uspjelo.");
      setDeleting(false);
    }
  }

  const link = "inline-flex min-h-12 items-center text-teal-300 underline underline-offset-4";
  return (
    <div className="flex flex-col gap-5">
      <h1 className="text-2xl font-bold">Profil</h1>
      <form onSubmit={save} className="card flex flex-col gap-3">
        <label htmlFor="nickname" className="font-semibold">
          Nadimak
        </label>
        <input
          id="nickname"
          className="input"
          value={nickname}
          onChange={(e) => setNickname(e.target.value)}
          maxLength={40}
          required
        />
        <Button type="submit" loading={saving} disabled={nickname.trim() === me.nickname}>
          Spremi nadimak
        </Button>
        {msg && (
          <p role="status" className={msg.ok ? "text-ok" : "font-semibold text-danger"}>
            <span aria-hidden="true">{msg.ok ? "✓ " : "⚠ "}</span>
            {msg.text}
          </p>
        )}
      </form>
      <div className="card">
        <p className="text-sm text-muted">E-pošta</p>
        <p className="font-semibold">{me.email}</p>
      </div>
      <nav aria-label="Informacije" className="flex flex-col">
        <Link href="/pravila" className={link}>
          Pravila igre
        </Link>
        <Link href="/o-eksperimentu" className={link}>
          O eksperimentu i privatnosti
        </Link>
      </nav>
      <Button variant="secondary" onClick={doLogout} fullWidth>
        Odjavi se
      </Button>
      <Button variant="danger" onClick={() => setConfirmDelete(true)} fullWidth>
        Obriši račun
      </Button>
      <Modal
        open={confirmDelete}
        onClose={() => !deleting && setConfirmDelete(false)}
        title="Obrisati račun?"
        actions={
          <>
            <Button variant="secondary" onClick={() => setConfirmDelete(false)} disabled={deleting}>
              Odustani
            </Button>
            <Button variant="danger" onClick={doDelete} loading={deleting}>
              Da, obriši račun
            </Button>
          </>
        }
      >
        <p>
          Račun i tvoji osobni podaci bit će trajno obrisani. Ova radnja se ne može poništiti. Već
          izračunati zbrojevi glasova na slikama ostaju, ali nisu povezani s tobom.
        </p>
        {delError && (
          <p role="alert" className="mt-3 font-semibold text-danger">
            ⚠ {delError}
          </p>
        )}
      </Modal>
    </div>
  );
}
