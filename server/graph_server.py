#!/usr/bin/env python3
"""graph_server: the API of the note network (graph, search, add, edit and delete a note), plus the compiled web app if you ask for it.

  BRAIN_TOKEN=...      access token, typed once in the browser (20 characters minimum; openssl rand -hex 24).
                       With accounts (see accounts.py) it stays the admin's master key and signs the session tokens.
  BRAIN_VAULT=...      vault folder: contains notes/ (and, optionally, registry.json and themes.json)
  BRAIN_OLLAMA=...     Ollama address (default http://localhost:11434)
  BRAIN_MODEL=...      extraction model (default gemma4:e4b)
  BRAIN_LABEL=...      name shown for the vault (default personal)
  BRAIN_PLANNER=...    rules (default, instant) or hybrid (adds the model's search words, +10 s per search)
  BRAIN_PORT=8099      BRAIN_HOST=127.0.0.1
  BRAIN_WEB=...        folder of the compiled web app (web/apps/web/dist) to serve. In the Docker stack nginx serves it
                       and forwards /api here, so you only need this option to try everything with a single process.

Never expose it on the Internet: local network or VPN only. The token protects against another device of the network that
would come by, not against someone sniffing the Wi-Fi: from outside, go through a VPN.
No request leaves your network. Standard library only.
"""
import argparse
import datetime
import hmac
import json
import mimetypes
import os
import pathlib
import queue
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import accounts as acc
import graph_brain as gb
import graph_store as gs
import ollama
import schema

MAX_BODY = 40000
MAX_TEXT = 6000

CSP = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; "
       "connect-src 'self'; worker-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")

MODE_LABELS = {"list": "list", "value": "most recent value", "timeline": "timeline", "associative": "linked notes",
               "cross": "cross-over", "to_verify": "to verify"}
KIND_LABELS = {"fact": "fact", "event": "event", "observation": "observation", "project": "project",
               "open_question": "open question", "to_verify": "to verify", "rule": "rule", "measurement": "measurement",
               "goal": "goal", "idea": "idea"}


class ApiError(Exception):
    def __init__(self, status, msg, **extra):
        super().__init__(msg)
        self.status, self.msg, self.extra = status, msg, extra


