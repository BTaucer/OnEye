// The ONLY place that calls fetch. Same-origin; Next proxies /api and /media to Django.
import type * as T from "./types";

export class ApiError extends Error {
  status: number;
  extra: Record<string, unknown>;
  constructor(status: number, message: string, extra: Record<string, unknown> = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.extra = extra;
  }
  /** Field validation errors from `extra.fields`, if any. */
  get fields(): Record<string, string[] | string> {
    const f = this.extra?.fields;
    return f && typeof f === "object" ? (f as Record<string, string[] | string>) : {};
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const m = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
  return m ? decodeURIComponent(m[1]) : null;
}

type Opts = { method?: string; json?: unknown; form?: FormData; signal?: AbortSignal };

async function request<R>(path: string, opts: Opts = {}): Promise<R> {
  const method = opts.method ?? (opts.json !== undefined || opts.form ? "POST" : "GET");
  const headers: Record<string, string> = { Accept: "application/json" };
  let body: BodyInit | undefined;
  if (opts.form) {
    body = opts.form; // browser sets multipart boundary
  } else if (opts.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.json);
  }
  if (method !== "GET" && method !== "HEAD") {
    const token = readCookie("csrftoken");
    if (token) headers["X-CSRFToken"] = token;
  }
  let res: Response;
  try {
    res = await fetch(path, {
      method,
      headers,
      body,
      credentials: "same-origin",
      cache: "no-store",
      signal: opts.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ApiError(0, "Nema veze s poslužiteljem. Provjeri internetsku vezu.");
  }
  if (res.status === 204) return undefined as R;
  const ctype = res.headers.get("content-type") ?? "";
  const isJson = ctype.includes("application/json");
  if (!res.ok) {
    let message = "Došlo je do pogreške.";
    let extra: Record<string, unknown> = {};
    if (isJson) {
      try {
        const data = await res.json();
        if (typeof data?.message === "string") message = data.message;
        if (data?.extra && typeof data.extra === "object") extra = data.extra;
      } catch {
        /* ignore */
      }
    }
    throw new ApiError(res.status, message, extra);
  }
  return (isJson ? await res.json() : await res.text()) as R;
}

const post = <R>(path: string, json?: unknown) => request<R>(path, { method: "POST", json: json ?? {} });

const qs = (params: Record<string, string | number | boolean | undefined>) => {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== undefined && v !== "") p.set(k, String(v));
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const api = {
  // ---- auth & users ----
  authConfig: () => request<T.AuthConfig>("/api/auth/config/"),
  googleLogin: (credential: string, invite_code?: string) =>
    post<T.Me>("/api/auth/google/", { credential, invite_code: invite_code || undefined }),
  devLogin: (email: string, invite_code?: string) =>
    post<T.Me>("/api/auth/dev-login/", { email, invite_code: invite_code || undefined }),
  logout: () => post<void>("/api/auth/logout/"),
  me: () => request<T.Me>("/api/auth/me/"),
  consent: () => post<T.Me>("/api/users/me/consent/"),
  updateNickname: (nickname: string) => post<T.Me>("/api/users/me/update/", { nickname }),
  deleteAccount: () => post<void>("/api/users/me/delete/"),
  trackEvent: (event: T.AnalyticsEvent, challenge_id?: number) =>
    post<void>("/api/analytics/events/", { event, challenge_id }),
  reportContent: (contentId: number, reason: string, challenge_id?: number) =>
    post<void>(`/api/contents/${contentId}/report/`, { reason, challenge_id }),

  // ---- player ----
  today: () => request<T.Today>("/api/game/today/"),
  options: (challengeId: number) =>
    request<T.ChallengeOption[]>(`/api/challenges/${challengeId}/options/`),
  submit: (challengeId: number, content_id: number) =>
    post<T.Submission>(`/api/challenges/${challengeId}/submit/`, { content_id }),
  jury: (challengeId: number) => request<T.Jury>(`/api/challenges/${challengeId}/jury/`),
  vote: (challengeId: number, item_id: number, decision: T.VoteDecision, confidence?: 1 | 2 | 3) =>
    post<{ item_id: number; decision: T.VoteDecision }>(
      `/api/challenges/${challengeId}/jury/vote/`,
      { item_id, decision, confidence },
    ),
  juryReport: (challengeId: number, item_id: number, reason: string) =>
    post<void>(`/api/challenges/${challengeId}/jury/report/`, { item_id, reason }),
  myResult: (challengeId: number) => request<T.MyResult>(`/api/challenges/${challengeId}/my-result/`),
  reveal: (challengeId: number) => request<T.Reveal>(`/api/challenges/${challengeId}/reveal/`),
  history: () => request<T.HistoryEntry[]>("/api/challenges/history/"),
  leaderboard: () => request<T.MonthlyLeaderboard>("/api/scores/leaderboard/"),
  dailyLeaderboard: (signal?: AbortSignal) =>
    request<T.DailyLeaderboard>("/api/scores/leaderboard/today/", { signal }),
  myScore: () => request<T.MyScore>("/api/scores/me/"),

  // ---- backoffice (staff) ----
  bo: {
    contents: (f: { origin?: T.Origin; include_removed?: boolean; unused?: boolean } = {}) =>
      request<T.BoContent[]>(`/api/backoffice/contents/${qs(f)}`),
    createContent: (c: T.BoContentUpload) => {
      const form = new FormData();
      form.set("image", c.image);
      form.set("origin", c.origin);
      form.set("title", c.title);
      form.set("category", c.category);
      return request<T.BoContent>("/api/backoffice/contents/create/", { form });
    },
    updateContent: (id: number, c: T.BoContentUpdate) =>
      post<T.BoContent>(`/api/backoffice/contents/${id}/update/`, c),
    removeContent: (id: number) => post<void>(`/api/backoffice/contents/${id}/remove/`),
    removeAllContents: () =>
      post<T.BoRemoveAllResult>("/api/backoffice/contents/remove-all/"),
    users: () => request<T.BoUser[]>("/api/backoffice/users/"),
    banUser: (id: number) => post<void>(`/api/backoffice/users/${id}/ban/`),
    unbanUser: (id: number) => post<void>(`/api/backoffice/users/${id}/unban/`),
    reports: () => request<T.BoReport[]>("/api/backoffice/reports/"),
    resolveReport: (id: number, remove_content: boolean) =>
      post<void>(`/api/backoffice/reports/${id}/resolve/`, { remove_content }),
    dashboard: () => request<T.BoDashboard>("/api/backoffice/dashboard/"),
    challenges: () => request<T.BoChallengeRow[]>("/api/backoffice/challenges/"),
    challenge: (id: number) => request<T.BoChallengeDetail>(`/api/backoffice/challenges/${id}/`),
    createChallenge: (c: T.BoChallengeInput) =>
      post<T.BoChallengeDetail>("/api/backoffice/challenges/create/", c),
    updateChallenge: (id: number, c: T.BoChallengeInput) =>
      post<T.BoChallengeDetail>(`/api/backoffice/challenges/${id}/update/`, c),
    openChallenge: (id: number) => post<unknown>(`/api/backoffice/challenges/${id}/open/`),
    closeChallenge: (id: number) => post<unknown>(`/api/backoffice/challenges/${id}/close/`),
    adjustPoints: (userId: number, challenge_id: number, points: number, reason: string) =>
      post<unknown>(`/api/backoffice/users/${userId}/adjust-points/`, { challenge_id, points, reason }),
    userStats: (id: number) => request<T.BoUserStats>(`/api/backoffice/users/${id}/stats/`),
    analytics: () => request<T.BoAnalytics>("/api/backoffice/analytics/"),
    /** Plain URL for an <a href download> CSV link (same-origin, session cookie). */
    exportUrl: (table: T.ExportTable) => `/api/backoffice/analytics/export/?table=${table}`,
  },
};

export type { T as ApiTypes };
