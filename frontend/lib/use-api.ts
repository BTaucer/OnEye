"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "./api";

export type ApiState<T> = {
  data: T | null;
  error: ApiError | null;
  loading: boolean;
  /** Refetch (keeps old data visible, sets loading). */
  reload: () => Promise<void>;
  setData: (d: T | null) => void;
};

/**
 * Load data with loading/error states.
 *   const { data, error, loading, reload } = useApi(() => api.today(), []);
 * `deps` works like useEffect deps (the fetcher itself is read through a ref).
 */
export function useApi<T>(fetcher: () => Promise<T>, deps: unknown[] = []): ApiState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const fetcherRef = useRef(fetcher);
  const seq = useRef(0);
  useEffect(() => {
    fetcherRef.current = fetcher;
  });

  const run = useCallback(async () => {
    const id = ++seq.current;
    setLoading(true);
    setError(null);
    try {
      const d = await fetcherRef.current();
      if (id === seq.current) setData(d);
    } catch (e) {
      if (id === seq.current)
        setError(e instanceof ApiError ? e : new ApiError(0, "Došlo je do pogreške."));
    } finally {
      if (id === seq.current) setLoading(false);
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void run();
    return () => {
      // eslint-disable-next-line react-hooks/exhaustive-deps
      seq.current++;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, loading, reload: run, setData };
}
