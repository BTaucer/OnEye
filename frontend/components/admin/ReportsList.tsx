"use client";
/* eslint-disable @next/next/no-img-element */
import { useState } from "react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";
import type { BoReport } from "@/lib/types";
import { LoadingScreen } from "@/components/shared/LoadingScreen";
import { ErrorMessage } from "@/components/shared/ErrorMessage";
import { Button } from "@/components/shared/Button";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { ErrorText, fmtDateTime } from "./helpers";

function imageOf(r: BoReport): string | undefined {
  if (typeof r.content_image_url === "string") return r.content_image_url;
  if (typeof r.image_url === "string") return r.image_url;
  const c = r.content as { image_url?: string } | undefined;
  return c?.image_url;
}

export function ReportsList({ onContentChanged }: { onContentChanged: () => void }) {
  const { data, error, loading, reload } = useApi(() => api.bo.reports(), []);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);

  async function resolve(id: number, remove: boolean) {
    setBusyId(id);
    setActionError(null);
    try {
      await api.bo.resolveReport(id, remove);
      await reload();
      if (remove) onContentChanged();
    } catch (e) {
      setActionError(e);
    } finally {
      setBusyId(null);
    }
  }

  const sorted = data ? [...data].sort((a, b) => Number(b.status === "open") - Number(a.status === "open")) : [];

  return (
    <section aria-labelledby="rep" className="space-y-3">
      <h2 id="rep" className="text-lg font-bold">
        Prijave sadržaja
      </h2>
      {actionError ? <ErrorText error={actionError} /> : null}
      {loading && !data ? (
        <LoadingScreen fullScreen={false} />
      ) : error && !data ? (
        <ErrorMessage error={error} onRetry={reload} />
      ) : sorted.length === 0 ? (
        <p className="text-muted">Nema prijava.</p>
      ) : (
        <ul className="space-y-3">
          {sorted.map((r) => {
            const img = imageOf(r);
            const created = typeof r.created_at === "string" ? r.created_at : null;
            return (
              <li key={r.id} className="card flex flex-wrap gap-4">
                {img && <img src={img} alt={`Prijavljeni sadržaj ${r.content_id ?? ""}`} className="h-24 w-24 rounded-lg object-cover" />}
                <div className="min-w-48 flex-1 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge tone={r.status === "open" ? "warning" : "success"}>
                      {r.status === "open" ? "Otvoreno" : "Riješeno"}
                    </StatusBadge>
                    {created && <span className="text-sm text-muted">{fmtDateTime(created)}</span>}
                  </div>
                  <p className="whitespace-pre-wrap break-words">{r.reason || "(bez razloga)"}</p>
                  {r.status === "open" && (
                    <div className="flex flex-wrap gap-2">
                      <Button variant="secondary" loading={busyId === r.id} onClick={() => resolve(r.id, false)}>
                        Riješi bez uklanjanja
                      </Button>
                      <Button variant="danger" loading={busyId === r.id} onClick={() => resolve(r.id, true)}>
                        Riješi i ukloni sadržaj
                      </Button>
                    </div>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
