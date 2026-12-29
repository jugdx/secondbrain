import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../../../core/api";

interface SessionValue {
  unlocked: boolean;
  /** Message shown on the token screen (token refused, session expired...). */
  error: string | null;
  checking: boolean;
  unlock: (token: string) => Promise<void>;
  lock: () => void;
}

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [unlocked, setUnlocked] = useState(() => api.auth.hasToken());
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);

  // The server rejects the token mid-session (changed on the server, for example): back to the token screen.
  useEffect(
    () =>
      api.auth.onUnauthorized((message) => {
        api.auth.logout();
        setError(message);
        setUnlocked(false);
      }),
    [],
  );

  const unlock = useCallback(async (token: string) => {
    setChecking(true);
    setError(null);
    try {
      await api.auth.login(token.trim());
      setUnlocked(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not sign in.");
    } finally {
      setChecking(false);
    }
  }, []);

  const lock = useCallback(() => {
    api.auth.logout();
    setUnlocked(false);
  }, []);

  const value = useMemo(() => ({ unlocked, error, checking, unlock, lock }), [unlocked, error, checking, unlock, lock]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useSession(): SessionValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside <SessionProvider>");
  return ctx;
}
