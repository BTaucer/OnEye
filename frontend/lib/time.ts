// The ONLY place that formats or converts times. Everything is Europe/Zagreb, hr-HR,
// independent of the browser's time zone.
export const TZ = "Europe/Zagreb";
const LOCALE = "hr-HR";

const isDateOnly = (s: string) => /^\d{4}-\d{2}-\d{2}$/.test(s);

/** Parse an ISO datetime or a `YYYY-MM-DD` date (noon UTC, so no day shift in Zagreb). */
function parse(v: string | null | undefined): Date | null {
  if (!v) return null;
  const d = new Date(isDateOnly(v) ? `${v}T12:00:00Z` : v);
  return Number.isNaN(d.getTime()) ? null : d;
}

function fmt(v: string | null | undefined, o: Intl.DateTimeFormatOptions, fallback = ""): string {
  const d = parse(v);
  return d ? new Intl.DateTimeFormat(LOCALE, { timeZone: TZ, ...o }).format(d) : fallback;
}

/** "ponedjeljak, 15. prosinca 2026." */
export const formatDate = (v: string | null | undefined) =>
  fmt(v, { weekday: "long", day: "numeric", month: "long", year: "numeric" }, v ?? "");
/** `YYYY-MM` -> "prosinac 2026." */
export const formatMonth = (ym: string | null | undefined) =>
  ym && /^\d{4}-\d{2}$/.test(ym) ? fmt(`${ym}-15`, { month: "long", year: "numeric" }, ym) : (ym ?? "");
/** "15. 12. 2026." */
export const fmtDate = (v: string | null | undefined) =>
  fmt(v, { day: "numeric", month: "numeric", year: "numeric" }, v ? v : "—") || "—";
/** "15. 12." */
export const fmtDayMonth = (v: string | null | undefined) => fmt(v, { day: "numeric", month: "numeric" });
/** "ponedjeljak, 15. 12." */
export const fmtWeekdayDay = (v: string | null | undefined) =>
  fmt(v, { weekday: "long", day: "numeric", month: "numeric" });
/** "08:00" */
export const fmtTime = (v: string | null | undefined) =>
  fmt(v, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
/** "15. 12. 2026. 08:00" */
export const fmtDateTime = (v: string | null | undefined) =>
  v
    ? fmt(v, { day: "numeric", month: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }, v)
    : "—";
function zagrebParts(d: Date): Record<string, string> {
  const parts = new Intl.DateTimeFormat("en-GB", {
    timeZone: TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(d);
  return Object.fromEntries(parts.map((p) => [p.type, p.value]));
}

/** Today's date in Zagreb as `YYYY-MM-DD`. */
export function todayYmd(): string {
  const p = zagrebParts(new Date());
  return `${p.year}-${p.month}-${p.day}`;
}

/** ISO datetime (any offset) -> `YYYY-MM-DDTHH:MM` Zagreb wall time for <input type="datetime-local">. */
export function isoToInput(iso: string | null | undefined): string {
  const d = parse(iso);
  if (!d || (iso && isDateOnly(iso))) return "";
  const p = zagrebParts(d);
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

/** `YYYY-MM-DD` plus n days (calendar arithmetic, no zone involved). */
export function addDays(ymd: string, n: number): string {
  const d = new Date(`${ymd}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
