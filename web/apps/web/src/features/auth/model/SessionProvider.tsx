import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import type { AccountRef } from "@brain/api";
import { api } from "../../../core/api";

interface SessionValue {
  unlocked: boolean;
  /** Message shown on the sign-in screen (wrong password, token refused, session expired...). */
  error: string | null;
  checking: boolean;
  /** Does the server have accounts (name and password)? Null while the question is still going to the server. */
  accounts: boolean | null;
  /** The signed-in account (null: single-user server, or the master token of a server without admin account). */
  user: AccountRef | null;
  /** The other accounts, to share with. */
  others: AccountRef[];
  /** Sign in with the access token. */
  unlock: (token: string) => Promise<void>;
  /** Sign in with an account. */
  signIn: (username: string, password: string) => Promise<void>;
  lock: () => void;
}

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [unlocked, setUnlocked] = useState(() => api.auth.hasToken());
  const [error, setError] = useState<string | null>(null);
  const [checking, setChecking] = useState(false);
  const [accounts, setAccounts] = useState<boolean | null>(null);
  const [user, setUser] = useState<AccountRef | null>(null);
  const [others, setOthers] = useState<AccountRef[]>([]);

  // The sign-in screen asks the server whether it has accounts.
  useEffect(() => {
    let current = true;
    api.auth
      .mode()
      .then((m) => current && setAccounts(m.accounts))
      .catch(() => current && setAccounts(false));
    return () => {
      current = false;
    };
  }, []);

  // Who is signed in, and who they can share with.
  useEffect(() => {
    if (!unlocked) return;
    let current = true;
    api.auth
      .session()
      .then((s) => {
        if (!current) return;
        setUser(s.user);
        setOthers(s.others);
      })
      .catch(() => undefined); // a 401 is handled below; anything else leaves the sharing options out
    return () => {
      current = false;
    };
  }, [unlocked]);

  // The server rejects the session mid-way (new password, token changed...): back to the sign-in screen.
  useEffect(
    () =>
      api.auth.onUnauthorized((message) => {
        api.auth.logout();
        setError(message);
        setUnlocked(false);
      }),
    [],
  );

  const attempt = useCallback(async (run: () => Promise<void>) => {
    setChecking(true);
    setError(null);
    try {
      await run();
      setUnlocked(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not sign in.");
    } finally {
      setChecking(false);
    }
  }, []);

  const unlock = useCallback((token: string) => attempt(() => api.auth.login(token.trim())), [attempt]);
  const signIn = useCallback(
    (username: string, password: string) => attempt(() => api.auth.signIn(username.trim(), password)),
    [attempt],
  );

  const lock = useCallback(() => {
    api.auth.logout();
    setUser(null);
    setOthers([]);
    setUnlocked(false);
  }, []);

  const value = useMemo(
    () => ({ unlocked, error, checking, accounts, user, others, unlock, signIn, lock }),
    [unlocked, error, checking, accounts, user, others, unlock, signIn, lock],
  );
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useSession(): SessionValue {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used inside <SessionProvider>");
  return ctx;
}
