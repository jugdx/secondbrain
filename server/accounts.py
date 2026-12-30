#!/usr/bin/env python3
"""accounts: who can sign in, and where each person's notes live.

  <vault>/users.json              the accounts (name, password hash, vault folder). No file = a single-user server (BRAIN_TOKEN only).
  <vault>/                        the vault of the admin account: the notes you already have stay where they are
  <vault>/users/<id>/             the vault of every other account (notes/, registry.json, ...)

Manage the accounts from the server, never over the network:

  python3 accounts.py --vault /vault list
  python3 accounts.py --vault /vault add alice --name "Alice"          (asks for the password)
  python3 accounts.py --vault /vault add me --name "Me" --admin        (the existing vault becomes this account's vault)
  python3 accounts.py --vault /vault passwd alice
  python3 accounts.py --vault /vault remove alice                      (the notes stay on disk, only the sign-in goes away)

Passwords are stored as PBKDF2-SHA256 hashes. Session tokens are signed with BRAIN_TOKEN and the account's hash, so changing a
password signs that account out everywhere. Standard library only.
"""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import pathlib
import re
import sys
import time

ID_RE = re.compile(r"\A[a-z][a-z0-9_-]{1,31}\Z")
MIN_PASSWORD = 10
ITERATIONS = 600_000
SESSION_DAYS = 30


class AccountError(Exception):
    pass


def hash_password(password, salt=None, iterations=None):
    salt = salt or os.urandom(16)
    iterations = iterations or ITERATIONS
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2-sha256${iterations}${salt.hex()}${digest.hex()}"


def check_password(password, stored):
    try:
        scheme, it, salt, digest = stored.split("$")
        if scheme != "pbkdf2-sha256":
            return False
        got = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(got.hex(), digest)
    except (ValueError, TypeError):
        return False


_dummy_hash = []


def _dummy():
    """A hash to compare against when the account does not exist: asking for an unknown name takes as long as a wrong password."""
    if not _dummy_hash:
        _dummy_hash.append(hash_password("not a password"))
    return _dummy_hash[0]