class App:
    def __init__(self, vault, token, ollama_url, model, label="personal", planner="rules", today=None, timeout=120,
                 embed_model="", sem_min=None, embedder=None, _root=None, _user=None):
        """The server of one vault. The first one is the root: it owns the accounts and opens the vault of each account on demand
        (``view``); those are App objects too (``_root``, ``_user``), so every route works the same for every account."""
        if not isinstance(token, str) or len(token) < 20:
            raise SystemExit("BRAIN_TOKEN is missing or too short (20 characters minimum). Generate one: openssl rand -hex 24")
        themes, registry = gs.load_vault_config(vault)
        self._embedder_arg, self.embed_model, self.sem_min = embedder, embed_model, sem_min
        if embed_model and not embedder:
            embedder = lambda texts: ollama.embed(ollama_url, texts, embed_model, timeout=120)
        self.root, self._user = _root or self, _user
        if _root is None:
            self.accounts, self._views, self._vlock, self._fails = acc.Accounts(vault), {}, threading.Lock(), {}
        self.store = gs.Store(vault, themes, registry, embedder if embed_model else None, embed_model, sem_min,
                              foreign=self._foreign)
        self.themes_help = schema.load_themes_help()
        self.token, self.ollama_url, self.model = token, ollama_url, model
        self.label, self.planner, self.timeout = label, planner, timeout
        self._today = today
        self._jobs, self._worker, self._job_lock = queue.Queue(), None, threading.Lock()
        for job in self.store.pending_analysis():            # saved quickly before a restart: the model still has to fill them
            self._enqueue(*job)

    # ------------------------------------------------------------ accounts: who is who, one vault each
    @property
    def user(self):
        """Account id of this vault's owner (None on a single-user server)."""
        return self._user if self.root is not self else self.accounts.admin_id()

    def view(self, uid):
        """The App of an account (the root one for the admin and for the master token)."""
        root = self.root
        if uid is None or uid == root.user:
            return root
        with root._vlock:
            v = root._views.get(uid)
            if v is None:
                try:
                    vault = root.accounts.vault_path(uid)
                    v = App(str(vault), root.token, root.ollama_url, root.model, root.accounts.get(uid)["name"], root.planner,
                            root._today, root.timeout, root.embed_model, root.sem_min, root._embedder_arg, _root=root, _user=uid)
                except (acc.AccountError, gs.StoreError) as e:
                    raise ApiError(500, f"The vault of {uid} cannot be opened: {e}")
                root._views[uid] = v
        return v

    def _foreign(self):
        """What the other accounts share with this one: ``(notes, registry entries)``, read from their vaults."""
        me, accounts = self.user, self.root.accounts
        notes, reg = [], {}
        if me is None or not accounts.enabled():
            return notes, reg
        for uid in accounts.ids():
            if uid == me:
                continue
            vault = accounts.vault_path(uid)
            for nid, written_on, card, text in gs.read_cards(vault / "notes"):
                if me in gs.clean_shared(card.get("shared_with")):
                    notes.append((uid, nid, written_on, card, text))
            try:
                data = json.loads((vault / "registry.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            data = {n: i for n, i in (data.items() if isinstance(data, dict) else []) if isinstance(i, dict)}
            mine = [n for n in notes if n[0] == uid]
            via = {}                                       # entries mentioned by a note shared with us are visible too
            for _, _, _, card, text in mine:
                for hit in schema.registry_hits(text, data):
                    via.setdefault(hit["name"], "note")
                for e in card.get("entities") or []:
                    if isinstance(e, dict) and isinstance(e.get("name"), str):
                        key = schema.fold(e["name"])
                        for name, info in data.items():
                            if key in schema.entry_keys(name, info):
                                via.setdefault(name, "note")
            for name, info in data.items():
                if me in gs.clean_shared(info.get("shared_with")):
                    via[name] = "entry"                    # shared on purpose: it stays even without a note
            for name, how in via.items():
                if name not in reg:
                    reg[name] = {**data[name], "owner": uid, "via": how}
        return notes, reg

    def _changed(self):
        """After a write: the accounts that see something of ours read it again."""
        root = self.root
        if not root.accounts.enabled():
            return
        with root._vlock:
            others = [v for v in [root, *root._views.values()] if v is not self]
        for v in others:
            v.store.reload()
            if v.store.embedder:
                threading.Thread(target=v.store.embed_pending, daemon=True).start()

    def _shared(self, value):
        """The accounts a note or an entry is shared with, checked: they exist and are not us."""
        ids = [i for i in gs.clean_shared(value) if i != self.user]
        if not ids:
            return []
        accounts = self.root.accounts
        if not accounts.enabled():
            raise ApiError(400, "This server has no accounts: there is nobody to share with.")
        for i in ids:
            if not accounts.get(i):
                raise ApiError(400, f"Unknown account: {i}.")
        return ids

    def login(self, body, fail_delay=1.0):
        accounts = self.root.accounts
        uid, password = body.get("username"), body.get("password")
        if not accounts.enabled():
            raise ApiError(400, "This server has no accounts: use the access token.")
        if not isinstance(uid, str) or not isinstance(password, str) or len(password) > 200:
            raise ApiError(400, "Give a name and a password.")
        uid = uid.strip().lower()
        if not accounts.verify(uid, password):
            n = self.root._fails[uid] = self.root._fails.get(uid, 0) + 1     # each failure in a row waits longer (up to 30 times)
            time.sleep(fail_delay * min(2 ** (n - 1), 30))
            raise ApiError(401, "Wrong name or password.")
        self.root._fails.pop(uid, None)
        return {"token": accounts.make_token(uid, self.root.token), "user": accounts.public(uid)}

    def session(self):
        accounts = self.root.accounts
        me = self.user
        return {"accounts": accounts.enabled(), "user": accounts.public(me) if me else None,
                "others": accounts.others(me) if accounts.enabled() else []}

    def _owner_name(self, uid):
        u = self.root.accounts.public(uid) if uid else None
        return u["name"] if u else uid

    def _mine(self, note_id):
        """A note of this vault: the notes that other accounts shared with us are read-only."""
        notes, _, _ = self.store.snapshot()
        n = next((n for n in notes if n["id"] == note_id), None)
        if not n:
            raise ApiError(404, "Note not found.")
        if n["owner"]:
            raise ApiError(403, f"This note is shared with you by {self._owner_name(n['owner'])}: only they can change it.")
        return n

    def today(self):
        return self._today or datetime.date.today().isoformat()

    # ------------------------------------------------------------ vocabulary for the forms of the web app
    def vocab(self):
        notes, _, _ = self.store.snapshot()
        custom = sorted({t for n in notes for t in n["themes"]} - set(self.store.themes))   # themes typed by the user
        return {"themes": [{"id": t, "help": self.themes_help.get(t, "")} for t in self.store.themes + custom],
                "kinds": [{"id": k, "label": KIND_LABELS[k]} for k in schema.KINDS],
                "statuses": schema.STATUSES, "confidences": schema.CONFIDENCE, "categories": schema.CATEGORIES,
                "feelings": schema.FEELING_LABELS}

    # ------------------------------------------------------------ graph
    def graph(self):
        notes, links, _ = self.store.snapshot()
        deg = {}
        for l in links:
            if l["tier"] == "weak":              # the size of a note follows its real links, not every faint one
                continue
            deg[l["a"]] = deg.get(l["a"], 0) + 1
            deg[l["b"]] = deg.get(l["b"], 0) + 1
        nodes = [{"id": n["id"], "title": n["title"], "written_on": n["written_on"], "date": n["event_date"] or n["written_on"],
                  "kind": n["kind"], "themes": n["themes"], "entities": [e["name"] for e in n["entities"]],
                  "status": n["status"], "degree": deg.get(n["id"], 0), "tone": n["feeling"]["label"],
                  "owner": n["owner"], "owner_name": self._owner_name(n["owner"]), "shared_with": n["shared_with"],
                  "review": "" if n["owner"] else n["review"]} for n in notes]
        return {"label": self.label, "nodes": nodes, "errors": self.store.errors, "today": self.today(),
                "embeddings": self.store.embedding_status(),
                "links": [{"source": l["a"], "target": l["b"], "weight": l["weight"], "why": l["why"], "types": l["types"],
                           "quality": l["quality"], "tier": l["tier"], "score": l["score"], "points": l["points"]} for l in links]}

    def note(self, note_id):
        notes, _, _ = self.store.snapshot()
        n = next((n for n in notes if n["id"] == note_id), None)
        if not n:
            raise ApiError(404, "Note not found.")
        keep = ("id", "title", "written_on", "text", "kind", "event_date", "date_uncertain", "confidence", "entities", "themes",
                "keywords", "feeling", "status", "attribute", "value", "shared_with", "owner")
        out = {k: n[k] for k in keep}
        out["review"] = "" if n["owner"] else n["review"]
        out["owner_name"] = self._owner_name(n["owner"])
        out["neighbors"] = self.store.neighbors(note_id)
        return out

    # ------------------------------------------------------------ search
    def search(self, q):
        q = (q or "").strip()
        if not q or len(q) > 500:
            raise ApiError(400, "Write a question (500 characters at most).")
        notes, _, idx = self.store.snapshot()
        if not notes:
            return {"plan": "", "results": [], "message": "The network is empty: add a first note."}
        note_by_id = {n["id"]: n for n in notes}
        if self.planner == "hybrid":
            plan = gb.hybrid_plan(q, idx, self.today(), self.ollama_url, self.model, timeout=30)
        else:
            plan = gb.rule_plan(q, idx, self.today())
        ranked = gb.retrieve(idx, plan, q)
        results = [{"id": i, "title": note_by_id[i]["title"], "score": round(s, 3), "why": why} for i, s, why in ranked]
        msg = "" if results else "Nothing in your notes about that."
        return {"plan": plan_text(plan), "results": results, "message": msg, "warning": ""}

    # ------------------------------------------------------------ adding a note
    def _check_secrets(self, text, force):
        found = gs.find_secrets(text)
        if found and not force:
            raise ApiError(422, "This note looks like a secret (" + ", ".join(found) + "). Remove it, or force the save if it is a false positive.",
                           can_force=True)

    def _text(self, body):
        text = body.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ApiError(400, "The note is empty.")
        if len(text) > MAX_TEXT:
            raise ApiError(400, f"Note too long ({MAX_TEXT} characters at most).")
        return text.strip()

    def _date(self, body):
        d = body.get("date") or self.today()
        try:
            datetime.date.fromisoformat(str(d))
        except ValueError:
            raise ApiError(400, "Invalid writing date (YYYY-MM-DD).")
        return str(d)

    def preview(self, body):
        text, written_on = self._text(body), self._date(body)
        self._check_secrets(text, bool(body.get("force")))
        warning = ""
        system = schema.build_prompt(self.store.themes, self.store.engine_registry, written_on, self.themes_help)
        try:
            raw = ollama.chat_json(self.ollama_url, self.model, system, text, schema.build_schema(self.store.themes),
                                   self.timeout, retries=1)
        except RuntimeError:
            raw = {}
            warning = "The model is not answering: fill the card by hand, the note will be saved as it is."
        card = schema.clean(raw, text, written_on, self.store.themes, self.store.engine_registry)
        card["title"] = gs.one_title(card.get("title"), text)
        replace = body.get("id") if isinstance(body.get("id"), str) else None   # editing: not linked to its own old version
        _, links = self.store.preview_links(card, text, written_on, replace_id=replace)
        return {"card": public_card(card), "links": links, "warning": warning, "written_on": written_on}

    # ------------------------------------------------------------ quick add: save now, the model fills the card afterwards
    def quick(self, body):
        """Saves the text at once with a basic card; a background worker asks the model for the real one (the note then waits in the
        "to check" pile). Nothing here waits for the model."""
        text, written_on = self._text(body), self._date(body)
        self._check_secrets(text, bool(body.get("force")))
        card = schema.clean({}, text, written_on, self.store.themes, self.store.engine_registry)
        card["title"] = gs.one_title("", text)
        card["review"] = "analysing"
        try:
            nid = self.store.add(card, text, written_on)
        except (gs.StoreError, OSError) as e:
            raise ApiError(500, f"Could not write the note: {e}")
        self._enqueue(nid, text, written_on)
        self._changed()
        return {"id": nid}

    def _enqueue(self, nid, text, written_on):
        self._jobs.put((nid, text, written_on))
        with self._job_lock:
            if self._worker is None or not self._worker.is_alive():
                self._worker = threading.Thread(target=self._work, daemon=True, name="card-worker")
                self._worker.start()

    def _work(self):
        while True:
            try:
                nid, text, written_on = self._jobs.get(timeout=60)
            except queue.Empty:
                return                                           # started again by the next quick note
            try:
                self._analyse(nid, text, written_on)
            except Exception as e:                               # one bad note must not stop the others
                print(f"card of {nid}: {e}", file=sys.stderr)

    def _analyse(self, nid, text, written_on):
        system = schema.build_prompt(self.store.themes, self.store.engine_registry, written_on, self.themes_help)
        state = "check"
        try:
            raw = ollama.chat_json(self.ollama_url, self.model, system, text, schema.build_schema(self.store.themes), self.timeout, retries=1)
        except RuntimeError:
            raw, state = {}, "failed"
        card = schema.clean(raw, text, written_on, self.store.themes, self.store.engine_registry)
        card["title"] = gs.one_title(card.get("title"), text)
        if self.store.finish_analysis(nid, card, text, state):
            self._changed()

    def links(self, body):
        text, written_on = self._text(body), self._date(body)
        card = body.get("card") if isinstance(body.get("card"), dict) else {}
        replace = body.get("id") if isinstance(body.get("id"), str) else None   # editing: not linked to its own old version
        _, links = self.store.preview_links(card, text, written_on, replace_id=replace)
        return {"links": links}

    def _clean_card(self, body, text, written_on, keep_shared=None):
        card = body.get("card") if isinstance(body.get("card"), dict) else {}
        clean = schema.clean(card, text, written_on, self.store.themes, self.store.engine_registry, custom_themes=True)
        clean["title"] = gs.one_title(card.get("title"), text)
        clean["shared_with"] = self._shared(card.get("shared_with")) if "shared_with" in card else (keep_shared or [])
        for e in card.get("entities") or []:           # entities typed by hand are kept (to_graph_note picks them up when reading)
            if isinstance(e, dict) and isinstance(e.get("name"), str) and e["name"].strip():
                if schema.fold(e["name"]) not in {schema.fold(x["name"]) for x in clean["entities"]} and len(clean["entities"]) < 12:
                    cat = e.get("category") if e.get("category") in schema.CATEGORIES else "object"
                    clean["entities"].append({"name": schema.one_line(e["name"])[:60], "category": cat})
        return clean

    def save(self, body):
        text, written_on = self._text(body), self._date(body)
        self._check_secrets(text, bool(body.get("force")))
        clean = self._clean_card(body, text, written_on)
        try:
            nid = self.store.add(clean, text, written_on)
        except (gs.StoreError, OSError) as e:
            raise ApiError(500, f"Could not write the note: {e}")
        self._changed()
        return {"id": nid}

    # ------------------------------------------------------------ editing and deleting a note
    def update(self, body):
        note_id = body.get("id")
        if not isinstance(note_id, str) or not note_id:
            raise ApiError(400, "Missing note id.")
        text = self._text(body)
        self._check_secrets(text, bool(body.get("force")))
        old = self._mine(note_id)
        clean = self._clean_card(body, text, old["written_on"], old["shared_with"])       # the writing date never changes
        try:
            self.store.update(note_id, clean, text)
        except gs.NoteNotFound:
            raise ApiError(404, "Note not found.")
        except (gs.StoreError, OSError) as e:
            raise ApiError(500, f"Could not write the note: {e}")
        self._changed()
        return {"id": note_id}

    def delete(self, body):
        note_id = body.get("id")
        if not isinstance(note_id, str) or not note_id:
            raise ApiError(400, "Missing note id.")
        self._mine(note_id)
        try:
            self.store.delete(note_id)
        except gs.NoteNotFound:
            raise ApiError(404, "Note not found.")
        except (gs.StoreError, OSError) as e:
            raise ApiError(500, f"Could not delete the note: {e}")
        self._changed()
        return {"id": note_id}

    # ------------------------------------------------------------ registry: the people and things, edited in the web app
    def registry(self):
        entries, unregistered = self.store.registry_entries()
        reviews = [{"local": m["local"], "owner": m["owner"], "owner_name": self._owner_name(m["owner"]), "foreign": m["foreign"],
                    "fields": m["plan"]["fields"], "aliases": m["plan"]["aliases"], "proposal": m["plan"]["entry"]}
                   for m in self.store.pending_merges()]
        return {"entries": entries, "unregistered": unregistered, "categories": schema.CATEGORIES, "reviews": reviews}

    def _entry(self, body):
        try:
            entry = schema.clean_registry_entry(body.get("entry"))
        except ValueError as e:
            raise ApiError(400, str(e))
        previous = body.get("previous")
        if previous is not None and not isinstance(previous, str):
            raise ApiError(400, "Invalid previous name.")
        entry["shared_with"] = self._shared(entry["shared_with"])
        return entry, previous or None

    def _theirs(self, body, previous):
        """The account that owns the shared entry being edited (None for an entry of ours). Anyone who sees a shared entry can edit it."""
        owner = body.get("owner")
        if owner is None:
            return None
        info = self.store.foreign_registry.get(previous) if isinstance(previous, str) else None
        if not info or info.get("owner") != owner:
            raise ApiError(409, "This entry is not shared with you any more.")
        return owner

    def registry_preview(self, body):
        entry, previous = self._entry(body)
        owner = self._theirs(body, previous)
        try:
            if owner:
                return self.store.registry_preview_shared(entry, previous)
            return self.store.registry_preview(entry, previous)
        except gs.StoreError as e:
            raise ApiError(409, str(e))

    def registry_save(self, body):
        entry, previous = self._entry(body)
        owner = self._theirs(body, previous)
        try:
            if owner:                                       # the entry lives in the owner's registry: one entry, edited by both
                theirs = self.root.view(owner)
                current = theirs.store.registry.get(previous)
                if current is None:
                    raise ApiError(409, "This entry is not shared with you any more.")
                entry["shared_with"] = gs.clean_shared(current.get("shared_with"))        # only the owner decides who sees it
                theirs.store.registry_save(entry, previous)
                self.store.reload()
            else:
                self.store.registry_save(entry, previous)
        except gs.StoreError as e:
            raise ApiError(409, str(e))
        self._changed()
        return self.registry()

    def registry_merge(self, body):
        """Settle an entry of ours and a shared one that match: ``same`` with the chosen entry, or ``separate``."""
        local, owner, foreign = body.get("local"), body.get("owner"), body.get("foreign")
        if not all(isinstance(x, str) and x for x in (local, owner, foreign)) or body.get("action") not in ("same", "separate"):
            raise ApiError(400, "Missing or invalid merge request.")
        if not any(m["local"] == local and m["owner"] == owner and m["foreign"] == foreign for m in self.store._effective()[1]):
            raise ApiError(409, "These two entries do not match any more.")
        if body["action"] == "same":
            body = {"entry": body.get("entry"), "previous": foreign, "owner": owner}
            self.registry_save(body)                        # what was chosen is written in the shared entry
            current = next((m["foreign"] for m in self.store._effective()[1] if m["local"] == local and m["owner"] == owner), foreign)
            try:
                self.store.registry_settle(local, owner, current, True)
            except gs.StoreError as e:
                raise ApiError(409, str(e))
        else:
            try:
                self.store.registry_settle(local, owner, foreign, False)
            except gs.StoreError as e:
                raise ApiError(409, str(e))
        self._changed()
        return self.registry()

    def registry_delete(self, body):
        name = body.get("name")
        if not isinstance(name, str) or not name:
            raise ApiError(400, "Missing name.")
        theirs = self.store.foreign_registry.get(name)
        if theirs and name not in self.store.registry:
            raise ApiError(403, f"This entry belongs to {self._owner_name(theirs.get('owner'))}: only they can delete it.")
        try:
            self.store.registry_delete(name)
        except gs.StoreError as e:
            raise ApiError(409, str(e))
        self._changed()
        return self.registry()


def public_card(c):
    return {k: c[k] for k in gs.CARD_KEYS if k in c}


def plan_text(p):
    """One-line description of how the question was understood, shown under the search bar."""
    parts = []
    if p["themes"]:
        parts.append("theme " + ", ".join(p["themes"]))
    if p["entities"]:
        parts.append(", ".join(p["entities"]))
    if p["kinds"]:
        parts.append(" or ".join(KIND_LABELS.get(k, k) for k in p["kinds"]))
    if p["statuses"]:
        parts.append("still open" if set(p["statuses"]) <= schema.ACTIVE else "status " + ", ".join(p["statuses"]))
    if p["year"]:
        parts.append(str(p["year"]))
    if p["since"]:
        parts.append("since " + p["since"])
    if p["mode"] in ("timeline", "value", "to_verify"):
        parts.append(MODE_LABELS[p["mode"]])
    return ", ".join(parts) or "all the notes close to your question"


def make_handler(app, fail_delay=1.0, web_dir=None):
    web_root = pathlib.Path(web_dir).resolve() if web_dir else None

    class Handler(BaseHTTPRequestHandler):
        server_version = "secondbrain"

        def log_message(self, *a):
            pass

        # -------------------------------------------------------- output
        def _send(self, status, body, ctype, cache="no-store"):
            data = body if isinstance(body, bytes) else body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", cache)
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def _json(self, status, obj):
            self._send(status, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

        def _auth(self):
            """The App of whoever is asking: the master token is the admin, a session token is its account."""
            got = self.headers.get("Authorization", "")
            if got.startswith("Bearer "):
                token = got[7:]
                if hmac.compare_digest(token.encode(), app.token.encode()):
                    return app.view(None)
                uid = app.accounts.check_token(token, app.token) if app.accounts.enabled() else None
                if uid:
                    return app.view(uid)
            time.sleep(fail_delay)
            raise ApiError(401, "Missing or wrong token.")

        # -------------------------------------------------------- routes
        def do_GET(self):
            try:
                url = urllib.parse.urlparse(self.path)
                path = url.path
                if path == "/healthz":
                    return self._json(200, {"ok": True})
                if web_root and not path.startswith("/api/"):
                    return self._spa(path)
                if path in ("/", "/index.html"):
                    return self._json(200, {"name": "secondbrain", "hint": "This is the API. Build the web app and start the server with --web web/apps/web/dist."})
                if path == "/api/auth-mode":                  # the login screen asks it before anybody is signed in
                    return self._json(200, {"accounts": app.accounts.enabled()})
                if path.startswith("/api/"):
                    me = self._auth()
                    qs = urllib.parse.parse_qs(url.query)
                    if path == "/api/session":
                        return self._json(200, me.session())
                    if path == "/api/graph":
                        g = me.graph()
                        g["vocab"] = me.vocab()
                        return self._json(200, g)
                    if path == "/api/note":
                        return self._json(200, me.note((qs.get("id") or [""])[0]))
                    if path == "/api/registry":
                        return self._json(200, me.registry())
                return self._json(404, {"error": "Not found."})
            except ApiError as e:
                self._json(e.status, {"error": e.msg, **e.extra})
            except Exception as e:                      # an error must not bring the server down nor leak details
                sys.stderr.write(f"GET error {self.path}: {e!r}\n")
                self._json(500, {"error": "Internal error."})

        def do_POST(self):
            try:
                if not self.path.startswith("/api/"):
                    return self._json(404, {"error": "Not found."})
                me = None if self.path == "/api/login" else self._auth()
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    raise ApiError(413, "Request too large.")
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    raise ApiError(400, "Invalid JSON.")
                if not isinstance(body, dict):
                    raise ApiError(400, "Invalid JSON.")
                if self.path == "/api/login":
                    return self._json(200, app.login(body, fail_delay))
                routes = {"/api/search": lambda: me.search(body.get("q")), "/api/preview": lambda: me.preview(body),
                          "/api/links": lambda: me.links(body), "/api/save": lambda: me.save(body),
                          "/api/quick": lambda: me.quick(body),
                          "/api/update": lambda: me.update(body), "/api/delete": lambda: me.delete(body),
                          "/api/registry/preview": lambda: me.registry_preview(body),
                          "/api/registry/save": lambda: me.registry_save(body),
                          "/api/registry/delete": lambda: me.registry_delete(body),
                          "/api/registry/merge": lambda: me.registry_merge(body)}
                fn = routes.get(self.path)
                if not fn:
                    return self._json(404, {"error": "Not found."})
                self._json(200, fn())
            except ApiError as e:
                self._json(e.status, {"error": e.msg, **e.extra})
            except Exception as e:
                sys.stderr.write(f"POST error {self.path}: {e!r}\n")
                self._json(500, {"error": "Internal error."})

        def _spa(self, path):
            """Compiled web app: the requested file if it exists, otherwise index.html for the routes of the app (/note/xyz)."""
            rel = urllib.parse.unquote(path).lstrip("/")
            p = (web_root / rel).resolve() if rel else web_root / "index.html"
            if p.is_dir():
                p = p / "index.html"
            inside = p == web_root or web_root in p.parents
            if inside and p.is_file():
                ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
                if p.suffix in (".js", ".mjs"):
                    ctype = "text/javascript; charset=utf-8"
                hashed = rel.startswith("assets/")
                return self._send(200, p.read_bytes(), ctype, cache="public, max-age=31536000, immutable" if hashed else "no-cache")
            if inside and "." not in pathlib.PurePosixPath(rel).name:
                return self._send(200, (web_root / "index.html").read_bytes(), "text/html; charset=utf-8", cache="no-cache")
            return self._json(404, {"error": "Not found."})

    return Handler


def make_server(app, port, host="127.0.0.1", fail_delay=1.0, web_dir=None):
    return ThreadingHTTPServer((host, port), make_handler(app, fail_delay, web_dir))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vault", default=os.environ.get("BRAIN_VAULT", ""))
    ap.add_argument("--ollama-url", default=os.environ.get("BRAIN_OLLAMA", "http://localhost:11434"))
    ap.add_argument("--model", default=os.environ.get("BRAIN_MODEL", "gemma4:e4b"))
    ap.add_argument("--label", default=os.environ.get("BRAIN_LABEL", "personal"))
    ap.add_argument("--planner", default=os.environ.get("BRAIN_PLANNER", "rules"), choices=["rules", "hybrid"])
    ap.add_argument("--port", type=int, default=int(os.environ.get("BRAIN_PORT", "8099")))
    ap.add_argument("--host", default=os.environ.get("BRAIN_HOST", "127.0.0.1"))
    ap.add_argument("--web", default=os.environ.get("BRAIN_WEB", ""), help="folder of the compiled web app to serve")
    ap.add_argument("--min-link-score", type=float, default=float(os.environ.get("BRAIN_MIN_LINK_SCORE", gb.MIN_LINK_SCORE)),
                    help="links lighter than this are dropped: 0.4 keeps more links, 0.6 only the well-backed ones")
    ap.add_argument("--embed-model", default=os.environ.get("BRAIN_EMBED_MODEL", "bge-m3"),
                    help="Ollama embedding model used for the \"similar meaning\" links; empty to turn them off")
    ap.add_argument("--semantic-min", type=float, default=float(os.environ.get("BRAIN_SEMANTIC_MIN", gb.SEMANTIC_MIN)),
                    help="minimum cosine similarity for a \"similar meaning\" link (calibrate with graph_eval.py --embed)")
    a = ap.parse_args()
    gb.MIN_LINK_SCORE = a.min_link_score
    gb.SEMANTIC_MIN = a.semantic_min
    if not a.vault:
        sys.exit("Give the vault folder: --vault FOLDER (or BRAIN_VAULT).")
    token = os.environ.get("BRAIN_TOKEN", "")
    if not token and a.host in ("127.0.0.1", "localhost"):
        token = "local-" + os.urandom(12).hex()
        print(f"No BRAIN_TOKEN: temporary token for this local trial: {token}")
    try:
        app = App(a.vault, token, a.ollama_url, a.model, a.label, a.planner, os.environ.get("BRAIN_TODAY"),
                  embed_model=a.embed_model.strip(), sem_min=a.semantic_min)
    except gs.StoreError as e:
        sys.exit(str(e))
    if a.web and not (pathlib.Path(a.web) / "index.html").is_file():
        sys.exit(f"No index.html in {a.web}: run  pnpm build  in the web/ folder first.")
    srv = make_server(app, a.port, a.host, web_dir=a.web or None)
    if app.store.embedder:
        # The first run embeds every note (a minute or two on CPU): do it in the background, the app is usable meanwhile.
        threading.Thread(target=app.store.embed_pending, daemon=True).start()
    print(f"Network \"{a.label}\": {len(app.store.notes)} notes, {len(app.store.links)} links. http://{a.host}:{a.port}")
    for e in app.store.errors:
        print("  note ignored:", e)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
