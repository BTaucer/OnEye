"use client";
import { Fragment, useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { BoUser, BoUserStats } from "@/lib/types";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { Button } from "@/components/shared/Button";
import { Modal } from "@/components/shared/Modal";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { ErrorText, TableWrap, td, th, fmtDate, fmtDateTime } from "./helpers";

function AdjustModal({ user, onClose }: { user: BoUser; onClose: () => void }) {
  const challenges = useApi(() => api.bo.challenges(), []);
  const [challengeId, setChallengeId] = useState("");
  const [points, setPoints] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [done, setDone] = useState(false);

  async function save() {
    const p = Number(points);
    if (!challengeId || !Number.isInteger(p) || p === 0 || !reason.trim()) {
      setError(new Error("Odaberi izazov, upiši cijeli broj bodova (različit od 0) i razlog."));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.bo.adjustPoints(user.id, Number(challengeId), p, reason.trim());
      setDone(true);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={`Prilagodi bodove: ${user.nickname}`}
      actions={
        done ? (
          <Button onClick={onClose}>Zatvori</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={onClose} disabled={busy}>Odustani</Button>
            <Button onClick={save} loading={busy}>Spremi</Button>
          </>
        )
      }
    >
      {done ? (
        <p role="status" className="text-ok"><span aria-hidden="true">✓ </span>Prilagodba je zabilježena.</p>
      ) : (
        <div className="space-y-3">
          <p className="text-sm text-muted">
            Ovo nije izmjena postojećih bodova: dodaje se nova stavka prilagodbe koja se bilježi (tko, kada i zašto) i
            ostaje u evidenciji.
          </p>
          <div>
            <label htmlFor="adj-ch" className="mb-1 block font-semibold">Izazov</label>
            <select id="adj-ch" className="input" value={challengeId} onChange={(e) => setChallengeId(e.target.value)}>
              <option value="">— odaberi —</option>
              {challenges.data?.map((c) => (
                <option key={c.id} value={c.id}>{fmtDate(c.date)} · {c.title}</option>
              ))}
            </select>
            {challenges.error && <p className="mt-1 text-sm text-danger">Izazovi se nisu učitali: {challenges.error.message}</p>}
          </div>
          <div>
            <label htmlFor="adj-pts" className="mb-1 block font-semibold">Bodovi (npr. 2 ili -1)</label>
            <input id="adj-pts" type="number" step={1} className="input" value={points} onChange={(e) => setPoints(e.target.value)} />
          </div>
          <div>
            <label htmlFor="adj-reason" className="mb-1 block font-semibold">Razlog (obavezno)</label>
            <textarea id="adj-reason" rows={3} className="input" value={reason} onChange={(e) => setReason(e.target.value)} />
          </div>
          <ErrorText error={error} />
        </div>
      )}
    </Modal>
  );
}

export function UserManager() {
  const { data, error, loading, reload } = useApi(() => api.bo.users(), []);
  const [q, setQ] = useState("");
  const [stats, setStats] = useState<Record<number, BoUserStats | "loading" | "error">>({});
  const [open, setOpen] = useState<number | null>(null);
  const [ban, setBan] = useState<BoUser | null>(null);
  const [adjust, setAdjust] = useState<BoUser | null>(null);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<unknown>(null);

  async function toggleRow(u: BoUser) {
    if (open === u.id) return setOpen(null);
    setOpen(u.id);
    if (stats[u.id] && stats[u.id] !== "error") return;
    setStats((s) => ({ ...s, [u.id]: "loading" }));
    try {
      const st = await api.bo.userStats(u.id);
      setStats((s) => ({ ...s, [u.id]: st }));
    } catch {
      setStats((s) => ({ ...s, [u.id]: "error" }));
    }
  }

  async function doBan() {
    if (!ban) return;
    setBusy(true);
    setActionError(null);
    try {
      if (ban.is_active) await api.bo.banUser(ban.id);
      else await api.bo.unbanUser(ban.id);
      setBan(null);
      await reload();
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  const needle = q.trim().toLowerCase();
  const rows = (data ?? []).filter(
    (u) => !needle || u.nickname.toLowerCase().includes(needle) || u.email.toLowerCase().includes(needle),
  );

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Korisnici</h1>
      <div className="max-w-md">
        <label htmlFor="u-q" className="mb-1 block font-semibold">Pretraga (nadimak ili e-pošta)</label>
        <input id="u-q" type="search" className="input" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {loading && !data ? (
        <LoadingScreen fullScreen={false} />
      ) : error && !data ? (
        <ErrorMessage error={error} onRetry={reload} />
      ) : (
        <>
          <p className="text-sm text-muted" role="status">Prikazano: {rows.length} od {data?.length ?? 0}</p>
          <TableWrap label="Popis korisnika">
            <thead>
              <tr>
                <th className={th}>Nadimak</th>
                <th className={th}>E-pošta</th>
                <th className={th}>Uloga</th>
                <th className={th}>Status</th>
                <th className={th}>Registriran</th>
                <th className={th}>Zadnji put viđen</th>
                <th className={th}><span className="sr-only">Radnje</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.map((u) => {
                const st = stats[u.id];
                return (
                  <Fragment key={u.id}>
                    <tr>
                      <td data-label="Nadimak" className={td}>{u.nickname}</td>
                      <td data-label="E-pošta" className={`${td} break-all`}>{u.email}</td>
                      <td data-label="Uloga" className={td}>{u.is_staff ? <StatusBadge tone="info">Admin</StatusBadge> : "Igrač"}</td>
                      <td data-label="Status" className={td}>
                        {u.is_active ? <StatusBadge tone="success">Aktivan</StatusBadge> : <StatusBadge tone="danger">Blokiran</StatusBadge>}
                      </td>
                      <td data-label="Registriran" className={td}>{fmtDate(u.date_joined)}</td>
                      <td data-label="Zadnji put viđen" className={td}>{fmtDateTime(u.last_seen_at)}</td>
                      <td data-label="" className={td}>
                        <div className="flex flex-wrap gap-2">
                          <Button variant="secondary" className="!min-h-12" aria-expanded={open === u.id} onClick={() => toggleRow(u)}>
                            Bodovi
                          </Button>
                          <Button variant="secondary" className="!min-h-12" onClick={() => setAdjust(u)}>
                            Prilagodi
                          </Button>
                          <Button
                            variant={u.is_active ? "danger" : "primary"}
                            className="!min-h-12"
                            onClick={() => {
                              setActionError(null);
                              setBan(u);
                            }}
                          >
                            {u.is_active ? "Blokiraj" : "Odblokiraj"}
                          </Button>
                        </div>
                      </td>
                    </tr>
                    {open === u.id && (
                      <tr>
                        <td colSpan={7} className={`${td} bg-navy-600`}>
                          {st === "loading" || !st ? (
                            <span role="status">Učitavanje…</span>
                          ) : st === "error" ? (
                            <span className="text-danger">Statistika se nije učitala.</span>
                          ) : (
                            <span>
                              Bodovi: <strong className="text-yellow">{st.points}</strong> · Odigranih izazova:{" "}
                              <strong>{st.challenges_played}</strong>
                            </span>
                          )}
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </TableWrap>
        </>
      )}

      <Modal
        open={ban !== null}
        onClose={() => !busy && setBan(null)}
        title={ban?.is_active ? "Blokirati korisnika?" : "Odblokirati korisnika?"}
        actions={
          <>
            <Button variant="secondary" onClick={() => setBan(null)} disabled={busy}>Odustani</Button>
            <Button variant={ban?.is_active ? "danger" : "primary"} onClick={doBan} loading={busy}>
              {ban?.is_active ? "Blokiraj" : "Odblokiraj"}
            </Button>
          </>
        }
      >
        <p>
          {ban?.is_active
            ? `Korisnik ${ban?.nickname} više se neće moći prijaviti ni igrati.`
            : `Korisnik ${ban?.nickname} ponovno će moći igrati.`}
        </p>
        {actionError ? <div className="mt-3"><ErrorText error={actionError} /></div> : null}
      </Modal>
      {adjust && <AdjustModal key={adjust.id} user={adjust} onClose={() => setAdjust(null)} />}
    </div>
  );
}