class Accounts:
    """The accounts of a server. Reads users.json again when it changes, so `accounts.py add` needs no restart."""

    def __init__(self, root):
        self.root = pathlib.Path(root)
        self.path = self.root / "users.json"
        self._stamp, self._users = None, {}
        self._load()

    # ------------------------------------------------------------ reading
    def _load(self):
        try:
            st = self.path.stat()
        except OSError:
            self._stamp, self._users = None, {}
            return
        stamp = (st.st_mtime_ns, st.st_size)
        if stamp == self._stamp:
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            users = data["users"]
            if not isinstance(users, dict):
                raise ValueError("users must be an object")
        except (OSError, ValueError, KeyError) as e:
            raise AccountError(f"{self.path} is not readable: {e}")
        clean = {}
        for uid, u in users.items():
            if ID_RE.match(uid) and isinstance(u, dict) and isinstance(u.get("hash"), str):
                vault = u.get("vault", f"users/{uid}")
                clean[uid] = {"name": str(u.get("name") or uid)[:60], "hash": u["hash"], "vault": vault, "admin": vault == "."}
        self._stamp, self._users = stamp, clean

    def enabled(self):
        self._load()
        return bool(self._users)

    def ids(self):
        self._load()
        return list(self._users)

    def get(self, uid):
        self._load()
        return self._users.get(uid)

    def public(self, uid):
        u = self.get(uid)
        return {"id": uid, "name": u["name"]} if u else None

    def others(self, uid):
        """The other accounts, as the share picker shows them."""
        self._load()
        return [{"id": i, "name": u["name"]} for i, u in self._users.items() if i != uid]

    def vault_path(self, uid):
        u = self.get(uid)
        if not u:
            raise AccountError(f"unknown account: {uid}")
        return (self.root / u["vault"]).resolve()

    def admin_id(self):
        self._load()
        return next((i for i, u in self._users.items() if u["admin"]), None)

    # ------------------------------------------------------------ signing in
    def verify(self, uid, password):
        """True if the password is right. A wrong account costs the same time as a wrong password."""
        u = self.get(uid) if isinstance(uid, str) else None
        stored = u["hash"] if u else _dummy()
        ok = check_password(password if isinstance(password, str) else "", stored)
        return bool(u) and ok

    def make_token(self, uid, secret, now=None):
        u = self.get(uid)
        if not u:
            raise AccountError("unknown account")
        exp = int((now or time.time()) + SESSION_DAYS * 86400)
        return f"{uid}.{exp}.{self._sign(secret, uid, exp, u['hash'])}"

    def check_token(self, token, secret, now=None):
        """Account id of a valid session token, otherwise None."""
        try:
            uid, exp, sig = token.rsplit(".", 2)
            exp = int(exp)
        except (ValueError, AttributeError):
            return None
        u = self.get(uid)
        if not u or exp < (now or time.time()):
            return None
        return uid if hmac.compare_digest(sig, self._sign(secret, uid, exp, u["hash"])) else None

    @staticmethod
    def _sign(secret, uid, exp, pw_hash):
        key = hashlib.sha256(f"{secret}|{pw_hash}".encode("utf-8")).digest()
        return hmac.new(key, f"{uid}.{exp}".encode("utf-8"), hashlib.sha256).hexdigest()

    # ------------------------------------------------------------ managing (from the command line)
    def _write(self, users):
        data = {"users": {i: {"name": u["name"], "hash": u["hash"], "vault": u["vault"]} for i, u in users.items()}}
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(self.path)
        self._stamp = None
        self._load()

    def check_new(self, uid, admin=False):
        """Everything that can refuse a new account except the password, so the command line can say so before it asks for one."""
        self._load()
        if not ID_RE.match(uid or ""):
            raise AccountError("The id is 2 to 32 characters: a lowercase letter first, then letters, digits, - or _.")
        if uid in self._users:
            raise AccountError(f"{uid} already exists.")
        if admin and self.admin_id():
            raise AccountError(f"{self.admin_id()} already owns the main vault: there is one admin account.")
        vault = "." if admin else f"users/{uid}"
        if not admin and (self.root / vault).exists() and any((self.root / vault).iterdir()):
            raise AccountError(f"The folder {self.root / vault} already exists and is not empty: move it away or pick another id.")
        return vault

    def add(self, uid, name, password, admin=False):
        vault = self.check_new(uid, admin)
        if len(password or "") < MIN_PASSWORD:
            raise AccountError(f"The password needs {MIN_PASSWORD} characters at least.")
        users = {**self._users, uid: {"name": (name or uid).strip()[:60] or uid, "hash": hash_password(password), "vault": vault}}
        (self.root / vault / "notes").mkdir(parents=True, exist_ok=True)
        self._write(users)

    def set_password(self, uid, password):
        self._load()
        if uid not in self._users:
            raise AccountError(f"unknown account: {uid}")
        if len(password or "") < MIN_PASSWORD:
            raise AccountError(f"The password needs {MIN_PASSWORD} characters at least.")
        self._write({**self._users, uid: {**self._users[uid], "hash": hash_password(password)}})

    def remove(self, uid):
        self._load()
        if uid not in self._users:
            raise AccountError(f"unknown account: {uid}")
        self._write({i: u for i, u in self._users.items() if i != uid})


def _ask_password(confirm=True):
    pw = getpass.getpass("Password: ")
    if confirm and getpass.getpass("Again: ") != pw:
        raise AccountError("The two passwords differ.")
    return pw


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", default=os.environ.get("BRAIN_VAULT", ""), help="the vault folder of the server")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list")
    p = sub.add_parser("add")
    p.add_argument("id")
    p.add_argument("--name", default="")
    p.add_argument("--admin", action="store_true", help="this account owns the existing vault (only one)")
    sub.add_parser("passwd").add_argument("id")
    sub.add_parser("remove").add_argument("id")
    a = ap.parse_args(argv)
    if not a.vault or not pathlib.Path(a.vault).is_dir():
        sys.exit("Give the vault folder that exists: --vault FOLDER (or BRAIN_VAULT).")
    acc = Accounts(a.vault)
    try:
        if a.cmd == "list":
            for i in acc.ids():
                u = acc.get(i)
                print(f"{i:<20} {u['name']:<24} {'admin, main vault' if u['admin'] else u['vault']}")
            if not acc.ids():
                print("No account: the server is in single-user mode (BRAIN_TOKEN only).")
        elif a.cmd == "add":
            uid = a.id.strip().lower()                       # sign-in names are lowercase: JuGdx and jugdx are the same person
            acc.check_new(uid, a.admin)                        # refuse a bad id before asking for a password
            if uid != a.id:
                print(f"The id is written in lowercase: {uid}")
            acc.add(uid, a.name, _ask_password(), a.admin)
            print(f"Account {uid} created. Restart is not needed.")
        elif a.cmd == "passwd":
            acc.set_password(a.id, _ask_password())
            print(f"Password of {a.id} changed: its open sessions are signed out.")
        elif a.cmd == "remove":
            acc.remove(a.id)
            print(f"Account {a.id} removed. Its notes are still on disk.")
    except AccountError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
