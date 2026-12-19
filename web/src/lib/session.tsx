/** Holds the latest uploaded recording and its recipe for this tab only. */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import type { Recipe } from "./api";

export interface Upload {
  /** Unique per upload, so notes and player state never leak between clips. */
  id: string;
  recipe: Recipe;
  file: File;
}

interface SessionValue {
  upload: Upload | null;
  setUpload: (u: Omit<Upload, "id"> | null) => void;
}

const SessionContext = createContext<SessionValue>({ upload: null, setUpload: () => {} });

let uploads = 0;

export function SessionProvider({ children }: { children: ReactNode }) {
  const [upload, setRaw] = useState<Upload | null>(null);
  const setUpload = useCallback((u: Omit<Upload, "id"> | null) => {
    uploads += 1;
    // Notes from a replaced clip belong to that clip only; drop them.
    try {
      for (const key of Object.keys(sessionStorage)) {
        if (key.startsWith("virasat:upload:")) sessionStorage.removeItem(key);
      }
    } catch {
      // Storage may be unavailable; notes are then in memory only.
    }
    setRaw(u ? { ...u, id: `${Date.now().toString(36)}-${uploads}` } : null);
  }, []);
  const value = useMemo(() => ({ upload, setUpload }), [upload, setUpload]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export const useSession = () => useContext(SessionContext);

/** Creates an object URL for a file and releases it when no longer needed. */
export function useObjectUrl(file: File | null | undefined): string | undefined {
  const [state, setState] = useState<{ file: File; url: string } | null>(null);
  useEffect(() => {
    if (!file) {
      setState(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setState({ file, url });
    return () => URL.revokeObjectURL(url);
  }, [file]);
  // Never hand out a URL that belongs to a previous file (it is already revoked).
  return state && state.file === file ? state.url : undefined;
}
