# Accounts and sharing

By default secondbrain is a single-user server: one vault, one access token (`BRAIN_TOKEN`). Add accounts when several people
(a family, a few friends) use the same server. Each account has its own vault, its own registry and its own network. Nothing is
visible to the others until its owner shares it.

## How it works

- **One vault per account.** The account you create with `--admin` owns the vault you already have: your notes stay where they are.
  Every other account gets `<vault>/users/<id>/` (its own `notes/` and `registry.json`).
- **Sign-in with a name and a password**, created on the server by you. There is no sign-up page. Passwords are stored as
  PBKDF2-SHA256 hashes in `<vault>/users.json` (readable by its owner only).
- **A session lasts 30 days.** Session tokens are signed with `BRAIN_TOKEN` and the account's password hash, so a new password signs that
  account out everywhere. Wrong passwords wait longer each time.
- **`BRAIN_TOKEN` stays the master key of the admin account** (scripts, the demo, a recovery path). Keep it in the stack's `.env` only.
- **Sharing is read-only.** A note or an entry of the registry (a person or a thing) carries a `shared_with` list of account ids.
  The people it is shared with see it in their own network, linked to their own notes, with a "Shared with you by X" badge and a dashed ring
  around the dot. They cannot edit or delete it. The owner can stop sharing at any time: it disappears from their network.
- A shared person or thing also helps the other account's notes recognise its name and aliases (their own entry with the same name wins).

## Create the accounts

Run these on the server, in the API container (they ask for the password, which is never put on a command line):

```bash
docker exec -it secondbrain-api python3 accounts.py --vault /vault add me --name "Me" --admin
docker exec -it secondbrain-api python3 accounts.py --vault /vault add alice --name "Alice"
docker exec -it secondbrain-api python3 accounts.py --vault /vault list
```

- `--admin` is for **your** account, once: it takes over the existing vault. Create it first.
- No restart is needed: the server reads `users.json` again when it changes.
- `passwd ID` changes a password (and signs the account out); `remove ID` removes the sign-in but keeps the notes on disk.
- Ids are lowercase letters, digits, `-` and `_`. Passwords need 10 characters at least.

## Share something

- A note: open it, **Edit**, then **Share with** and tick the accounts. Or tick them when you add the note.
- A person or a thing: **People and things**, open the entry, **Share with**.

## Back up

Everything is under the vault folder (`users.json`, your notes, `users/<id>/`): the same snapshots cover all accounts.

## Limits

- Read-only sharing only: nobody can edit another account's note.
- Accounts are managed from the command line; there is no admin page.
- It is a family-sized feature: every change reloads the network of the other loaded accounts.
- Like the rest of the server, it is meant for a private network or a VPN, not for the open Internet.
