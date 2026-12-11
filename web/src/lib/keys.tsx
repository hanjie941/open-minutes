"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type KeyProvider = "openai" | "anthropic" | "gemini";
export type ApiKeys = Record<KeyProvider, string>;

const STORAGE_KEY = "open-minutes.keys.v1";
const EMPTY: ApiKeys = { openai: "", anthropic: "", gemini: "" };

interface KeysContextValue {
  keys: ApiKeys;
  setKey: (provider: KeyProvider, value: string) => void;
  remember: boolean;
  setRemember: (remember: boolean) => void;
  forget: () => void;
  hasAny: boolean;
}

const KeysContext = createContext<KeysContextValue | null>(null);

function readStored(): ApiKeys | null {
  try {
    const raw = window.sessionStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<ApiKeys>;
    return {
      openai: typeof parsed.openai === "string" ? parsed.openai : "",
      anthropic: typeof parsed.anthropic === "string" ? parsed.anthropic : "",
      gemini: typeof parsed.gemini === "string" ? parsed.gemini : "",
    };
  } catch {
    return null;
  }
}

/** Keys live in memory; "remember" mirrors them to sessionStorage (this tab only), never localStorage or cookies. */
export function KeysProvider({ children }: { children: ReactNode }) {
  const [keys, setKeys] = useState<ApiKeys>(EMPTY);
  const [remember, setRemember] = useState(false);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    const stored = readStored();
    if (stored) {
      setKeys(stored);
      setRemember(true);
    }
    setLoaded(true);
  }, []);

  useEffect(() => {
    if (!loaded) return;
    try {
      if (remember) window.sessionStorage.setItem(STORAGE_KEY, JSON.stringify(keys));
      else window.sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // Storage can be unavailable (private mode, quota); keys still work in memory.
    }
  }, [keys, remember, loaded]);

  const setKey = useCallback((provider: KeyProvider, value: string) => {
    setKeys((prev) => ({ ...prev, [provider]: value.trim() }));
  }, []);

  const forget = useCallback(() => {
    setKeys(EMPTY);
    setRemember(false);
    try {
      window.sessionStorage.removeItem(STORAGE_KEY);
    } catch {
      // ignore
    }
  }, []);

  const value = useMemo(
    () => ({ keys, setKey, remember, setRemember, forget, hasAny: Object.values(keys).some(Boolean) }),
    [keys, setKey, remember, forget],
  );
  return <KeysContext.Provider value={value}>{children}</KeysContext.Provider>;
}

export function useKeys(): KeysContextValue {
  const ctx = useContext(KeysContext);
  if (!ctx) throw new Error("useKeys must be used inside <KeysProvider>");
  return ctx;
}
