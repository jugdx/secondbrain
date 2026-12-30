#!/usr/bin/env python3
"""Tests of the accounts: sign in, one vault each, and what accounts share with each other. Standard library only."""
import contextlib
import io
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
from http.server import ThreadingHTTPServer

import accounts as acc
import graph_server as gsv
import test_graph_server as tgs

HERE = pathlib.Path(__file__).resolve().parent
TOKEN = tgs.TOKEN
acc.ITERATIONS = 1000                     # the real cost (600 000) is for the server, not for the tests
OWNER_PW, ALICE_PW = "owner-password-1", "alice-password-1"


class MergePlanTests(unittest.TestCase):
    import schema

    def test_aliases_add_up_and_the_shared_name_is_kept(self):
        local = {"name": "Tram", "category": "object", "aliases": ["T1"], "description": "", "date": ""}
        foreign = {"name": "Tramway", "category": "object", "aliases": ["le tram", "tram"], "description": "ligne", "date": ""}
        plan = self.schema.merge_plan(local, foreign)
        self.assertTrue(plan["simple"])
        self.assertEqual(plan["entry"], {"name": "Tramway", "category": "object", "description": "ligne", "date": "", "aliases": ["le tram", "tram", "T1"]})
        self.assertEqual({f["field"]: f["state"] for f in plan["fields"]}, {"category": "same", "description": "foreign_only", "date": "same"})

    def test_a_conflict_is_not_simple_and_the_shared_value_is_proposed(self):
        local = {"name": "A", "category": "person", "aliases": [], "description": "mon frère", "date": "1990-01-01"}
        foreign = {"name": "B", "category": "person", "aliases": ["A"], "description": "son frère", "date": ""}
        plan = self.schema.merge_plan(local, foreign)
        self.assertFalse(plan["simple"])
        self.assertEqual({f["field"]: f["state"] for f in plan["fields"]}, {"category": "same", "description": "conflict", "date": "local_only"})
        self.assertEqual((plan["entry"]["description"], plan["entry"]["date"]), ("son frère", "1990-01-01"))


class AccountsUnitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.root = pathlib.Path(self.tmp)
        self.a = acc.Accounts(self.root)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_the_command_line_checks_the_id_before_asking_for_a_password(self):
        import contextlib, io
        from unittest import mock
        asked = []
        ask = lambda *a, **k: asked.append(1) or "a-long-enough-password"
        run = lambda *args: acc.main(["--vault", self.tmp, *args])
        with mock.patch.object(acc.getpass, "getpass", ask), contextlib.redirect_stdout(io.StringIO()) as out:
            with self.assertRaises(SystemExit) as bad:
                run("add", "1bad id")
            self.assertEqual(asked, [])                                    # refused without asking
            self.assertIn("lowercase", str(bad.exception))
            run("add", "JuGdx", "--name", "Julien", "--admin")             # uppercase is folded
        self.assertEqual(self.a.ids(), ["jugdx"])
        self.assertIn("lowercase: jugdx", out.getvalue())
        with mock.patch.object(acc.getpass, "getpass", ask), self.assertRaises(SystemExit) as dup:
            run("add", "JUGDX")
        self.assertIn("already exists", str(dup.exception))
        self.assertEqual(len(asked), 2)                                    # only the one successful add asked (password + confirmation)

    def test_no_file_means_a_single_user_server(self):
        self.assertFalse(self.a.enabled())
        self.assertEqual(self.a.ids(), [])
        self.assertIsNone(self.a.admin_id())

    def test_add_checks_the_id_the_password_and_the_admin(self):
        for bad in ("", "A", "Alice", "1abc", "a b", "a/b", "../x", "x" * 40):
            with self.assertRaises(acc.AccountError, msg=bad):
                self.a.add(bad, "X", OWNER_PW)
        with self.assertRaises(acc.AccountError):
            self.a.add("alice", "Alice", "short")
        self.a.add("owner", "Owner", OWNER_PW, admin=True)
        with self.assertRaises(acc.AccountError):
            self.a.add("other", "Other", OWNER_PW, admin=True)          # one admin only
        with self.assertRaises(acc.AccountError):
            self.a.add("owner", "Again", OWNER_PW)                       # already exists
        self.a.add("alice", "Alice", ALICE_PW)
        self.assertEqual(self.a.admin_id(), "owner")
        self.assertEqual(self.a.vault_path("owner"), self.root.resolve())            # the existing vault stays where it is
        self.assertEqual(self.a.vault_path("alice"), (self.root / "users" / "alice").resolve())
        self.assertTrue((self.root / "users" / "alice" / "notes").is_dir())
        self.assertEqual(self.a.others("owner"), [{"id": "alice", "name": "Alice"}])

    def test_users_file_is_private_and_holds_no_password(self):
        self.a.add("alice", "Alice", ALICE_PW)
        raw = (self.root / "users.json").read_text(encoding="utf-8")
        self.assertNotIn(ALICE_PW, raw)
        self.assertIn("pbkdf2-sha256$", raw)
        self.assertEqual((self.root / "users.json").stat().st_mode & 0o077, 0)

    def test_passwords_and_tokens(self):
        self.a.add("alice", "Alice", ALICE_PW)
        self.assertTrue(self.a.verify("alice", ALICE_PW))
        self.assertFalse(self.a.verify("alice", ALICE_PW + "x"))
        self.assertFalse(self.a.verify("nobody", ALICE_PW))
        self.assertFalse(self.a.verify("alice", None))
        t = self.a.make_token("alice", "secret")
        self.assertEqual(self.a.check_token(t, "secret"), "alice")
        self.assertIsNone(self.a.check_token(t, "another secret"))              # signed with the server's secret
        self.assertIsNone(self.a.check_token(t[:-1] + ("0" if t[-1] != "0" else "1"), "secret"))      # one character changed
        self.assertIsNone(self.a.check_token("alice.9999999999.abc", "secret"))
        self.assertIsNone(self.a.check_token("garbage", "secret"))
        self.assertIsNone(self.a.check_token(t, "secret", now=time.time() + 40 * 86400))      # a session lasts 30 days
        self.a.set_password("alice", "a-brand-new-password")
        self.assertIsNone(self.a.check_token(t, "secret"))                       # a new password signs the account out
        self.assertTrue(self.a.verify("alice", "a-brand-new-password"))

    def test_remove_keeps_the_notes_and_signs_out(self):
        self.a.add("alice", "Alice", ALICE_PW)
        t = self.a.make_token("alice", "secret")
        self.a.remove("alice")
        self.assertIsNone(self.a.check_token(t, "secret"))
        self.assertTrue((self.root / "users" / "alice" / "notes").is_dir())
        with self.assertRaises(acc.AccountError):
            self.a.remove("alice")

    def test_another_process_can_add_an_account_without_a_restart(self):
        self.assertFalse(self.a.enabled())
        acc.Accounts(self.root).add("alice", "Alice", ALICE_PW)
        self.assertTrue(self.a.enabled())
        self.assertEqual(self.a.ids(), ["alice"])

    def test_command_line(self):
        acc.Accounts(self.root).add("alice", "Alice", ALICE_PW)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            acc.main(["--vault", str(self.root), "list"])
        self.assertIn("alice", out.getvalue())
        with self.assertRaises(SystemExit):
            acc.main(["--vault", str(self.root / "missing"), "list"])


class AccountServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ollama = ThreadingHTTPServer(("127.0.0.1", 0), tgs.FakeOllama)
        threading.Thread(target=cls.ollama.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.ollama.shutdown(); cls.ollama.server_close()

    def make_app(self, vault):
        return gsv.App(str(vault), TOKEN, f"http://127.0.0.1:{self.ollama.server_address[1]}", "m", today="2026-12-27", timeout=10)

    def serve(self, app):
        srv = gsv.make_server(app, 0, fail_delay=0.0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(lambda: (srv.shutdown(), srv.server_close()))
        return f"http://127.0.0.1:{srv.server_address[1]}"

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.vault = pathlib.Path(self.tmp) / "vault"
        subprocess.run([sys.executable, str(HERE / "make_demo_vault.py"), "--out", str(self.vault)], check=True, capture_output=True)
        accounts = acc.Accounts(self.vault)
        accounts.add("owner", "Owner", OWNER_PW, admin=True)
        accounts.add("alice", "Alice", ALICE_PW)
        self.base = self.serve(self.make_app(self.vault))
        self.owner = self.login("owner", OWNER_PW)
        self.alice = self.login("alice", ALICE_PW)

    def call(self, path, body=None, token=TOKEN):
        headers = {"Authorization": "Bearer " + token} if token is not None else {}
        data = None
        if body is not None:
            data = json.dumps(body).encode(); headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def login(self, name, password):
        s, body = self.call("/api/login", {"username": name, "password": password}, token=None)
        self.assertEqual(s, 200, body)
        return body["token"]

    def card(self, **extra):
        return {"title": "Un trajet en tram", "kind": "observation", "themes": [], "keywords": [], **extra}

    def graph(self, token):
        s, g = self.call("/api/graph", token=token)
        self.assertEqual(s, 200, g)
        return g

    def share_note(self, note_id, who):
        _, n = self.call("/api/note?id=" + note_id, token=self.owner)
        card = {k: n[k] for k in ("title", "kind", "event_date", "confidence", "entities", "themes", "keywords", "feeling", "status")}
        card["shared_with"] = who
        s, body = self.call("/api/update", {"id": note_id, "text": n["text"], "card": card}, token=self.owner)
        self.assertEqual(s, 200, body)

    # --- signing in
    def test_login_and_sessions(self):
        self.assertEqual(self.call("/api/auth-mode", token=None), (200, {"accounts": True}))
        self.assertEqual(self.call("/api/login", {"username": "alice", "password": "wrong-password"}, token=None)[0], 401)
        self.assertEqual(self.call("/api/login", {"username": "nobody", "password": ALICE_PW}, token=None)[0], 401)
        self.assertEqual(self.call("/api/login", {"username": 3, "password": None}, token=None)[0], 400)
        s, me = self.call("/api/session", token=self.alice)
        self.assertEqual((s, me["user"], me["others"]), (200, {"id": "alice", "name": "Alice"}, [{"id": "owner", "name": "Owner"}]))
        self.assertEqual(self.call("/api/graph", token=None)[0], 401)
        self.assertEqual(self.call("/api/graph", token="owner.1.abc")[0], 401)
        # the master token stays valid: it is the admin
        self.assertEqual(self.call("/api/session", token=TOKEN)[1]["user"]["id"], "owner")
        self.assertEqual(len(self.graph(TOKEN)["nodes"]), len(self.graph(self.owner)["nodes"]))

    def test_a_new_password_signs_the_account_out(self):
        acc.Accounts(self.vault).set_password("alice", "another-password-9")
        self.assertEqual(self.call("/api/graph", token=self.alice)[0], 401)
        self.assertEqual(self.call("/api/login", {"username": "alice", "password": ALICE_PW}, token=None)[0], 401)
        self.login("alice", "another-password-9")

    def test_a_single_user_server_has_no_login(self):
        solo = pathlib.Path(self.tmp) / "solo"
        subprocess.run([sys.executable, str(HERE / "make_demo_vault.py"), "--out", str(solo)], check=True, capture_output=True)
        base, self.base = self.base, self.serve(self.make_app(solo))
        try:
            self.assertEqual(self.call("/api/auth-mode", token=None), (200, {"accounts": False}))
            self.assertEqual(self.call("/api/login", {"username": "a", "password": "b" * 12}, token=None)[0], 400)
            self.assertEqual(self.call("/api/session")[1]["user"], None)
            self.assertGreater(len(self.graph(TOKEN)["nodes"]), 0)
            _, n = self.call("/api/graph")
            nid = n["nodes"][0]["id"]
            _, note = self.call("/api/note?id=" + nid)
            s, body = self.call("/api/update", {"id": nid, "text": note["text"], "card": {"title": note["title"], "shared_with": ["alice"]}})
            self.assertEqual(s, 400)                                    # nobody to share with
        finally:
            self.base = base

    # --- one vault each
    def test_each_account_has_its_own_vault(self):
        total = len(self.graph(self.owner)["nodes"])
        self.assertGreater(total, 50)
        self.assertEqual(self.graph(self.alice)["nodes"], [])
        s, body = self.call("/api/save", {"text": "Ce matin le tram avait dix minutes de retard.", "card": self.card()}, token=self.alice)
        self.assertEqual(s, 200, body)
        self.assertEqual(len(self.graph(self.alice)["nodes"]), 1)
        self.assertEqual(len(self.graph(self.owner)["nodes"]), total)             # not in the owner's network
        self.assertEqual(len(list((self.vault / "users" / "alice" / "notes").glob("*.md"))), 1)
        self.assertEqual(self.call("/api/note?id=" + body["id"], token=self.owner)[0], 404)

    def test_each_account_has_its_own_registry(self):
        entry = {"name": "Tramway", "category": "object", "aliases": ["le tram"], "description": "", "date": ""}
        self.assertEqual(self.call("/api/registry/save", {"entry": entry}, token=self.alice)[0], 200)
        names = lambda t: [e["name"] for e in self.call("/api/registry", token=t)[1]["entries"]]
        self.assertIn("Tramway", names(self.alice))
        self.assertNotIn("Tramway", names(self.owner))
        self.assertTrue((self.vault / "users" / "alice" / "registry.json").is_file())

    # --- sharing
    def test_sharing_a_note_is_read_only_and_shows_who_owns_it(self):
        self.assertEqual(self.graph(self.alice)["nodes"], [])                     # alice's vault is open before the share
        nid = self.graph(self.owner)["nodes"][0]["id"]
        self.share_note(nid, ["alice"])
        node = next(n for n in self.graph(self.alice)["nodes"])
        self.assertEqual((node["id"], node["owner"], node["owner_name"]), (f"owner:{nid}", "owner", "Owner"))
        mine = next(n for n in self.graph(self.owner)["nodes"] if n["id"] == nid)
        self.assertEqual((mine["owner"], mine["shared_with"]), (None, ["alice"]))
        s, note = self.call("/api/note?id=" + node["id"], token=self.alice)
        self.assertEqual((s, note["owner"], note["owner_name"], note["shared_with"]), (200, "owner", "Owner", []))
        self.assertTrue(note["text"])
        card = {"title": note["title"]}
        s, body = self.call("/api/update", {"id": node["id"], "text": note["text"], "card": card}, token=self.alice)
        self.assertEqual(s, 403)
        self.assertIn("Owner", body["error"])
        self.assertEqual(self.call("/api/delete", {"id": node["id"]}, token=self.alice)[0], 403)
        self.assertIn("shared_with", (self.vault / "notes" / f"{nid}.md").read_text(encoding="utf-8"))
        # the owner edits it without touching the share, then stops sharing
        _, n = self.call("/api/note?id=" + nid, token=self.owner)
        s, _ = self.call("/api/update", {"id": nid, "text": n["text"] + " Et voilà.", "card": {"title": n["title"]}}, token=self.owner)
        self.assertEqual(s, 200)
        self.assertEqual(len(self.graph(self.alice)["nodes"]), 1)
        self.share_note(nid, [])
        self.assertEqual(self.graph(self.alice)["nodes"], [])
        self.assertNotIn("shared_with", (self.vault / "notes" / f"{nid}.md").read_text(encoding="utf-8"))

    def test_deleting_a_shared_note_removes_it_for_the_others(self):
        nid = self.graph(self.owner)["nodes"][0]["id"]
        self.graph(self.alice)
        self.share_note(nid, ["alice"])
        self.assertEqual(len(self.graph(self.alice)["nodes"]), 1)
        self.assertEqual(self.call("/api/delete", {"id": nid}, token=self.owner)[0], 200)
        self.assertEqual(self.graph(self.alice)["nodes"], [])

    def test_sharing_checks_the_accounts(self):
        nid = self.graph(self.owner)["nodes"][0]["id"]
        _, n = self.call("/api/note?id=" + nid, token=self.owner)
        s, _ = self.call("/api/update", {"id": nid, "text": n["text"], "card": {"title": n["title"], "shared_with": ["nobody"]}}, token=self.owner)
        self.assertEqual(s, 400)
        s, _ = self.call("/api/update", {"id": nid, "text": n["text"], "card": {"title": n["title"], "shared_with": ["owner"]}}, token=self.owner)
        self.assertEqual(s, 200)                                                  # sharing with yourself does nothing
        self.assertEqual(self.graph(self.alice)["nodes"], [])

    def test_shared_notes_are_linked_in_the_network_of_the_recipient(self):
        g = self.graph(self.owner)
        link = max((l for l in g["links"] if l["tier"] in ("strong", "extreme")), key=lambda l: l["score"])
        for nid in (link["source"], link["target"]):
            self.share_note(nid, ["alice"])
        ga = self.graph(self.alice)
        self.assertEqual(len(ga["nodes"]), 2)
        self.assertTrue(any({l["source"], l["target"]} == {f"owner:{link['source']}", f"owner:{link['target']}"} for l in ga["links"]))
        # a note of alice's own can link to what was shared with her
        s, body = self.call("/api/save", {"text": "Une note sans rapport.", "card": self.card()}, token=self.alice)
        self.assertEqual(s, 200)
        self.assertEqual(len(self.graph(self.alice)["nodes"]), 3)

    def test_sharing_an_entry_of_the_registry(self):
        entry = {"name": "Tramway", "category": "object", "aliases": ["le tram"], "description": "la ligne sous la fenêtre", "date": "",
                 "shared_with": ["alice"]}
        s, reg = self.call("/api/registry/save", {"entry": entry}, token=self.owner)
        self.assertEqual(s, 200, reg)
        mine = next(e for e in reg["entries"] if e["name"] == "Tramway")
        self.assertEqual((mine["owner"], mine["shared_with"]), (None, ["alice"]))
        _, theirs = self.call("/api/registry", token=self.alice)
        shared = next(e for e in theirs["entries"] if e["name"] == "Tramway")
        self.assertEqual((shared["owner"], shared["description"]), ("owner", "la ligne sous la fenêtre"))
        self.assertEqual(self.call("/api/registry/delete", {"name": "Tramway"}, token=self.alice)[0], 403)   # read-only
        # her notes recognise it
        s, body = self.call("/api/save", {"text": "On a pris le tram ce matin.", "card": self.card()}, token=self.alice)
        self.assertEqual(s, 200)
        node = next(n for n in self.graph(self.alice)["nodes"] if n["id"] == body["id"])
        self.assertIn("Tramway", node["entities"])
        # ...and the owner stopping the share takes it away
        self.call("/api/registry/save", {"entry": {**entry, "shared_with": []}, "previous": "Tramway"}, token=self.owner)
        self.assertNotIn("Tramway", [e["name"] for e in self.call("/api/registry", token=self.alice)[1]["entries"]])

    def test_the_prompt_of_the_model_knows_the_shared_entries(self):
        entry = {"name": "Tramway", "category": "object", "aliases": ["le tram"], "description": "", "date": "", "shared_with": ["alice"]}
        self.call("/api/registry/save", {"entry": entry}, token=self.owner)
        alice = self.make_app(self.vault).view("alice")
        self.assertIn("Tramway", alice.store.engine_registry)
        self.assertNotIn("Tramway", alice.store.registry)                           # but it is not in her own file
        self.assertFalse((self.vault / "users" / "alice" / "registry.json").exists())

    # --- shared entries: derived from shared notes, edited by both, merged with the recipient's own
    def tram(self, **extra):
        return {"name": "Tramway", "category": "object", "aliases": ["le tram"], "description": "la ligne sous la fenêtre", "date": "",
                "shared_with": [], **extra}

    def owner_note_about_tram(self, share=("alice",)):
        s, body = self.call("/api/save", {"text": "Ce matin le tram avait dix minutes de retard.", "card": self.card()}, token=self.owner)
        self.assertEqual(s, 200, body)
        if share:
            self.share_note(body["id"], list(share))
        return body["id"]

    def entries(self, token):
        return {e["name"]: e for e in self.call("/api/registry", token=token)[1]["entries"]}

    def test_an_entry_follows_the_notes_shared_with_the_recipient(self):
        self.assertEqual(self.call("/api/registry/save", {"entry": self.tram()}, token=self.owner)[0], 200)
        nid = self.owner_note_about_tram(share=())
        self.assertNotIn("Tramway", self.entries(self.alice))                     # nothing shared yet
        self.share_note(nid, ["alice"])
        shared = self.entries(self.alice)["Tramway"]
        self.assertEqual((shared["owner"], shared["via"], shared["description"]), ("owner", "note", "la ligne sous la fenêtre"))
        node = next(n for n in self.graph(self.alice)["nodes"])
        self.assertIn("Tramway", node["entities"])
        self.share_note(nid, [])                                                  # no shared note mentions it any more
        self.assertNotIn("Tramway", self.entries(self.alice))

    def test_an_entry_shared_on_purpose_stays_without_a_note(self):
        self.call("/api/registry/save", {"entry": self.tram(shared_with=["alice"])}, token=self.owner)
        self.assertEqual(self.entries(self.alice)["Tramway"]["via"], "entry")

    def test_both_accounts_edit_a_shared_entry(self):
        self.call("/api/registry/save", {"entry": self.tram(shared_with=["alice"])}, token=self.owner)
        edit = {**self.tram(), "description": "passe devant l'école", "aliases": ["le tram", "T1"], "shared_with": []}
        s, body = self.call("/api/registry/preview", {"entry": edit, "previous": "Tramway", "owner": "owner"}, token=self.alice)
        self.assertEqual(s, 200, body)
        s, body = self.call("/api/registry/save", {"entry": edit, "previous": "Tramway", "owner": "owner"}, token=self.alice)
        self.assertEqual(s, 200, body)
        mine = self.entries(self.owner)["Tramway"]
        self.assertEqual((mine["description"], mine["aliases"], mine["shared_with"]), ("passe devant l'école", ["le tram", "T1"], ["alice"]))
        self.assertFalse((self.vault / "users" / "alice" / "registry.json").exists())    # one entry, in the owner's registry
        self.assertEqual(self.entries(self.alice)["Tramway"]["description"], "passe devant l'école")
        # she cannot delete it, nor stop the owner sharing it, nor edit one that is not shared with her
        self.assertEqual(self.call("/api/registry/delete", {"name": "Tramway"}, token=self.alice)[0], 403)
        self.assertEqual(self.call("/api/registry/save", {"entry": edit, "previous": "Nothing", "owner": "owner"}, token=self.alice)[0], 409)
        self.assertEqual(self.entries(self.owner)["Tramway"]["shared_with"], ["alice"])
        # the owner edits it back and she sees it
        self.call("/api/registry/save", {"entry": self.tram(shared_with=["alice"]), "previous": "Tramway"}, token=self.owner)
        self.assertEqual(self.entries(self.alice)["Tramway"]["description"], "la ligne sous la fenêtre")

    def test_the_preview_of_a_shared_entry_only_counts_the_notes_she_can_see(self):
        self.call("/api/registry/save", {"entry": self.tram(shared_with=["alice"])}, token=self.owner)
        self.call("/api/save", {"text": "Le métro était plein.", "card": self.card()}, token=self.owner)       # hers cannot see it
        s, mine = self.call("/api/save", {"text": "Le métro était plein ce soir.", "card": self.card()}, token=self.alice)
        edit = {**self.tram(), "aliases": ["le tram", "métro"], "shared_with": []}
        _, prev = self.call("/api/registry/preview", {"entry": edit, "previous": "Tramway", "owner": "owner"}, token=self.alice)
        self.assertEqual([n["id"] for n in prev["gained"]], [mine["id"]])

    def test_simple_differences_merge_without_asking(self):
        self.call("/api/registry/save", {"entry": self.tram(shared_with=["alice"])}, token=self.owner)
        own = {"name": "Tram", "category": "object", "aliases": ["le tram", "T1"], "description": "", "date": ""}
        self.call("/api/registry/save", {"entry": own}, token=self.alice)
        reg = self.call("/api/registry", token=self.alice)[1]
        self.assertEqual(reg["reviews"], [])
        e = {x["name"]: x for x in reg["entries"]}
        self.assertNotIn("Tram", e)                                                # one entry, not two
        self.assertEqual(e["Tramway"]["merged_from"], ["Tram"])
        self.assertFalse(e["Tramway"]["review"])
        for a in ("le tram", "T1", "Tram"):
            self.assertIn(a, e["Tramway"]["aliases"])
        self.assertIn("Tram", json.loads((self.vault / "users" / "alice" / "registry.json").read_text(encoding="utf-8")))   # hers is kept
        # the sharing stops: her own entry is back, untouched
        self.call("/api/registry/save", {"entry": self.tram(), "previous": "Tramway"}, token=self.owner)
        e = self.entries(self.alice)
        self.assertEqual((sorted(e), e["Tram"]["aliases"]), (["Tram"], ["le tram", "T1"]))

    def test_real_differences_ask_for_a_decision_and_lose_nothing(self):
        self.call("/api/registry/save", {"entry": self.tram(shared_with=["alice"])}, token=self.owner)
        own = {"name": "Tram", "category": "place", "aliases": ["le tram"], "description": "arrêt devant la boulangerie", "date": ""}
        self.call("/api/registry/save", {"entry": own}, token=self.alice)
        reg = self.call("/api/registry", token=self.alice)[1]
        self.assertEqual(len(reg["reviews"]), 1)
        r = reg["reviews"][0]
        self.assertEqual((r["local"], r["foreign"], r["owner_name"]), ("Tram", "Tramway", "Owner"))
        states = {f["field"]: f["state"] for f in r["fields"]}
        self.assertEqual(states, {"category": "conflict", "description": "conflict", "date": "same"})
        self.assertTrue(next(e for e in reg["entries"] if e["name"] == "Tramway")["review"])
        chosen = {**r["proposal"], "description": "la ligne sous la fenêtre, arrêt devant la boulangerie", "shared_with": []}
        s, body = self.call("/api/registry/merge", {"local": "Tram", "owner": "owner", "foreign": "Tramway", "action": "same", "entry": chosen}, token=self.alice)
        self.assertEqual(s, 200, body)
        self.assertEqual(body["reviews"], [])
        mine = self.entries(self.owner)["Tramway"]
        self.assertEqual(mine["description"], chosen["description"])             # the owner's entry holds the result
        self.assertEqual(mine["shared_with"], ["alice"])
        self.assertEqual(self.entries(self.alice)["Tramway"]["merged_from"], ["Tram"])
        self.assertEqual(self.call("/api/registry/merge", {"local": "Tram", "owner": "owner", "foreign": "Tramway", "action": "same", "entry": chosen}, token=self.alice)[0], 200)

    def test_two_entries_that_are_not_the_same_stay_apart(self):
        self.call("/api/registry/save", {"entry": self.tram(shared_with=["alice"])}, token=self.owner)
        own = {"name": "Tram", "category": "place", "aliases": ["le tram"], "description": "arrêt devant la boulangerie", "date": ""}
        self.call("/api/registry/save", {"entry": own}, token=self.alice)
        s, body = self.call("/api/registry/merge", {"local": "Tram", "owner": "owner", "foreign": "Tramway", "action": "separate"}, token=self.alice)
        self.assertEqual(s, 200, body)
        self.assertEqual(body["reviews"], [])
        self.assertEqual(sorted(e["name"] for e in body["entries"]), ["Tram", "Tramway"])
        self.assertEqual(self.call("/api/registry/merge", {"local": "Tram", "owner": "owner", "foreign": "Tramway", "action": "separate"}, token=self.alice)[0], 409)   # nothing to settle any more
        self.assertEqual(self.call("/api/registry/merge", {"local": "Nothing", "owner": "owner", "foreign": "Tramway", "action": "same"}, token=self.alice)[0], 409)


if __name__ == "__main__":
    unittest.main(verbosity=1)
