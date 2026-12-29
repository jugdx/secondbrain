import { useState, type FormEvent } from "react";
import { Button, Input, Spinner } from "@brain/ui";
import { isMock } from "../../../core/api";
import { useSession } from "../model/SessionProvider";

/** Access screen: the token set on the server (BRAIN_TOKEN). It stays in this browser. */
export function TokenGate() {
  const { error, checking, unlock } = useSession();
  const [token, setToken] = useState("");

  const submit = (e: FormEvent) => {
    e.preventDefault();
    if (token.trim()) void unlock(token);
  };

  return (
    <main className="grid h-full place-items-center bg-[radial-gradient(120%_90%_at_30%_20%,rgb(var(--color-deep))_0%,rgb(var(--color-ink))_60%)] p-4">
      <form onSubmit={submit} className="w-[min(420px,100%)] rounded border border-line bg-deep p-[22px]">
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
        {error && (
          <p role="alert" className="mt-3 text-danger">
            {error}
          </p>
        )}
        <Button type="submit" className="mt-4 w-full" disabled={checking || !token.trim()}>
          {checking && <Spinner />}
          Sign in
        </Button>
      </form>
    </main>
  );
}
