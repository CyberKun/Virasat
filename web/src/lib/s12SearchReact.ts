/**
 * React glue for the optional local search service (s12Search.ts).
 * Creates nothing and sends nothing on the public demo build or off loopback.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import type { FamilyEntry } from "./family";
import type { SearchField } from "./s11Search";
import { CONSENT_KEY, LocalSearch, localSearchAllowed, readPendingCleanup, type LocalSearchState } from "./s12Search";

export const REMOTE_DEBOUNCE_MS = 200;

const OFF: LocalSearchState = { phase: "off", fields: [], reason: "", copied: 0, total: 0, pendingCleanup: 0 };

export interface RemoteMatches {
  query: string;
  ids: ReadonlySet<string>;
}

export function useLocalSearch(entries: readonly FamilyEntry[], query: string) {
  const [allowed] = useState(() => localSearchAllowed());
  const [client, setClient] = useState<LocalSearch | null>(null);
  const [state, setState] = useState<LocalSearchState>(() =>
    allowed ? { ...OFF, pendingCleanup: readPendingCleanup().length } : OFF);
  const [remote, setRemote] = useState<RemoteMatches | null>(null);
  const entriesRef = useRef(entries);
  entriesRef.current = entries;

  useEffect(() => {
    if (!allowed) return;
    const c = new LocalSearch({ allowed: true, onChange: setState });
    setClient(c);
    c.start(entriesRef.current);
    const onStorage = (e: StorageEvent) => {
      if (e.key === null || e.key === CONSENT_KEY) c.consentChanged(entriesRef.current);
    };
    window.addEventListener("storage", onStorage);
    return () => {
      window.removeEventListener("storage", onStorage);
      c.dispose();
      setClient(null);
    };
  }, [allowed]);

  // Saved recipes changed here or in another tab.
  useEffect(() => {
    client?.setEntries(entries);
  }, [client, entries]);

  const ready = state.phase === "ready";
  useEffect(() => {
    setRemote(null);
    if (!client || !ready || !query.trim()) return;
    let live = true;
    const timer = setTimeout(() => {
      void client.query(query).then((ids) => {
        if (live) setRemote(ids ? { query, ids: new Set(ids) } : null);
      });
    }, REMOTE_DEBOUNCE_MS);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [client, ready, query, entries]);

  const enable = useCallback((fields: SearchField[]) => client?.enable(fields, entriesRef.current), [client]);
  const disable = useCallback(() => void client?.disable(), [client]);
  const retry = useCallback(() => void client?.retryCleanup(), [client]);

  return { allowed, state, remote: ready && remote?.query === query ? remote : null, enable, disable, retry };
}
