#!/usr/bin/env python3
"""graph_store: the notes of the network, on disk.

One note = one markdown file in <vault>/notes/. That file is the source of truth: you can read it, fix it by hand, back it up
with ZFS snapshots. The graph (links, search index) is always recomputed from the files.

    ---
    id: 20261227-134501
    written_on: 2026-12-27
    card: {"kind": "observation", "event_date": "2026-12-26", ...}
    ---
    Original text of the note, as you wrote it.

Standard library only.
"""
import datetime
import hashlib
import json
import pathlib
import re
import threading

import graph_brain as gb
import lang_fr as lang
import schema

HERE = pathlib.Path(__file__).resolve().parent
FRONT = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.S)
CARD_KEYS = ("title", "kind", "event_date", "date_uncertain", "confidence", "entities", "themes", "keywords", "feeling",
             "status", "impact", "attribute", "value", "shared_with")

# Things that must not end up in a note file. The words in the "password" pattern are English plus the French ones of the language pack.
SECRET_PATTERNS = [
    (r"\bsk-[A-Za-z0-9_-]{16,}", "API key (sk-...)"),
    (r"\bAKIA[0-9A-Z]{16}\b", "AWS key"),
    (r"\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{10,}", "JWT token"),
    (r"(?i)\b(?:password|passwd|" + lang.SECRET_WORDS + r"|token|secret|api[ _-]?key)\b\s*[:=]\s*\S+", "password or token"),
    (r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){4,7}\b", "IBAN"),
    (r"https://(?:discord(?:app)?\.com/api/webhooks|hooks\.slack\.com)/\S+", "webhook URL"),
    (r"\b(?:\d[ -]?){13,19}\b", "card number"),
]


def find_secrets(text):
    return [label for pat, label in SECRET_PATTERNS if re.search(pat, text)]


class StoreError(Exception):
    pass


class NoteNotFound(StoreError):
    pass


def render_note(note_id, written_on, card, text):
    c = {k: card[k] for k in CARD_KEYS if k in card and not (k == "shared_with" and not card[k])}
    return f"---\nid: {note_id}\nwritten_on: {written_on}\ncard: {json.dumps(c, ensure_ascii=False, separators=(',', ':'))}\n---\n{text.strip()}\n"


def parse_note(raw):
    """File content -> (id, written_on, card, text). Raises StoreError if the file is not a valid note."""
    m = FRONT.match(raw)
    if not m:
        raise StoreError("missing header")
    head, body = m.group(1), m.group(2).strip()
    kv = {}
    for line in head.split("\n"):
        k, _, v = line.partition(":")
        kv[k.strip()] = v.strip()
    try:
        card = json.loads(kv.get("card", ""))
        datetime.date.fromisoformat(kv.get("written_on", ""))
    except (ValueError, TypeError):
        raise StoreError("unreadable card or written_on date")
    if not kv.get("id") or not isinstance(card, dict) or not body:
        raise StoreError("missing fields")
    return kv["id"], kv["written_on"], card, body


def to_graph_note(note_id, written_on, card, text, themes, registry):
    """Card from disk -> note in the engine's format (fields always complete, values outside the vocabulary removed)."""
    c = schema.clean(card, text, written_on, themes, registry, custom_themes=True)
    # entities added by hand (or confirmed when saving) are kept even if the word is not in the text ("my son" -> Noé)
    have = {schema.fold(e["name"]) for e in c["entities"]}
    for e in card.get("entities") or []:
        if isinstance(e, dict) and isinstance(e.get("name"), str):
            name = schema.one_line(e["name"])[:60]
            canon = next((n for n, info in registry.items() if schema.fold(name) in {schema.fold(n)} | {schema.fold(a) for a in info.get("aliases", [])}), None)
            name = canon or name
            if name and schema.fold(name) not in have and len(c["entities"]) < 12:
                have.add(schema.fold(name))
                cat = e.get("category") if e.get("category") in schema.CATEGORIES else "object"
                c["entities"].append({"name": name, "category": cat})
    c["id"] = note_id
    c["written_on"] = written_on
    c["text"] = text
    c["title"] = one_title(card.get("title"), text)
    c.pop("validity", None)
    c["shared_with"] = clean_shared(card.get("shared_with"))
    c["owner"] = None                      # set to the account id for a note that another account shared with us
    return c


