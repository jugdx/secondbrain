#!/usr/bin/env python3
"""graph_server: the API of the note network (graph, search, add, edit and delete a note), plus the compiled web app if you ask for it.

  BRAIN_TOKEN=...      access token, typed once in the browser (20 characters minimum; openssl rand -hex 24)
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
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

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
                 embed_model="", sem_min=None, embedder=None):
        if not isinstance(token, str) or len(token) < 20:
            raise SystemExit("BRAIN_TOKEN is missing or too short (20 characters minimum). Generate one: openssl rand -hex 24")
        themes, registry = gs.load_vault_config(vault)
        if embed_model and not embedder:
            embedder = lambda texts: ollama.embed(ollama_url, texts, embed_model, timeout=120)
        self.store = gs.Store(vault, themes, registry, embedder if embed_model else None, embed_model, sem_min)
        self.themes_help = schema.load_themes_help()
        self.token, self.ollama_url, self.model = token, ollama_url, model
        self.label, self.planner, self.timeout = label, planner, timeout
        self._today = today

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
                  "status": n["status"], "degree": deg.get(n["id"], 0), "tone": n["feeling"]["label"]} for n in notes]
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
                "keywords", "feeling", "status", "attribute", "value")
        out = {k: n[k] for k in keep}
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
        system = schema.build_prompt(self.store.themes, self.store.registry, written_on, self.themes_help)
        try:
            raw = ollama.chat_json(self.ollama_url, self.model, system, text, schema.build_schema(self.store.themes),
                                   self.timeout, retries=1)
        except RuntimeError:
            raw = {}
            warning = "The model is not answering: fill the card by hand, the note will be saved as it is."
        card = schema.clean(raw, text, written_on, self.store.themes, self.store.registry)
        card["title"] = gs.one_title(card.get("title"), text)
        replace = body.get("id") if isinstance(body.get("id"), str) else None   # editing: not linked to its own old version
        _, links = self.store.preview_links(card, text, written_on, replace_id=replace)
        return {"card": public_card(card), "links": links, "warning": warning, "written_on": written_on}

    def links(self, body):
        text, written_on = self._text(body), self._date(body)
        card = body.get("card") if isinstance(body.get("card"), dict) else {}
        replace = body.get("id") if isinstance(body.get("id"), str) else None   # editing: not linked to its own old version
        _, links = self.store.preview_links(card, text, written_on, replace_id=replace)
        return {"links": links}

    def _clean_card(self, body, text, written_on):
        card = body.get("card") if isinstance(body.get("card"), dict) else {}
        clean = schema.clean(card, text, written_on, self.store.themes, self.store.registry, custom_themes=True)
        clean["title"] = gs.one_title(card.get("title"), text)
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
        return {"id": nid}

    # ------------------------------------------------------------ editing and deleting a note
    def update(self, body):
        note_id = body.get("id")
        if not isinstance(note_id, str) or not note_id:
            raise ApiError(400, "Missing note id.")
        text = self._text(body)
        self._check_secrets(text, bool(body.get("force")))
        notes, _, _ = self.store.snapshot()
        old = next((n for n in notes if n["id"] == note_id), None)
        if not old:
            raise ApiError(404, "Note not found.")
        clean = self._clean_card(body, text, old["written_on"])       # the writing date never changes
        try:
            self.store.update(note_id, clean, text)
        except gs.NoteNotFound:
            raise ApiError(404, "Note not found.")
        except (gs.StoreError, OSError) as e:
            raise ApiError(500, f"Could not write the note: {e}")
        return {"id": note_id}

    def delete(self, body):
        note_id = body.get("id")
        if not isinstance(note_id, str) or not note_id:
            raise ApiError(400, "Missing note id.")
        try:
            self.store.delete(note_id)
        except gs.NoteNotFound:
            raise ApiError(404, "Note not found.")
        except (gs.StoreError, OSError) as e:
            raise ApiError(500, f"Could not delete the note: {e}")
        return {"id": note_id}

    # ------------------------------------------------------------ registry: the people and things, edited in the web app
    def registry(self):
        entries, unregistered = self.store.registry_entries()
        return {"entries": entries, "unregistered": unregistered, "categories": schema.CATEGORIES}

    def _entry(self, body):
        try:
            entry = schema.clean_registry_entry(body.get("entry"))
        except ValueError as e:
            raise ApiError(400, str(e))
        previous = body.get("previous")
        if previous is not None and not isinstance(previous, str):
            raise ApiError(400, "Invalid previous name.")
        return entry, previous or None

    def registry_preview(self, body):
        entry, previous = self._entry(body)
        try:
            return self.store.registry_preview(entry, previous)
        except gs.StoreError as e:
            raise ApiError(409, str(e))

    def registry_save(self, body):
        entry, previous = self._entry(body)
        try:
            self.store.registry_save(entry, previous)
        except gs.StoreError as e:
            raise ApiError(409, str(e))
        return self.registry()

    def registry_delete(self, body):
        name = body.get("name")
        if not isinstance(name, str) or not name:
            raise ApiError(400, "Missing name.")
        try:
            self.store.registry_delete(name)
        except gs.StoreError as e:
            raise ApiError(409, str(e))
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
            got = self.headers.get("Authorization", "")
            ok = got.startswith("Bearer ") and hmac.compare_digest(got[7:].encode(), app.token.encode())
            if not ok:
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
                if path.startswith("/api/"):
                    self._auth()
                    qs = urllib.parse.parse_qs(url.query)
                    if path == "/api/graph":
                        g = app.graph()
                        g["vocab"] = app.vocab()
                        return self._json(200, g)
                    if path == "/api/note":
                        return self._json(200, app.note((qs.get("id") or [""])[0]))
                    if path == "/api/registry":
                        return self._json(200, app.registry())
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
                self._auth()
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    raise ApiError(413, "Request too large.")
                try:
                    body = json.loads(self.rfile.read(n) or b"{}")
                except ValueError:
                    raise ApiError(400, "Invalid JSON.")
                if not isinstance(body, dict):
                    raise ApiError(400, "Invalid JSON.")
                routes = {"/api/search": lambda: app.search(body.get("q")), "/api/preview": lambda: app.preview(body),
                          "/api/links": lambda: app.links(body), "/api/save": lambda: app.save(body),
                          "/api/update": lambda: app.update(body), "/api/delete": lambda: app.delete(body),
                          "/api/registry/preview": lambda: app.registry_preview(body),
                          "/api/registry/save": lambda: app.registry_save(body),
                          "/api/registry/delete": lambda: app.registry_delete(body)}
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
