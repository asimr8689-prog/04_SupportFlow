import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api/client";

export const asApiError = (error: unknown) =>
  error instanceof ApiError ? error : new ApiError(0, "client_error", error instanceof Error ? error.message : "Unexpected error.");

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [loading, setLoading] = useState(true);
  const latest = useRef(0);
  const reload = useCallback(async () => {
    const run = ++latest.current;
    setLoading(true);
    try {
      const result = await load();
      if (run === latest.current) { setData(result); setError(null); }
    } catch (e) {
      if (run === latest.current) { setError(asApiError(e)); setData(null); }
    } finally {
      if (run === latest.current) setLoading(false);
    }
  }, deps);
  useEffect(() => { void reload(); return () => { latest.current++; }; }, [reload]);
  return { data, error, loading, reload };
}

/** Runs a change. After a 409 the caller's data is re-fetched, as HANDOFF requires. */
export function useAction(refresh?: () => unknown) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const run = async (work: () => Promise<unknown>, success?: string): Promise<boolean> => {
    setBusy(true); setError(null); setNotice(null);
    try {
      await work();
      setNotice(success ?? null);
      await refresh?.();
      return true;
    } catch (e) {
      const apiError = asApiError(e);
      setError(apiError);
      if (apiError.status === 409) await refresh?.();
      return false;
    } finally {
      setBusy(false);
    }
  };
  return { busy, error, notice, run };
}

export function parseRoute(hash: string): { page: string; id: number | null } {
  const [page = "", id = ""] = hash.replace(/^#\/?/, "").split("/");
  return { page: page || "dashboard", id: /^\d{1,9}$/.test(id) ? Number(id) : null };
}

export function useRoute() {
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const change = () => setHash(window.location.hash);
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return parseRoute(hash);
}