def clean_shared(value):
    """List of account ids a note or an entry is shared with: lowercase ids, no duplicates."""
    out = []
    for x in value if isinstance(value, list) else []:
        if isinstance(x, str) and re.fullmatch(r"[a-z][a-z0-9_-]{1,31}", x) and x not in out:
            out.append(x)
    return out


def read_cards(directory):
    """(id, written_on, card, text) of every readable note file of a notes folder."""
    out = []
    for p in sorted(pathlib.Path(directory).glob("*.md")):
        try:
            out.append(parse_note(p.read_text(encoding="utf-8")))
        except (StoreError, OSError, UnicodeDecodeError):
            continue
    return out


def one_title(title, text):
    t = schema.one_line(title or "").strip("\"«» ")[:100]
    if t:
        return t
    words = schema.one_line(text).split(" ")[:8]
    return " ".join(words).rstrip(".,;:!?…") or "Note"


class Store:
    """Loads the vault, computes the graph, adds notes. Safe to use from several threads."""

    def __init__(self, vault, themes=None, registry=None, embedder=None, embed_model="", sem_min=None, foreign=None):
        """``embedder(texts) -> vectors`` (or None) turns on the "similar meaning" links; vectors are cached in the vault.

        ``foreign() -> (notes, registry)``: what the other accounts share with this one. ``notes`` is a list of
        ``(owner, id, written_on, card, text)``, ``registry`` the shared entries (each with an ``owner``)."""
        self.vault = pathlib.Path(vault)
        self.dir = self.vault / "notes"
        if not self.dir.is_dir():
            raise StoreError(f"folder not found: {self.dir} (is the vault mounted?)")
        self.themes = themes or schema.load_themes()
        self.registry = registry if registry is not None else {}
        self.foreign = foreign
        self.foreign_registry = {}
        self.errors = []
        self._lock = threading.Lock()          # protects the state read by requests
        self._wlock = threading.Lock()         # one write at a time
        self.notes, self.links, self.index = [], [], None
        self.embedder, self.embed_model, self.sem_min = embedder, embed_model, sem_min
        self._vecs = {}                        # note id -> (hash of the embedded text, vector)
        self._sims = {}                        # cache of cosines between notes
        self._elock = threading.Lock()         # one embedding batch at a time
        self.embed_error = ""
        self._cache = self.vault / ".embeddings.json"
        self._load_cache()
        self.reload()

    # ------------------------------------------------------------ embeddings (optional, "similar meaning" links)
    @staticmethod
    def _embed_text(n):
        return f"{n['title']}\n{n['text']}"

    def _hash(self, n):
        return hashlib.sha1(f"{self.embed_model}\n{self._embed_text(n)}".encode("utf-8")).hexdigest()[:16]

    def _load_cache(self):
        if not self.embedder:
            return
        try:
            d = json.loads(self._cache.read_text(encoding="utf-8"))
            if d.get("model") == self.embed_model:
                self._vecs = {i: (v["h"], v["v"]) for i, v in d["notes"].items()}
        except (OSError, ValueError, KeyError, TypeError):
            self._vecs = {}

    def _save_cache(self):
        data = {"model": self.embed_model, "notes": {i: {"h": h, "v": v} for i, (h, v) in self._vecs.items()}}
        tmp = self._cache.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
            tmp.replace(self._cache)
        except OSError:
            pass                                # the cache is an optimisation: the vault stays usable read-only

    def embedding_status(self):
        notes, _, _ = self.snapshot()
        done = sum(1 for n in notes if n["id"] in self._vecs and self._vecs[n["id"]][0] == self._hash(n))
        return {"enabled": bool(self.embedder), "done": done, "total": len(notes), "error": self.embed_error}

    def embed_pending(self, batch=16):
        """Embeds the notes that have no (up to date) vector, then recomputes the links. Returns True if anything changed."""
        if not self.embedder:
            return False
        with self._elock:
            notes, _, _ = self.snapshot()
            todo = [n for n in notes if self._vecs.get(n["id"], (None,))[0] != self._hash(n)]
            changed = False
            for k in range(0, len(todo), batch):
                chunk = todo[k:k + batch]
                try:
                    vs = self.embedder([self._embed_text(n) for n in chunk])
                    if len(vs) != len(chunk):
                        raise RuntimeError("unexpected number of embeddings")
                except Exception as e:           # Ollama down, model not pulled...: links fall back to the rules
                    self.embed_error = str(e)
                    break
                self.embed_error = ""
                for n, v in zip(chunk, vs):
                    self._vecs[n["id"]] = (self._hash(n), v)
                changed = True
            if changed:
                self._save_cache()
                self.reload()
            return changed

    def _vectors(self, notes):
        return {n["id"]: self._vecs[n["id"]][1] for n in notes
                if n["id"] in self._vecs and self._vecs[n["id"]][0] == self._hash(n)}

    # ------------------------------------------------------------ reading
    @property
    def engine_registry(self):
        """What the engine reads: our entries, plus the ones other accounts share with us (ours win on the same name)."""
        return {**self.foreign_registry, **self.registry}

    def reload(self):
        notes, errors = [], []
        foreign_notes = []
        if self.foreign:
            try:
                foreign_notes, self.foreign_registry = self.foreign()
            except Exception as e:                       # a broken vault of another account must not break ours
                errors.append(f"shared notes: {e}")
                foreign_notes, self.foreign_registry = [], {}
        registry = self.engine_registry
        for p in sorted(self.dir.glob("*.md")):
            try:
                nid, written_on, card, text = parse_note(p.read_text(encoding="utf-8"))
                notes.append(to_graph_note(nid, written_on, card, text, self.themes, registry))
            except (StoreError, OSError, UnicodeDecodeError) as e:
                errors.append(f"{p.name}: {e}")
        ids = [n["id"] for n in notes]
        if len(ids) != len(set(ids)):
            dup = sorted({i for i in ids if ids.count(i) > 1})
            errors.append("duplicate ids: " + ", ".join(dup))
            seen, uniq = set(), []
            for n in notes:
                if n["id"] not in seen:
                    seen.add(n["id"])
                    uniq.append(n)
            notes = uniq
        for owner, nid, written_on, card, text in foreign_notes:        # read-only: the id carries the owner
            n = to_graph_note(f"{owner}:{nid}", written_on, card, text, self.themes, registry)
            n["owner"], n["shared_with"] = owner, []
            notes.append(n)
        vecs = self._vectors(notes) if self.embedder else None
        links = gb.build_links(notes, vecs, sem_min=self.sem_min, sims=self._sims)
        # Search keeps using the links backed by the cards only: "similar meaning" links are shown, not searched through.
        index = gb.Index(notes, gb.search_links(links), registry, self.themes)
        with self._lock:
            self.notes, self.links, self.index, self.errors = notes, links, index, errors

    def snapshot(self):
        with self._lock:
            return self.notes, self.links, self.index

    # ------------------------------------------------------------ writing
    def new_id(self, now=None):
        now = now or datetime.datetime.now()
        base = now.strftime("%Y%m%d-%H%M%S")
        existing = {p.stem for p in self.dir.glob("*.md")}
        nid, k = base, 1
        while nid in existing:
            k += 1
            nid = f"{base}-{k}"
        return nid

    def add(self, card, text, written_on, now=None):
        """Write the note (never over another one), recompute the graph, return the id."""
        text = text.strip()
        if not text:
            raise StoreError("empty note")
        datetime.date.fromisoformat(written_on)
        with self._wlock:
            for _ in range(5):
                nid = self.new_id(now)
                path = self.dir / f"{nid}.md"
                try:
                    with open(path, "x", encoding="utf-8") as f:       # "x": fail rather than overwrite
                        f.write(render_note(nid, written_on, card, text))
                    break
                except FileExistsError:
                    continue
            else:
                raise StoreError("could not find a free file name")
            self.reload()
        # outside the write lock: one embedding call for the new note (the backlog, if any, goes along)
        self.embed_pending()
        return nid

    def _find(self, note_id):
        """File of a note, found by the id in its header (never built from the id: no path can escape the vault)."""
        for p in sorted(self.dir.glob("*.md")):
            try:
                nid, written_on, _, _ = parse_note(p.read_text(encoding="utf-8"))
            except (StoreError, OSError, UnicodeDecodeError):
                continue
            if nid == note_id:
                return p, written_on
        raise NoteNotFound("Note not found.")

    def update(self, note_id, card, text):
        """Rewrite a note (same id, same writing date), recompute the graph and the vector of the new text."""
        text = text.strip()
        if not text:
            raise StoreError("empty note")
        with self._wlock:
            path, written_on = self._find(note_id)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(render_note(note_id, written_on, card, text), encoding="utf-8")
            tmp.replace(path)                                     # atomic: a crash never leaves half a note
            self.reload()
        self.embed_pending()                                      # the text changed: its hash no longer matches

    def delete(self, note_id):
        """Move a note to <vault>/trash (nothing is erased: put the file back in notes/ to restore it)."""
        with self._wlock:
            path, _ = self._find(note_id)
            trash = self.vault / "trash"
            trash.mkdir(exist_ok=True)
            dest = trash / path.name
            if dest.exists():
                dest = trash / f"{path.stem}.{datetime.datetime.now():%Y%m%d%H%M%S}.md"
            path.replace(dest)
            self._vecs.pop(note_id, None)
            self._save_cache()
            self.reload()

    # ------------------------------------------------------------ registry (people and things), edited from the web app
    def _read_cards(self):
        """(id, written_on, card, text) of every readable note file of this vault."""
        return read_cards(self.dir)

    def registry_entries(self):
        """Entries with the number of notes that mention them, plus the entities seen in notes but missing from the registry."""
        notes, _, _ = self.snapshot()
        count, cat, shown = {}, {}, {}
        for n in notes:
            for e in n["entities"]:
                k = schema.fold(e["name"])
                count[k] = count.get(k, 0) + 1
                cat.setdefault(k, e["category"])
                shown.setdefault(k, e["name"])
        registry = self.registry
        entries = [{"name": name, "category": info.get("category", "object"), "aliases": list(info.get("aliases", [])),
                    "description": info.get("description", ""), "date": info.get("date", ""),
                    "shared_with": clean_shared(info.get("shared_with")), "owner": None,
                    "notes": count.get(schema.fold(name), 0)} for name, info in registry.items()]
        for name, info in self.foreign_registry.items():            # what other accounts share with us: shown, never edited here
            if name not in registry:
                entries.append({"name": name, "category": info.get("category", "object"), "aliases": list(info.get("aliases", [])),
                                "description": info.get("description", ""), "date": info.get("date", ""),
                                "shared_with": [], "owner": info.get("owner"), "notes": count.get(schema.fold(name), 0)})
        known = {schema.fold(n) for n in self.engine_registry} | {schema.fold(a) for i in self.engine_registry.values() for a in i.get("aliases", [])}
        unregistered = sorted(({"name": shown[k], "category": cat[k], "notes": c} for k, c in count.items() if k not in known),
                              key=lambda e: (-e["notes"], e["name"].lower()))
        return entries, unregistered

    def _registry_after(self, entry, previous=None):
        """The registry as it would be once ``entry`` is saved (``previous``: the name it has now, when editing). Raises StoreError."""
        reg = {n: dict(i) for n, i in self.registry.items()}
        if previous is not None and previous not in reg:
            raise StoreError("This entry does not exist any more.")
        name = entry["name"]
        for other in reg:
            if other != previous and schema.fold(other) == schema.fold(name):
                raise StoreError(f"\"{other}\" is already in the registry: edit it instead of adding it again.")
        aliases = list(entry["aliases"])
        if previous and previous != name and schema.fold(previous) not in {schema.fold(a) for a in aliases}:
            aliases.insert(0, previous)                    # the old name stays recognised, in the notes already written
        for a in aliases:
            for other in reg:
                if other != previous and schema.fold(other) == schema.fold(a):
                    raise StoreError(f"\"{a}\" is the name of \"{other}\": an alias cannot be the name of another entry.")
        value = {"category": entry["category"], "aliases": aliases}
        if entry["description"]:
            value["description"] = entry["description"]
        if entry["date"]:
            value["date"] = entry["date"]
        if entry.get("shared_with"):
            value["shared_with"] = list(entry["shared_with"])
        out = {}
        for n, i in reg.items():                            # same position in the file when it is renamed
            if n == previous:
                out[name] = value
            else:
                out[n] = i
        out.setdefault(name, value)
        return out

    def _write_registry(self, reg):
        path = self.vault / "registry.json"
        tmp = path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            tmp.replace(path)                               # atomic: a crash never leaves half a registry
        except OSError as e:
            raise StoreError(f"Could not write registry.json (is the vault writable?): {e}")

    def registry_preview(self, entry, previous=None):
        """Notes that would start (or stop) being linked to this entry if it were saved as it is. Writes nothing."""
        after = self._registry_after(entry, previous)
        was, now = previous or entry["name"], entry["name"]
        gained, lost = [], []
        for nid, written_on, card, text in self._read_cards():
            before = {e["name"] for e in to_graph_note(nid, written_on, card, text, self.themes, self.engine_registry)["entities"]}
            later = to_graph_note(nid, written_on, card, text, self.themes, {**self.foreign_registry, **after})
            names = {e["name"] for e in later["entities"]}
            item = {"id": nid, "title": later["title"]}
            if now in names and was not in before:
                gained.append(item)
            elif was in before and now not in names:
                lost.append(item)
        return {"gained": gained, "lost": lost}

    def registry_save(self, entry, previous=None):
        """Add or edit an entry. A new name is written in every note that has the old one (the old name stays as an alias)."""
        with self._wlock:
            after = self._registry_after(entry, previous)
            self._write_registry(after)                     # first: the old name is an alias, so nothing is lost if we stop here
            self.registry = after
            if previous and previous != entry["name"]:
                for nid, written_on, card, text in self._read_cards():
                    ents = card.get("entities")
                    if not isinstance(ents, list):
                        continue
                    changed, seen, out = False, set(), []
                    for e in ents:
                        if isinstance(e, dict) and isinstance(e.get("name"), str) and schema.fold(e["name"]) == schema.fold(previous):
                            e, changed = dict(e, name=entry["name"]), True
                        key = schema.fold(e.get("name", "")) if isinstance(e, dict) else None
                        if key is not None and key in seen:
                            changed = True
                            continue
                        seen.add(key)
                        out.append(e)
                    if changed:
                        path, _ = self._find(nid)
                        tmp = path.with_suffix(".tmp")
                        tmp.write_text(render_note(nid, written_on, dict(card, entities=out), text), encoding="utf-8")
                        tmp.replace(path)
            self.reload()

    def registry_delete(self, name):
        """Remove an entry. The notes are not touched: they keep the name as a plain entity."""
        with self._wlock:
            if name not in self.registry:
                raise StoreError("This entry does not exist any more.")
            after = {n: i for n, i in self.registry.items() if n != name}
            self._write_registry(after)
            self.registry = after
            self.reload()

    # ------------------------------------------------------------ links of a note that is not saved yet
    def preview_links(self, card, text, written_on, replace_id=None):
        """Links the new note would have, without writing anything (the draft is embedded too, if possible).

        ``replace_id``: the draft is a new version of that note, which must not link to its own old version."""
        notes, _, _ = self.snapshot()
        if replace_id:
            notes = [n for n in notes if n["id"] != replace_id]
        new = to_graph_note("__new__", written_on, card, text, self.themes, self.engine_registry)
        vecs = None
        if self.embedder:
            vecs = self._vectors(notes)
            try:
                vecs["__new__"] = self.embedder([self._embed_text(new)])[0]
            except Exception as e:
                self.embed_error = str(e)
                vecs = None
        links = [l for l in gb.build_links(notes + [new], vecs, sem_min=self.sem_min, sims=None if vecs is None else {})
                 if "__new__" in (l["a"], l["b"])]
        by_id = {n["id"]: n for n in notes}
        out = []
        for l in sorted(links, key=lambda l: -l["score"]):
            other = l["b"] if l["a"] == "__new__" else l["a"]
            out.append({"id": other, "title": by_id[other]["title"], "weight": l["weight"], "why": l["why"],
                        "types": l["types"], "quality": l["quality"], "tier": l["tier"], "score": l["score"],
                        "points": l["points"]})
        return new, out

    def neighbors(self, note_id):
        notes, links, _ = self.snapshot()
        by_id = {n["id"]: n for n in notes}
        out = []
        for l in sorted((l for l in links if note_id in (l["a"], l["b"])), key=lambda l: -l["score"]):
            other = l["b"] if l["a"] == note_id else l["a"]
            out.append({"id": other, "title": by_id[other]["title"], "weight": l["weight"], "why": l["why"],
                        "types": l["types"], "quality": l["quality"], "tier": l["tier"], "score": l["score"],
                        "points": l["points"]})
        return out


def load_vault_config(vault):
    """Themes and registry specific to a vault (themes.json and registry.json at the root of the vault); default themes otherwise."""
    vault = pathlib.Path(vault)
    t = vault / "themes.json"
    r = vault / "registry.json"
    themes = schema.load_themes(str(t)) if t.exists() else schema.load_themes()
    registry = schema.load_registry(str(r)) if r.exists() else {}
    return themes, registry
