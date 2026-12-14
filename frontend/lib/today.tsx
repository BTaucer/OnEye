"use client";
import { createContext, useContext, useMemo } from "react";
import { usePathname } from "next/navigation";
import { api } from "./api";
import { useApi, type ApiState } from "./use-api";
import type { Today } from "./types";

const TodayContext = createContext<ApiState<Today> | null>(null);

/** Shares `/game/today/` between the home page and the bottom nav; refetches on every route change. */
export function TodayProvider({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const state = useApi(() => api.today(), [pathname]);
  const { data, error, loading, reload, setData } = state;
  const value = useMemo(
    () => ({ data, error, loading, reload, setData }),
    [data, error, loading, reload, setData],
  );
  return <TodayContext.Provider value={value}>{children}</TodayContext.Provider>;
}

/** Today's state, or null outside a provider (e.g. admin layout). */
export function useToday(): ApiState<Today> | null {
  return useContext(TodayContext);
}
