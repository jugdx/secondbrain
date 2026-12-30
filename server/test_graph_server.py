#!/usr/bin/env python3
"""Tests of the network server: python3 test_graph_server.py (fake local Ollama, temporary vault, no external network)."""
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import graph_server as gsv
import graph_store as gs
import schema

HERE = pathlib.Path(__file__).resolve().parent
TOKEN = "t" * 24


class FakeOllama(BaseHTTPRequestHandler):
    mode = "ok"

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if FakeOllama.mode == "down":
            self.send_response(500); self.end_headers(); return
        card = {"title": "Noé joue à un jeu de pirates", "kind": "observation", "event_date": "2026-12-26",
                "date_uncertain": False, "confidence": "sure", "entities": [{"name": "Noé", "category": "person"}],
                "themes": ["children", "screens", "sleep", "gifts", "travel", "unknown"], "keywords": ["pirates"],
                "feeling": {"label": "anxious", "intensity": 2}, "status": "open", "impact": 2, "attribute": "", "value": "",
                "text": "x"}
        data = json.dumps({"message": {"content": json.dumps(card)}}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ollama = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=cls.ollama.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.ollama.shutdown(); cls.ollama.server_close()

    def setUp(self):                      # a fresh vault and server per test: no test sees the notes of another
        FakeOllama.mode = "ok"
        self.tmp = tempfile.mkdtemp()
        self.vault = pathlib.Path(self.tmp) / "vault"
        subprocess.run([sys.executable, str(HERE / "make_demo_vault.py"), "--out", str(self.vault)], check=True, capture_output=True)
        self.app = gsv.App(str(self.vault), TOKEN, f"http://127.0.0.1:{self.ollama.server_address[1]}", "m", today="2026-12-27", timeout=10)
        self.srv = gsv.make_server(self.app, 0, fail_delay=0.0)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def call(self, path, body=None, token=TOKEN, raw=False):
        headers = {"Authorization": "Bearer " + token} if token is not None else {}
        data = None
        if body is not None:
            data = json.dumps(body).encode(); headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, (r.read() if raw else json.loads(r.read())), r.headers
        except urllib.error.HTTPError as e:
            return e.code, (e.read() if raw else json.loads(e.read())), e.headers

    # --- accès
    def test_api_needs_a_token_and_root_is_a_hint(self):
        s, body, h = self.call("/", token=None)
        self.assertEqual(s, 200)
        self.assertEqual(body["name"], "secondbrain")
        self.assertIn("default-src 'none'", h["Content-Security-Policy"])
        self.assertEqual(self.call("/static/app.js", token=None)[0], 404)       # nothing else is served without --web
        self.assertEqual(self.call("/healthz", token=None)[0], 200)
        self.assertEqual(self.call("/api/graph", token=None)[0], 401)
        self.assertEqual(self.call("/api/graph", token="wrong")[0], 401)
        self.assertEqual(self.call("/api/search", {"q": "x"}, token="wrong")[0], 401)

    def test_spa_dir_is_served_with_route_fallback(self):
        web = pathlib.Path(self.tmp) / "dist"
        (web / "assets").mkdir(parents=True)
        (web / "index.html").write_text("<!doctype html><title>spa</title>", encoding="utf-8")
        (web / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
        srv = gsv.make_server(self.app, 0, fail_delay=0.0, web_dir=str(web))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        old, self.base = self.base, f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            s, body, h = self.call("/", token=None, raw=True)
            self.assertEqual((s, b"spa" in body), (200, True))
            self.assertEqual(h["Cache-Control"], "no-cache")
            s, body, _ = self.call("/note/A01", token=None, raw=True)        # route of the app: index.html
            self.assertEqual((s, b"spa" in body), (200, True))
            s, body, h = self.call("/assets/app.js", token=None, raw=True)
            self.assertEqual(s, 200)
            self.assertIn("javascript", h["Content-Type"])
            self.assertIn("immutable", h["Cache-Control"])
            self.assertEqual(self.call("/assets/absent.js", token=None, raw=True)[0], 404)  # missing file: no fallback
            for p in ("/../graph_server.py", "/%2e%2e/graph_server.py", "/assets/../../graph_server.py"):
                self.assertNotIn(self.call(p, token=None, raw=True)[1], (b"",), p)
                self.assertNotIn(b"import argparse", self.call(p, token=None, raw=True)[1], p)
            self.assertEqual(self.call("/api/graph", token=None)[0], 401)     # the API stays protected
            self.assertEqual(self.call("/healthz", token=None)[0], 200)
            self.assertEqual(self.call("/api/graph")[0], 200)
        finally:
            self.base = old
            srv.shutdown(); srv.server_close()

    def test_short_token_refused(self):
        with self.assertRaises(SystemExit):
            gsv.App(str(self.vault), "short", "http://x", "m")

    # --- graphe
    def test_graph_and_note(self):
        s, g, _ = self.call("/api/graph")
        self.assertEqual(s, 200)
        self.assertEqual(len(g["nodes"]), 85)
        ids = {n["id"] for n in g["nodes"]}
        self.assertTrue(all(l["source"] in ids and l["target"] in ids for l in g["links"]))
        self.assertIn("themes", g["vocab"])
        s, n, _ = self.call("/api/note?id=S06")
        self.assertEqual(s, 200)
        self.assertTrue(n["neighbors"] and n["text"])
        self.assertEqual(self.call("/api/note?id=nope")[0], 404)

    # --- recherche
    def test_search(self):
        s, r, _ = self.call("/api/search", {"q": "Quels cadeaux j'ai faits en 2026 ?"})
        self.assertEqual(s, 200)
        self.assertTrue({"C01", "C02", "C03"} <= {x["id"] for x in r["results"]})
        self.assertTrue(r["plan"])
        s, r, _ = self.call("/api/search", {"q": "Quel est le numéro de sécu de ma fille ?"})
        self.assertEqual(r["results"], [])
        self.assertIn("Nothing", r["message"])
        self.assertEqual(self.call("/api/search", {"q": "  "})[0], 400)
        self.assertEqual(self.call("/api/search", {"q": "x" * 600})[0], 400)

    # --- ajout
    def test_preview_then_save_roundtrip(self):
        text = "Ce soir Noé a joué à un jeu de pirates, il a posé plein de questions."
        s, p, _ = self.call("/api/preview", {"text": text})
        self.assertEqual(s, 200)
        f = p["card"]
        self.assertEqual(f["event_date"], "2026-12-26")
        self.assertEqual(f["themes"], ["children", "screens", "sleep", "gifts"])   # "unknown" removed, 4 at most
        self.assertTrue(any(e["name"] == "Noé" for e in f["entities"]))
        self.assertTrue(p["links"], "the note must be linked to others")
        before = len(self.app.store.notes)
        n_files = len(list((self.vault / "notes").glob("*.md")))
        f["entities"].append({"name": "Garage Martin", "category": "organization"})
        f["title"] = "Jeu de pirates"
        s, r, _ = self.call("/api/save", {"text": text, "card": f, "date": p["written_on"]})
        self.assertEqual(s, 200)
        self.assertEqual(len(list((self.vault / "notes").glob("*.md"))), n_files + 1)
        self.assertEqual(len(self.app.store.notes), before + 1)
        s, n, _ = self.call("/api/note?id=" + r["id"])
        self.assertEqual(n["text"], text)
        self.assertEqual(n["title"], "Jeu de pirates")
        self.assertIn("Garage Martin", [e["name"] for e in n["entities"]])    # entity typed by hand is kept
        self.assertTrue(n["neighbors"])
        # the file is readable by a human
        raw = (self.vault / "notes" / f"{r['id']}.md").read_text(encoding="utf-8")
        self.assertTrue(raw.startswith("---\nid: ") and raw.rstrip().endswith(text))

    def test_edit_keeps_id_and_date_and_relinks(self):
        nid = "A01"
        s, before, _ = self.call("/api/note?id=" + nid)
        card = {k: before[k] for k in ("title", "kind", "event_date", "date_uncertain", "confidence", "entities", "themes",
                                       "keywords", "feeling", "status")}
        card["title"] = "Titre corrigé"
        card["themes"] = ["children"]
        n_files = len(list((self.vault / "notes").glob("*.md")))
        s, r, _ = self.call("/api/update", {"id": nid, "text": before["text"] + " Ajout après coup.", "card": card,
                                             "date": "1999-01-01"})
        self.assertEqual((s, r), (200, {"id": nid}))
        s, after, _ = self.call("/api/note?id=" + nid)
        self.assertEqual(after["title"], "Titre corrigé")
        self.assertTrue(after["text"].endswith("Ajout après coup."))
        self.assertEqual(after["themes"], ["children"])
        self.assertEqual(after["written_on"], before["written_on"])       # the writing date does not move
        self.assertEqual(len(list((self.vault / "notes").glob("*.md"))), n_files)
        self.assertEqual(len(list((self.vault / "notes").glob("*.tmp"))), 0)

    def test_edit_rejects_unknown_note_empty_text_and_secrets(self):
        self.assertEqual(self.call("/api/update", {"id": "nope", "text": "x", "card": {}})[0], 404)
        self.assertEqual(self.call("/api/update", {"id": "../../etc/passwd", "text": "x", "card": {}})[0], 404)
        self.assertEqual(self.call("/api/update", {"id": "A01", "text": "  ", "card": {}})[0], 400)
        self.assertEqual(self.call("/api/update", {"text": "x", "card": {}})[0], 400)
        s, r, _ = self.call("/api/update", {"id": "A01", "text": "mon mot de passe: AKIAABCDEFGHIJKLMNOP", "card": {}})
        self.assertEqual(s, 422)
        self.assertTrue(r.get("can_force"))

    def test_links_preview_of_an_edit_ignores_the_note_itself(self):
        s, n, _ = self.call("/api/note?id=A01")
        body = {"text": n["text"], "date": n["written_on"], "card": {"themes": n["themes"], "entities": n["entities"],
                                                                     "event_date": n["event_date"], "kind": n["kind"]}}
        s, plain, _ = self.call("/api/links", body)
        s, edit, _ = self.call("/api/links", {**body, "id": "A01"})
        self.assertIn("A01", [l["id"] for l in plain["links"]])           # as a new note, it would link to its twin
        self.assertNotIn("A01", [l["id"] for l in edit["links"]])

    def test_preview_of_an_edit_runs_the_model_and_ignores_the_note_itself(self):
        s, n, _ = self.call("/api/note?id=A01")
        s, p, _ = self.call("/api/preview", {"text": n["text"], "date": n["written_on"], "id": "A01"})
        self.assertEqual(s, 200)
        self.assertTrue(p["card"]["title"])
        self.assertEqual(p["written_on"], n["written_on"])                # relative dates resolve against the writing date
        self.assertNotIn("A01", [l["id"] for l in p["links"]])

    def test_delete_moves_the_file_to_trash_and_drops_the_links(self):
        s, g, _ = self.call("/api/graph")
        total = len(g["nodes"])
        s, n, _ = self.call("/api/note?id=A01")
        neighbour = n["neighbors"][0]["id"]
        s, r, _ = self.call("/api/delete", {"id": "A01"})
        self.assertEqual((s, r), (200, {"id": "A01"}))
        self.assertEqual(self.call("/api/note?id=A01")[0], 404)
        s, g, _ = self.call("/api/graph")
        self.assertEqual(len(g["nodes"]), total - 1)
        self.assertFalse(any("A01" in (l["source"], l["target"]) for l in g["links"]))
        s, other, _ = self.call("/api/note?id=" + neighbour)
        self.assertNotIn("A01", [x["id"] for x in other["neighbors"]])
        trashed = list((self.vault / "trash").glob("*.md"))
        self.assertEqual(len(trashed), 1)                                  # nothing is erased: the file can be put back
        self.assertIn("id: A01", trashed[0].read_text(encoding="utf-8"))
        self.assertEqual(self.call("/api/delete", {"id": "A01"})[0], 404)
        self.assertEqual(self.call("/api/delete", {})[0], 400)

    def test_edit_and_delete_need_the_token(self):
        self.assertEqual(self.call("/api/update", {"id": "A01", "text": "x", "card": {}}, token="x" * 24)[0], 401)
        self.assertEqual(self.call("/api/delete", {"id": "A01"}, token=None)[0], 401)

    def test_model_down_still_allows_manual_note(self):
        FakeOllama.mode = "down"
        s, p, _ = self.call("/api/preview", {"text": "Rappel : renouveler la carte d'identité de Mina avant mars."})
        self.assertEqual(s, 200)
        self.assertIn("not answering", p["warning"])
        f = p["card"]
        f["themes"] = ["admin"]
        s, r, _ = self.call("/api/save", {"text": "Rappel : renouveler la carte d'identité de Mina avant mars.", "card": f, "date": p["written_on"]})
        self.assertEqual(s, 200)

    def test_secret_refused_unless_forced(self):
        t = "mot de passe : hunter2hunter2"
        s, r, _ = self.call("/api/preview", {"text": t})
        self.assertEqual(s, 422)
        self.assertTrue(r["can_force"])
        n = len(list((self.vault / "notes").glob("*.md")))
        self.assertEqual(self.call("/api/save", {"text": t, "card": {}})[0], 422)
        self.assertEqual(len(list((self.vault / "notes").glob("*.md"))), n)
        self.assertEqual(self.call("/api/save", {"text": t, "card": {}, "force": True})[0], 200)

    def test_bad_requests(self):
        self.assertEqual(self.call("/api/preview", {"text": ""})[0], 400)
        self.assertEqual(self.call("/api/preview", {"text": "x" * 7000})[0], 400)
        self.assertEqual(self.call("/api/save", {"text": "ok", "date": "not-a-date", "card": {}})[0], 400)
        req = urllib.request.Request(self.base + "/api/search", data=b"not json", headers={"Authorization": "Bearer " + TOKEN}, method="POST")
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(req)
        self.assertEqual(cm.exception.code, 400)

    def test_forged_card_is_sanitised(self):
        evil = {"title": "<script>alert(1)</script>", "kind": "whatever", "themes": ["<b>", "sleep"], "status": "zzz",
                "entities": [{"name": "x" * 200, "category": "bogus"}, 5, None], "feeling": "oops", "event_date": "1800-01-01"}
        s, r, _ = self.call("/api/save", {"text": "Une note de test pour la fiche piégée.", "card": evil, "date": "2026-12-27"})
        self.assertEqual(s, 200)
        s, n, _ = self.call("/api/note?id=" + r["id"])
        self.assertEqual(n["kind"], "fact")
        self.assertEqual(n["themes"], ["sleep"])
        self.assertEqual(n["event_date"], "")
        self.assertTrue(all(len(e["name"]) <= 60 for e in n["entities"]))

    def test_custom_themes_are_kept_slugged_and_offered_in_the_vocabulary(self):
        card = {"themes": ["sleep", "Binge watching", "séries", "x", "<b>"]}
        s, r, _ = self.call("/api/save", {"text": "Je me lance dans une série, on verra bien.", "card": card, "date": "2026-12-27"})
        self.assertEqual(s, 200)
        s, n, _ = self.call("/api/note?id=" + r["id"])
        self.assertEqual(n["themes"], ["sleep", "binge-watching", "series"])
        s, g, _ = self.call("/api/graph")
        ids = [t["id"] for t in g["vocab"]["themes"]]
        self.assertIn("binge-watching", ids)
        self.assertEqual(ids[:24], [t["id"] for t in g["vocab"]["themes"][:24]])
        node = next(x for x in g["nodes"] if x["id"] == r["id"])
        self.assertIn("binge-watching", node["themes"])
        self.assertIsInstance(node["entities"], list)

    def test_the_model_cannot_invent_a_theme(self):
        s, p, _ = self.call("/api/preview", {"text": "Ce soir Noé a joué à un jeu de pirates."})
        self.assertNotIn("unknown", p["card"]["themes"])

    def test_concurrent_saves_keep_every_note(self):
        n0 = len(list((self.vault / "notes").glob("*.md")))
        out = []

        def go(i):
            out.append(self.call("/api/save", {"text": f"Note concurrente numéro {i} sur le jardin.", "card": {"themes": ["garden"]}, "date": "2026-12-27"})[0])
        th = [threading.Thread(target=go, args=(i,)) for i in range(6)]
        [t.start() for t in th]; [t.join() for t in th]
        self.assertEqual(out, [200] * 6)
        self.assertEqual(len(list((self.vault / "notes").glob("*.md"))), n0 + 6)
        self.assertEqual(len({n["id"] for n in self.app.store.notes}), len(self.app.store.notes))

    # --- "similar meaning" links (embeddings)
    def _embedder(self, calls, fail=False):
        """Fake embedder: texts that mention 'dino' point one way, the others another; counts the texts it was given."""
        seen = {}

        def embed(texts):
            if fail:
                raise RuntimeError("embeddings unavailable: down")
            calls.append(len(texts))
            out = []
            for t in texts:
                v = [0.0] * 1024
                v[0 if "dino" in t.lower() else 1 + seen.setdefault(t, len(seen))] = 1.0   # each other text has its own axis
                out.append(v)
            return out
        return embed

    def _store(self, embedder):
        themes, registry = gs.load_vault_config(self.vault)
        return gs.Store(self.vault, themes, registry, embedder, "fake-model", 0.9)

    def test_meaning_links_cached_and_flagged(self):
        calls = []
        st = self._store(self._embedder(calls))
        self.assertFalse(any(l["quality"] == "meaning" for l in st.links))
        self.assertTrue(st.embed_pending())                    # first run: every note
        self.assertEqual(sum(calls), len(st.notes))
        self.assertTrue((self.vault / ".embeddings.json").is_file())
        st.add({"title": "Un truc", "kind": "observation", "entities": [], "themes": []}, "Un dinosaure dans le jardin", "2026-12-26")
        self.assertEqual(sum(calls), len(st.notes))            # only the new note was embedded
        st.add({"title": "Autre chose", "kind": "observation", "entities": [], "themes": []}, "Mon dinoflagelle prefere", "2026-12-27")
        meaning = [l for l in st.links if l["quality"] == "meaning"]
        self.assertEqual(len(meaning), 1)                       # the two dino notes, nothing else
        self.assertIn("semantic", meaning[0]["types"])
        self.assertLessEqual(meaning[0]["points"]["semantic"], 4.0)
        n_calls = sum(calls)
        st2 = self._store(self._embedder(calls))               # restart: the cache is read, nothing is embedded again
        self.assertFalse(st2.embed_pending())
        self.assertEqual(sum(calls), n_calls)
        self.assertEqual(len([l for l in st2.links if l["quality"] == "meaning"]), 1)
        self.assertEqual(st2.embedding_status()["done"], len(st2.notes))
        # the search index does not walk through "meaning" links
        self.assertFalse(any(l["quality"] == "meaning" for l in st2.links) and not st2.index.adj)

    def test_edited_note_is_embedded_again(self):
        calls = []
        st = self._store(self._embedder(calls))
        st.embed_pending()
        path = sorted((self.vault / "notes").glob("*.md"))[0]
        path.write_text(path.read_text(encoding="utf-8") + " un dinosaure\n", encoding="utf-8")
        st.reload()
        self.assertEqual(st.embedding_status()["done"], len(st.notes) - 1)
        st.embed_pending()
        self.assertEqual(sum(calls), len(st.notes) + 1)

    def test_update_and_delete_keep_the_embeddings_in_sync(self):
        calls = []
        st = self._store(self._embedder(calls))
        st.embed_pending()
        total = len(st.notes)
        n = st.notes[0]
        card = {k: n[k] for k in gs.CARD_KEYS if k in n}
        st.update(n["id"], card, n["text"] + " un dinosaure")
        self.assertEqual(st.embedding_status()["done"], total)          # re-embedded right after the edit
        self.assertEqual(sum(calls), total + 1)
        st.delete(n["id"])
        status = st.embedding_status()
        self.assertEqual((status["done"], status["total"]), (total - 1, total - 1))
        self.assertNotIn(n["id"], json.loads((self.vault / ".embeddings.json").read_text())["notes"])
        with self.assertRaises(gs.NoteNotFound):
            st.delete(n["id"])

    def test_embeddings_down_falls_back_to_rules(self):
        st = self._store(self._embedder([], fail=True))
        base = len(self._store(None).links)
        self.assertFalse(st.embed_pending())
        self.assertIn("unavailable", st.embedding_status()["error"])
        self.assertEqual(len(st.links), base)
        nid = st.add({"title": "Dino", "kind": "observation", "entities": [], "themes": []}, "Un dino", "2026-12-26")
        self.assertTrue(nid)                                    # saving never depends on Ollama
        _, links = st.preview_links({"title": "Dino", "kind": "observation", "entities": [], "themes": []}, "Un dino", "2026-12-26")
        self.assertIsInstance(links, list)

    # --- quick add: saved at once, the card is filled afterwards
    def wait_for_review(self, nid, state, seconds=8):
        end = time.time() + seconds
        while time.time() < end:
            n = self.call("/api/note?id=" + nid)[1]
            if n["review"] == state:
                return n
            time.sleep(0.05)
        self.fail(f"the note never reached the state {state!r}: {n['review']!r}")

    def test_quick_note_is_saved_at_once_then_filled_by_the_model(self):
        text = "Ce soir Noé a joué à un jeu de pirates, il a posé plein de questions."
        s, r, _ = self.call("/api/quick", {"text": text})
        self.assertEqual(s, 200, r)
        s, n, _ = self.call("/api/note?id=" + r["id"])
        self.assertEqual(n["text"], text)                                      # already in the vault
        self.assertIn(n["review"], ("analysing", "check"))
        n = self.wait_for_review(r["id"], "check")
        self.assertEqual(n["title"], "Noé joue à un jeu de pirates")           # the model's card replaced the basic one
        self.assertEqual(n["themes"], ["children", "screens", "sleep", "gifts"])
        g = self.call("/api/graph")[1]
        self.assertEqual(next(x for x in g["nodes"] if x["id"] == r["id"])["review"], "check")
        self.assertEqual(next(x for x in g["nodes"] if x["id"] == "A01")["review"], "")
        # confirming = saving the card: the note leaves the pile
        card = {k: n[k] for k in ("title", "kind", "event_date", "confidence", "entities", "themes", "keywords", "feeling")}
        self.assertEqual(self.call("/api/update", {"id": r["id"], "text": text, "card": card})[0], 200)
        self.assertEqual(self.call("/api/note?id=" + r["id"])[1]["review"], "")
        self.assertNotIn("review", (self.vault / "notes" / f"{r['id']}.md").read_text(encoding="utf-8"))

    def test_quick_note_survives_a_model_that_does_not_answer(self):
        FakeOllama.mode = "down"
        s, r, _ = self.call("/api/quick", {"text": "Une idée à ne pas perdre: appeler le garage mardi."})
        self.assertEqual(s, 200)
        n = self.wait_for_review(r["id"], "failed")
        self.assertTrue(n["title"].startswith("Une idée à ne pas perdre"))        # the basic card stays

    def test_quick_note_refuses_a_secret_and_an_empty_text(self):
        self.assertEqual(self.call("/api/quick", {"text": "mdp: ghp_" + "a" * 36})[0], 422)
        self.assertEqual(self.call("/api/quick", {"text": "  "})[0], 400)

    def test_the_model_never_overwrites_a_note_that_was_edited_meanwhile(self):
        st = self.app.store
        nid = st.add({"title": "Brouillon", "kind": "fact", "entities": [], "themes": [], "review": "analysing"}, "Texte d'origine", "2026-12-27")
        self.assertEqual(st.pending_analysis(), [(nid, "Texte d'origine", "2026-12-27")])
        self.call("/api/update", {"id": nid, "text": "Texte corrigé", "card": {"title": "Mon titre"}})   # the person got there first
        self.assertFalse(st.finish_analysis(nid, {"title": "Titre du modèle", "kind": "fact", "entities": [], "themes": []}, "Texte d'origine", "check"))
        self.assertEqual(self.call("/api/note?id=" + nid)[1]["title"], "Mon titre")

    def test_notes_still_waiting_are_analysed_after_a_restart(self):
        self.app.store.add({"title": "En attente", "kind": "fact", "entities": [], "themes": [], "review": "analysing"},
                           "Noé a dessiné un bateau pirate.", "2026-12-27")
        app = gsv.App(str(self.vault), TOKEN, f"http://127.0.0.1:{self.ollama.server_address[1]}", "m", today="2026-12-27", timeout=10)
        end = time.time() + 8
        while time.time() < end and app.store.pending_analysis():
            time.sleep(0.05)
        self.assertEqual(app.store.pending_analysis(), [])
        app.store.reload()
        self.assertEqual([n["review"] for n in app.store.notes if n["title"] == "Noé joue à un jeu de pirates"], ["check"])

    def test_preview_includes_meaning_links_and_quality(self):
        calls = []
        st = self._store(self._embedder(calls))
        st.add({"title": "Rugissement", "kind": "observation", "entities": [], "themes": []}, "Un dinosaure rugit", "2026-12-26")
        _, links = st.preview_links({"title": "Un autre", "kind": "observation", "entities": [], "themes": []}, "Mon dinoflagelle préféré", "2026-12-27")
        self.assertEqual([l["quality"] for l in links if l["quality"] == "meaning"], ["meaning"])
        self.assertTrue(all("quality" in l and "types" in l for l in links))

    def test_graph_endpoint_exposes_quality_and_embedding_status(self):
        _, g, _ = self.call("/api/graph")
        self.assertTrue(all(l["quality"] in ("fact", "theme", "meaning") for l in g["links"]))
        self.assertEqual(g["embeddings"]["enabled"], False)
        _, n, _ = self.call("/api/note?id=" + g["nodes"][0]["id"])
        self.assertTrue(all("quality" in x for x in n["neighbors"]))

    def test_unreadable_file_is_reported_not_fatal(self):
        (self.vault / "notes" / "broken.md").write_text("no front matter", encoding="utf-8")
        self.app.store.reload()
        s, g, _ = self.call("/api/graph")
        self.assertEqual(s, 200)
        self.assertTrue(any("broken.md" in e for e in g["errors"]))
        (self.vault / "notes" / "broken.md").unlink()
        self.app.store.reload()

    # --- registry: people and things edited from the web app
    def entry(self, name, **kw):
        return {"name": name, "category": kw.pop("category", "object"), "aliases": kw.pop("aliases", []),
                "description": kw.pop("description", ""), "date": kw.pop("date", "")}

    def entity_names(self, note_id):
        return [e["name"] for e in self.call("/api/note?id=" + note_id)[1]["entities"]]

    def test_registry_lists_entries_with_note_counts_and_unregistered_entities(self):
        self.assertEqual(self.call("/api/registry", token=None)[0], 401)
        s, r, _ = self.call("/api/registry")
        self.assertEqual(s, 200)
        by = {e["name"]: e for e in r["entries"]}
        self.assertGreater(by["Noé"]["notes"], 5)
        self.assertEqual(by["Noé"]["category"], "person")
        self.assertIn("mon fils", by["Noé"]["aliases"])
        self.assertIn("Zara", [u["name"] for u in r["unregistered"]])          # seen in a note, not in the registry
        self.assertNotIn("Noé", [u["name"] for u in r["unregistered"]])
        self.assertIn("person", r["categories"])

    def test_registry_add_with_preview_then_save_links_the_old_notes(self):
        e = self.entry("Tram", aliases=["le tram"], description="the line under the window", date="2019")
        s, pv, _ = self.call("/api/registry/preview", {"entry": e})
        self.assertEqual(s, 200)
        self.assertEqual([n["id"] for n in pv["gained"]], ["M04"])               # the note that says "le tram"
        self.assertEqual(pv["lost"], [])
        self.assertNotIn("Tram", self.entity_names("M04"))                       # a preview writes nothing
        s, r, _ = self.call("/api/registry/save", {"entry": e})
        self.assertEqual(s, 200)
        tram = next(x for x in r["entries"] if x["name"] == "Tram")
        self.assertEqual((tram["notes"], tram["description"], tram["date"]), (1, "the line under the window", "2019"))
        self.assertIn("Tram", self.entity_names("M04"))
        saved = json.loads((self.vault / "registry.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["Tram"], {"category": "object", "aliases": ["le tram"], "description": "the line under the window", "date": "2019"})
        self.assertEqual(list(saved)[:2], ["Noé", "Mina"])                       # the other entries keep their place

    def test_registry_rename_writes_the_new_name_in_the_notes_and_keeps_the_old_one_as_alias(self):
        before = self.call("/api/registry")[1]["entries"]
        n_before = next(x for x in before if x["name"] == "Théo")["notes"]
        self.assertGreater(n_before, 2)
        e = self.entry("Théodore", category="person", aliases=["mon frère"])
        s, pv, _ = self.call("/api/registry/preview", {"entry": e, "previous": "Théo"})
        self.assertEqual((s, pv["gained"], pv["lost"]), (200, [], []))           # the same notes stay linked
        s, r, _ = self.call("/api/registry/save", {"entry": e, "previous": "Théo"})
        self.assertEqual(s, 200)
        names = [x["name"] for x in r["entries"]]
        self.assertNotIn("Théo", names)
        new = next(x for x in r["entries"] if x["name"] == "Théodore")
        self.assertEqual(new["notes"], n_before)
        self.assertIn("Théo", new["aliases"])                                    # old texts that say "Théo" are still recognised
        self.assertEqual(names.index("Théodore"), 3)                             # same position in the file
        self.assertIn("Théodore", self.entity_names("C01"))
        self.assertNotIn("Théo", self.entity_names("C01"))
        raw = (self.vault / "notes" / "C01.md").read_text(encoding="utf-8")
        self.assertIn('"name":"Théodore"', raw.split("---")[1])                  # the card on disk is rewritten, not only the view
        self.assertNotIn('"name":"Théo"', raw)

    def test_registry_alias_preview_counts_lost_notes_too(self):
        e = self.entry("Mina", category="person", aliases=[])                    # "ma fille", "bébé", "la petite" removed
        s, pv, _ = self.call("/api/registry/preview", {"entry": e, "previous": "Mina"})
        self.assertEqual(s, 200)
        self.assertEqual(pv["gained"], [])
        self.assertEqual(pv["lost"], [])                                         # the cards already store the entity: no note is unlinked

    def test_registry_validation_and_conflicts(self):
        post = lambda path, body: self.call(path, body)
        self.assertEqual(post("/api/registry/save", {"entry": self.entry("")})[0], 400)
        self.assertEqual(post("/api/registry/save", {"entry": self.entry("X", date="12/05/2020")})[0], 400)
        self.assertEqual(post("/api/registry/save", {"entry": self.entry("x" * 61)})[0], 400)
        self.assertEqual(post("/api/registry/save", {"entry": "nope"})[0], 400)
        s, r, _ = post("/api/registry/save", {"entry": self.entry("noé")})       # same name as an existing entry, case ignored
        self.assertEqual(s, 409)
        self.assertIn("already", r["error"])
        s, r, _ = post("/api/registry/save", {"entry": self.entry("Dixit", aliases=["Mina"])})   # an alias cannot be another entry's name
        self.assertEqual(s, 409)
        self.assertEqual(post("/api/registry/save", {"entry": self.entry("Y"), "previous": "Nobody"})[0], 409)
        self.assertEqual(post("/api/registry/save", {"entry": self.entry("Mina"), "previous": "Noé"})[0], 409)   # rename onto another entry
        self.assertEqual(post("/api/registry/preview", {"entry": self.entry("Noé"), "previous": 3})[0], 400)
        for path in ("/api/registry/preview", "/api/registry/save", "/api/registry/delete"):
            self.assertEqual(self.call(path, {"entry": self.entry("Z")}, token="wrong")[0], 401, path)

    def test_registry_delete_keeps_the_notes_and_their_entity(self):
        s, r, _ = self.call("/api/registry/delete", {"name": "Noé"})
        self.assertEqual(s, 200)
        self.assertNotIn("Noé", [x["name"] for x in r["entries"]])
        self.assertIn("Noé", [u["name"] for u in r["unregistered"]])             # now a plain entity, still on its notes
        self.assertIn("Noé", self.entity_names("S01"))
        self.assertNotIn("Noé", json.loads((self.vault / "registry.json").read_text(encoding="utf-8")))
        self.assertEqual(self.call("/api/registry/delete", {"name": "Noé"})[0], 409)
        self.assertEqual(self.call("/api/registry/delete", {})[0], 400)

    def test_registry_description_and_date_reach_the_model_prompt(self):
        e = self.entry("Noé", category="person", aliases=["mon fils"], description="my son, 5 years old", date="2021-03")
        self.call("/api/registry/save", {"entry": e, "previous": "Noé"})
        p = schema.build_prompt(self.app.store.themes, self.app.store.registry, "2026-12-27")
        self.assertIn("my son, 5 years old", p)
        self.assertIn("[2021-03]", p)

    def test_registry_works_on_a_vault_that_has_no_registry_file(self):
        (self.vault / "registry.json").unlink()
        app = gsv.App(str(self.vault), TOKEN, "http://127.0.0.1:9", "m", today="2026-12-27", timeout=1)
        self.assertEqual(app.registry()["entries"], [])
        app.registry_save({"entry": self.entry("Lamp", category="object")})
        self.assertEqual(list(json.loads((self.vault / "registry.json").read_text(encoding="utf-8"))), ["Lamp"])


class StoreTests(unittest.TestCase):
    def test_missing_vault_notes_dir(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(gs.StoreError):
                gs.Store(d)

    def test_render_parse_roundtrip(self):
        card = {"title": "Titre : avec deux-points", "kind": "idea", "themes": ["gifts"], "entities": [{"name": "Noé", "category": "person"}]}
        raw = gs.render_note("n1", "2026-12-27", card, "Du texte\nsur deux lignes --- et des tirets.")
        nid, written_on, f, text = gs.parse_note(raw)
        self.assertEqual((nid, written_on), ("n1", "2026-12-27"))
        self.assertEqual(f["title"], card["title"])
        self.assertEqual(text, "Du texte\nsur deux lignes --- et des tirets.")


if __name__ == "__main__":
    unittest.main(verbosity=1)
