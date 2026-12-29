/** An account of the server, as the share picker shows it. */
export interface AccountRef {
  id: string;
  name: string;
}

/** Who is signed in, and who they can share with. */
export interface SessionInfo {
  /** False on a single-user server (only the access token). */
  accounts: boolean;
  /** The signed-in account. Null with the master token of a server that has no admin account. */
  user: AccountRef | null;
  /** The other accounts: what the "share with" picker offers. */
  others: AccountRef[];
}
