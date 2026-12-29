import { useState, type FormEvent } from "react";
import { Button, Field, Input, Spinner } from "@brain/ui";
import { isMock } from "../../../core/api";
import { useSession } from "../model/SessionProvider";

/**
 * Sign-in screen. A server with accounts asks for a name and a password; a single-user server (or the admin, with the master
 * token) asks for the access token set on the server (BRAIN_TOKEN). The session stays in this browser.
 */
export function SignInGate() {
  const { error, checking, accounts, unlock, signIn } = useSession();
  const [useToken, setUseToken] = useState(false);
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");

  const withAccount = accounts === true && !useToken;
  const ready = withAccount ? name.trim() !== "" && password !== "" : token.trim() !== "";

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (!ready) return;
    void (withAccount ? signIn(name, password) : unlock(token));
  };

  return (
    <main className="grid h-full place-items-center bg-[radial-gradient(120%_90%_at_30%_20%,rgb(var(--color-deep))_0%,rgb(var(--color-ink))_60%)] p-4">
      <form onSubmit={submit} className="w-[min(420px,100%)] rounded border border-line bg-deep p-[22px]">
        {accounts === null ? (
          <p className="text-muted">Connecting…</p>
        ) : withAccount ? (
          <>
            <h1 className="mb-1.5 text-[22px] font-semibold leading-tight tracking-tight">Sign in</h1>
            <p className="mb-4 text-muted">Your name and password. They were created on the server for you.</p>
            <div className="flex flex-col gap-3">
              <Field label="Name" htmlFor="si-name">
                <Input
                  id="si-name"
                  autoComplete="username"
                  autoCapitalize="none"
                  autoFocus
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </Field>
              <Field label="Password" htmlFor="si-password">
                <Input
                  id="si-password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>
            </div>
          </>
        ) : (
          <>
            <h1 className="mb-1.5 text-[22px] font-semibold leading-tight tracking-tight">Access token</h1>
            <p className="mb-4 text-muted">
              Enter the token set on your server (the <code className="rounded bg-raise px-1.5 py-px">BRAIN_TOKEN</code>{" "}
              variable). It stays in this browser.
              {isMock && " Demo mode: the token is \"demo\"."}
            </p>
            <Input
              type="password"
              autoComplete="current-password"
              aria-label="Access token"
              autoFocus
              value={token}
              onChange={(e) => setToken(e.target.value)}
            />
          </>
        )}
        {error && (
          <p role="alert" className="mt-3 text-danger">
            {error}
          </p>
        )}
        {accounts !== null && (
          <Button type="submit" className="mt-4 w-full" disabled={checking || !ready}>
            {checking && <Spinner />}
            Sign in
          </Button>
        )}
        {accounts === true && (
          <Button type="button" variant="ghost" size="sm" className="mt-2 w-full" onClick={() => setUseToken((v) => !v)}>
            {useToken ? "Sign in with my name and password" : "Use the access token instead"}
          </Button>
        )}
      </form>
    </main>
  );
}
