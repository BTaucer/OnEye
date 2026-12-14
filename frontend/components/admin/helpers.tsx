"use client";
import { ApiError } from "@/lib/api";
import type { ChallengeStatus } from "@/lib/types";
import { StatusBadge, type BadgeTone } from "@/components/shared/StatusBadge";

export const STATUS_LABEL: Record<ChallengeStatus, string> = {
  draft: "Nacrt",
  selection: "Odabir",
  voting: "Glasanje",
  revealed: "Otkriveno",
};
const STATUS_TONE: Record<ChallengeStatus, BadgeTone> = {
  draft: "neutral",
  selection: "info",
  voting: "warning",
  revealed: "success",
};

export function ChallengeStatusBadge({ status }: { status: ChallengeStatus }) {
  return <StatusBadge tone={STATUS_TONE[status]}>{STATUS_LABEL[status]}</StatusBadge>;
}

export const ORIGIN_LABEL = { ai: "AI", real: "Stvarno" } as const;

/** Message + field errors from the backend, or generic text. */
export function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  const msg = error instanceof Error ? error.message : String(error);
  const fields = error instanceof ApiError ? error.fields : {};
  const entries = Object.entries(fields);
  return (
    <div role="alert" className="rounded-xl border-2 border-danger p-3 text-sm text-danger">
      <p className="font-semibold">
        <span aria-hidden="true">⚠ </span>
        {msg}
      </p>
      {entries.length > 0 && (
        <ul className="mt-1 list-disc pl-5">
          {entries.map(([k, v]) => (
            <li key={k}>
              {k}: {Array.isArray(v) ? v.join(", ") : String(v)}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export { fmtDate, fmtDateTime } from "@/lib/time";
export function pct(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  const p = v <= 1 ? v * 100 : v;
  return `${p.toFixed(1)} %`;
}

/** Table that renders as stacked cards on the phone column (cells carry data-label). */
export function TableWrap({ children, label }: { children: React.ReactNode; label: string }) {
  return (
    <div role="region" aria-label={label}>
      <table className="stack-table w-full border-collapse text-left text-sm">{children}</table>
    </div>
  );
}
export const th = "font-semibold";
export const td = "";
