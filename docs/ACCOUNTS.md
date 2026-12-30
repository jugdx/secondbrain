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
- **Notes are shared read-only.** A note carries a `shared_with` list of account ids. The people it is shared with see it in their own
  network, linked to their own notes, with a "Shared with you by X" badge and a dashed ring around the dot. They cannot edit or delete it.
  The owner can stop sharing at any time: it disappears from their network.
- **People and things are shared too, and both accounts can edit them.** Sharing a note shares the people and things it mentions,
  automatically: they are visible to the other account for as long as at least one shared note mentions them. You can also share an
  entry on purpose (**Share with** on the entry), and it then stays without any note. A shared entry lives once, in its owner's `registry.json`.
  Both accounts edit that same entry (name, aliases, description, date, category), and a rename is written in the notes the editor can see
  and in the owner's. Only the owner decides who sees it, and only the owner can delete it.
- **Matching entries are merged.** When the other account's shared entry and one of yours have the same name or an alias in common, they
  are shown as one, named as the shared one, with the aliases of both. Differences that only add (other aliases, a field that one side left
  empty) are merged silently. When both sides filled the same field with something different (category, description, date), the entry
  appears under **To check** in **People and things**, with both versions side by side so you choose what to keep. Until you choose, the
  shared value is used. **They are different** keeps the two entries apart and never proposes the merge again.
- **Nothing of yours is lost.** Your own entry stays in your `registry.json` (with a `merged_into` mark once you chose). If the other account
  stops sharing, your entry is used again exactly as you left it.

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
- Ids are lowercase letters, digits, `-` and `_`. `add` writes your id in lowercase and checks it before it asks for a password, which needs 10 characters at least.

## Share something

- A note: open it, **Edit**, then **Share with** and tick the accounts. Or tick them when you add the note.
- A person or a thing: **People and things**, open the entry, **Share with**. People and things mentioned by a shared note follow it
  without doing anything.

## Back up

Everything is under the vault folder (`users.json`, your notes, `users/<id>/`): the same snapshots cover all accounts.

## Limits

- Notes are read-only for the people they are shared with. Only people and things can be edited by both accounts, and there is no history
  of who changed what: the last save wins.
- Share an entry in one direction. If two accounts share the same person with each other, each sees the other's entry as the shared one.
- Places and names with no entry in the registry have nothing to share: register them first (**In your notes, not in the registry**).
- Accounts are managed from the command line; there is no admin page.
- It is a family-sized feature: every change reloads the network of the other loaded accounts.
- Like the rest of the server, it is meant for a private network or a VPN, not for the open Internet.
