"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import type { DailyLeaderboard } from "./types";

export const DAILY_POLL_MS = 30_000;

/**
 * Live daily board. Loads once, then refreshes every 30 s while the page is visible and a round
 * is open; refreshes at once when the page becomes visible again. One request at a time, the last
 * data stays on a failed refresh (`stale` = the latest refresh failed), all stopped on unmount.
 */
export function useDailyBoard() {
  const [data, setData] = useState<DailyLeaderboard | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [stale, setStale] = useState(false);
  const inFlight = useRef(false);
  const ctrl = useRef<AbortController | null>(null);
  const alive = useRef(true);

  const load = useCallback(async () => {
    if (inFlight.current || !alive.current) return;
    inFlight.current = true;
    const c = new AbortController();
    ctrl.current = c;
    try {
      const d = await api.dailyLeaderboard(c.signal);
      if (!alive.current) return;
      setData(d);
      setError(null);
      setStale(false);
    } catch (e) {
      if (!alive.current || (e instanceof DOMException && e.name === "AbortError")) return;
      setError(e instanceof ApiError ? e : new ApiError(0, "Došlo je do pogreške."));
      setStale(true);
    } finally {
      inFlight.current = false;
    }
  }, []);

  const open = data?.challenge_id != null;

  useEffect(() => {
    alive.current = true;
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
    const onVisible = () => {
      if (document.visibilityState === "visible") void load();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      alive.current = false;
      document.removeEventListener("visibilitychange", onVisible);
      ctrl.current?.abort();
    };
  }, [load]);

  useEffect(() => {
    if (!open) return;
    const id = window.setInterval(() => {
      if (document.visibilityState === "visible") void load();
    }, DAILY_POLL_MS);
    return () => window.clearInterval(id);
  }, [open, load]);

  return { data, error, stale, reload: load };
}
