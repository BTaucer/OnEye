"use client";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, ApiError } from "./api";
import type { Me } from "./types";

type AuthState = {
  me: Me | null;
  /** true until the first /me/ response arrived */
  loading: boolean;
  /** refetch /me/ (returns the new value, null if signed out) */
  refresh: () => Promise<Me | null>;
  /** set directly after login/consent/nickname update responses */
  setMe: (me: Me | null) => void;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    try {
      const m = await api.me();
      setMe(m);
      return m;
    } catch (e) {
      if (e instanceof ApiError && e.status !== 401 && e.status !== 403) {
        // network/server error: keep previous state
        return null;
      }
      setMe(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh();
  }, [refresh]);

  const logout = useCallback(async () => {
    try {
      await api.logout();
    } finally {
      setMe(null);
    }
  }, []);

  const value = useMemo(() => ({ me, loading, refresh, setMe, logout }), [me, loading, refresh, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

/** Current user (null = guest) plus refresh/setMe/logout. */
export function useMe(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useMe must be used inside <AuthProvider>");
  return ctx;
}
