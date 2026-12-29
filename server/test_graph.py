#!/usr/bin/env python3
"""Tests of the graph engine: python3 test_graph.py (fake local Ollama, no external network)."""
import contextlib
import io
import json
import pathlib
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import extract_eval as ee
import graph_brain as gb
import graph_eval as ge
import schema

HERE = pathlib.Path(__file__).resolve().parent
RAW = ge.load_jsonl(HERE / "notes.jsonl")
QUESTIONS = ge.load_jsonl(HERE / "questions_graph.jsonl")
CROSS = json.loads((HERE / "links_cross.json").read_text(encoding="utf-8"))
REG, THEMES = schema.load_registry(), schema.load_themes()


def build():
    notes = ge.oracle_fields(RAW)
    links = gb.build_links(notes)
    return notes, links, gb.Index(notes, links, REG, THEMES)


class FakeOllama(BaseHTTPRequestHandler):
    mode = "truth"          # truth: returns the ground truth; junk: non-JSON text; plan: fixed search plan

    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/embed":
            vecs = [[1.0 if "dort" in t.lower() else 0.0, 1.0 if "nas" in t.lower() else 0.0, 0.1] for t in body["input"]]
            return self.reply({"embeddings": vecs})
        user = body["messages"][-1]["content"]
        if FakeOllama.mode == "junk":
            return self.reply({"message": {"content": "not json"}})
        if "mode" in body["format"].get("properties", {}):
            content = {"mode": "list", "kinds": [], "themes": ["gifts"], "entities": ["papa"], "year": 2026, "statuses": [],
                       "feelings": [], "since": "", "search_text": user}
        else:
            n = next(r for r in RAW if r["text"] == user)
            t = n["truth"]
            content = {"title": "Title", "kind": t["kind"], "event_date": t["event_date"], "date_uncertain": t["date_uncertain"],
                       "confidence": t["confidence"], "entities": t["entities"], "themes": t["themes"], "keywords": [],
                       "feeling": t["feeling"], "status": t["status"], "impact": 1, "attribute": t["attribute"],
                       "value": t["value"], "text": user}
        self.reply({"message": {"content": json.dumps(content)}})

    def reply(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes, cls.links, cls.idx = build()
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), FakeOllama)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        FakeOllama.mode = "truth"

    def q(self, qid):
        qq = next(x for x in QUESTIONS if x["id"] == qid)
        plan = gb.rule_plan(qq["question"], self.idx, "2026-12-25")
        return qq, [i for i, _, _ in gb.retrieve(self.idx, plan, qq["question"])]

    # --- corpus
    def test_corpus_is_consistent(self):
        ids = [n["id"] for n in RAW]
        self.assertEqual(len(ids), len(set(ids)))
        for q in QUESTIONS:
            for i in q["expected"] + q["tolerated"] + q["must_not"]:
                self.assertIn(i, ids, f"{q['id']} cites an unknown note {i}")

    def test_truth_entities_match_registry(self):
        for n in RAW:
            names = {e["name"] for e in n["truth"]["entities"]}
            hits = {h["name"] for h in schema.registry_hits(n["text"], REG)}
            self.assertTrue(hits <= names, f"{n['id']}: {hits - names} detected by the code but missing from the truth")

    def test_every_field_uses_known_vocabulary(self):
        for n in RAW:
            t = n["truth"]
            self.assertIn(t["kind"], schema.KINDS)
            self.assertIn(t["confidence"], schema.CONFIDENCE)
            self.assertIn(t["status"], schema.STATUSES)
            self.assertIn(t["feeling"]["label"], schema.FEELING_LABELS)
            self.assertTrue(set(t["themes"]) <= set(THEMES))
            self.assertTrue(all(e["category"] in schema.CATEGORIES for e in t["entities"]))

    # --- links
    def test_links_are_symmetric_unique_and_explained(self):
        seen = set()
        for l in self.links:
            key = tuple(sorted((l["a"], l["b"])))
            self.assertNotIn(key, seen)
            seen.add(key)
            self.assertNotEqual(l["a"], l["b"])
            self.assertTrue(0 < l["weight"] <= 1.0)
            self.assertIn(l["tier"], gb.TIER_NAMES)
            self.assertTrue(l["why"], "every link must say why it exists")
            self.assertAlmostEqual(sum(l["points"].values()), l["score"], places=1)     # the score is the sum of its points
            self.assertEqual(l["tier"], gb.tier_of(l["score"]))

    def test_no_cap_on_links_per_note(self):
        # Every link that passes the cut exists: the same links come out with and without a (very high) experimental cap,
        # and a cap of 2 really would have removed some.
        notes = ge.oracle_fields(RAW)
        free = gb.build_links(notes)
        self.assertEqual(len(free), len(gb.build_links(notes, top_k=10_000)))
        self.assertLess(len(gb.build_links(notes, top_k=2)), len(free))
        self.assertTrue(all(l["score"] >= gb.MIN_LINK_SCORE for l in free))

    def test_words_are_not_evidence(self):
        # Two notes that happen to use the same words (even a rare one) are not linked for that: the text is compared by
        # its meaning (embeddings), never word by word. Without a shared person or theme and without embeddings: no link.
        def note(i, text, themes):
            return {"id": i, "written_on": "2026-12-29", "thread": "", "title": "", "text": text, "kind": "event",
                    "event_date": "2026-12-29", "date_uncertain": False, "confidence": "sure", "entities": [],
                    "themes": themes, "keywords": [], "feeling": None, "status": "open", "attribute": "", "value": ""}
        a = note("A", "Aujourd'hui j'ai goute du pain chez le boulanger. Visite de controle l'an prochain.", ["cooking"])
        b = note("B", "Mon ami a pris des pneus chez un fournisseur. Visite de controle en mars, carie.", ["leisure"])
        self.assertFalse(gb.build_links([a, b]))
        self.assertEqual(set(gb.POINTS), {"entity", "theme", "semantic", "replaces", "time"})
        for l in self.links:
            self.assertFalse(set(l["types"]) - set(gb.POINTS))

    def test_quality_follows_the_evidence(self):
        self.assertEqual(gb.link_quality(["entity", "theme"]), "fact")
        self.assertEqual(gb.link_quality(["replaces", "entity"]), "fact")
        self.assertEqual(gb.link_quality(["theme", "time"]), "theme")
        self.assertEqual(gb.link_quality(["theme", "semantic"]), "theme")      # meaning confirmed by a shared theme
        self.assertEqual(gb.link_quality(["semantic"]), "meaning")
        for l in self.links:
            self.assertIn(l["quality"], gb.QUALITIES)
            self.assertEqual(l["quality"] == "fact", bool(set(l["types"]) & {"entity", "replaces"}))

    def test_link_quality_floor(self):
        res, _, _ = ge.eval_links(self.notes, self.links, CROSS)
        allr = res["all links"]
        # Every pair with something in common is linked: almost all the expected pairs exist. The tiers then separate them:
        # the stronger the tier, the more of its links are really in the same thread (measured: see docs/LINKS.md).
        self.assertGreaterEqual(allr["linked_notes"], 0.95)
        self.assertGreaterEqual(allr["pair_recall"], 0.85)
        self.assertGreaterEqual(res["tier strong or above"]["precision"], 0.6)
        self.assertGreaterEqual(res["tier extreme or above"]["precision"], 0.75)
        self.assertGreaterEqual(res["tier extreme or above"]["precision"], res["tier strong or above"]["precision"])
        self.assertGreater(res["tier strong or above"]["precision"], res["tier medium or above"]["precision"])
        self.assertGreater(res["tier medium or above"]["precision"], allr["precision"])

    def test_every_pair_with_something_in_common_is_linked(self):
        notes = ge.oracle_fields(RAW)
        # (with no minimum score: the default one drops the pairs that have only a very light thing in common)
        have = {tuple(sorted((l["a"], l["b"]))) for l in gb.build_links(notes, min_score=0)}
        ents = {n["id"]: gb.ent_names(n) for n in notes}
        for i, a in enumerate(notes):
            for b in notes[i + 1:]:
                if ents[a["id"]] & ents[b["id"]] or set(a["themes"]) & set(b["themes"]):
                    self.assertIn(tuple(sorted((a["id"], b["id"]))), have, (a["id"], b["id"]))

    def test_points_table(self):
        # one note pair built by hand: 1 shared entity (rare), 1 shared theme, 2 days apart
        def note(i, ents, themes, text, day):
            return {"id": i, "title": "", "text": text, "kind": "event", "attribute": "", "themes": themes, "status": "done",
                    "entities": [{"name": e, "category": "person"} for e in ents], "event_date": day, "date_uncertain": False,
                    "confidence": "high", "feeling": {"label": "neutral", "intensity": 0}, "written_on": day}
        notes = [note("X1", ["Zoé"], ["family"], "La grotte etait superbe", "2026-12-01"),
                 note("X2", ["Zoé"], ["family"], "Visite de la grotte", "2026-12-03")]
        notes += [note(f"Y{k}", [], ["work"], f"texte {k}", "2026-01-01") for k in range(20)]
        l = next(l for l in gb.build_links(notes) if {l["a"], l["b"]} == {"X1", "X2"})
        # entity and theme are in 2 of 22 notes only (rarity 1.0 for df=2): 1.5 + 4.5 and 1 + 2
        self.assertAlmostEqual(l["points"]["entity"], 6.0, places=1)
        self.assertAlmostEqual(l["points"]["theme"], 3.0, places=1)
        self.assertAlmostEqual(l["points"]["time"], 1.5 * (1 - 2 / 8), places=1)
        self.assertEqual(l["tier"], "extreme")
        # a theme in common is enough to exist, and nothing more than "weak"
        w = next(l for l in gb.build_links(notes, min_score=0) if {l["a"], l["b"]} == {"Y0", "Y1"})
        self.assertEqual(w["types"], ["theme"])
        self.assertEqual(w["tier"], "weak")
        # ... but a theme that most notes share is too light to link on its own with the default minimum
        self.assertFalse([l for l in gb.build_links(notes) if {l["a"], l["b"]} == {"Y0", "Y1"}])

    def test_minimum_score_drops_only_the_lightest_links(self):
        notes = ge.oracle_fields(RAW)
        every = gb.build_links(notes, min_score=0)
        kept = gb.build_links(notes)
        self.assertLess(len(kept), len(every))
        self.assertTrue(all(l["score"] >= gb.MIN_LINK_SCORE for l in kept))
        self.assertTrue(all(l["score"] < gb.MIN_LINK_SCORE for l in every if l not in kept))
        truth = ge.true_pairs(notes, CROSS)
        pairs = lambda ls: {tuple(sorted((l["a"], l["b"]))) for l in ls} & truth
        self.assertEqual(len(pairs(kept)), len(pairs(every)))       # no expected pair is lost

    def test_caps_and_tiers(self):
        for rule in ("entity", "theme", "semantic"):
            self.assertGreaterEqual(gb.POINTS[rule]["cap"], gb.POINTS[rule]["base"] + gb.POINTS[rule]["rarity"])
        self.assertEqual([gb.tier_of(s) for s in (0.5, 3.4, 3.5, 5.9, 6.0, 8.9, 9.0, 30)],
                         ["weak", "weak", "medium", "medium", "strong", "strong", "extreme", "extreme"])
        for l in self.links:
            self.assertLessEqual(l["points"].get("entity", 0), gb.POINTS["entity"]["cap"])
            self.assertLessEqual(l["points"].get("theme", 0), gb.POINTS["theme"]["cap"])

    def test_dates_alone_are_not_evidence(self):
        # two notes written the same day with nothing in common are not linked
        notes = ge.oracle_fields(RAW)
        have = {tuple(sorted((l["a"], l["b"]))) for l in self.links}
        for l in self.links:
            self.assertNotEqual(list(l["points"]), ["time"])
        self.assertTrue(have)

    def test_newer_measure_replaces_older(self):
        edge = [l for l in self.links if {l["a"], l["b"]} == {"T01", "T04"}]
        self.assertTrue(edge and "replaces" in edge[0]["types"])
        self.assertIn("T01", self.idx.replaced)
        self.assertNotIn("T04", self.idx.replaced)

    def test_sqlite_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = pathlib.Path(d) / "g.sqlite"
            gb.save_sqlite(str(p), self.notes, self.links)
            notes2, links2 = gb.load_sqlite(str(p))
            self.assertEqual(len(notes2), len(self.notes))
            self.assertEqual(len(links2), len(self.links))
            self.assertEqual({n["id"] for n in notes2}, {n["id"] for n in self.notes})
            n0 = next(n for n in notes2 if n["id"] == "S01")
            self.assertEqual(n0["themes"], ["sleep", "children"])
            con = sqlite3.connect(p)
            try:
                self.assertEqual(con.execute("select count(*) from links").fetchone()[0], len(self.links))
            finally:
                con.close()

    # --- search
    def test_oracle_floor_by_kind(self):
        ok = {}
        for q in QUESTIONS:
            plan = gb.rule_plan(q["question"], self.idx, "2026-12-25")
            if plan["feelings"]:
                continue                      # questions about the tone: counted apart, the feeling is not used to search
            ranked = gb.retrieve(self.idx, plan, q["question"])
            good = ge.score(q, ranked, self.idx)[0]
            ok.setdefault(q["kind"], []).append(good)
        total = sum(sum(v) for v in ok.values()) / sum(len(v) for v in ok.values())
        self.assertGreaterEqual(total, 0.85)
        self.assertTrue(all(ok["list"]))
        self.assertTrue(all(ok["empty"]))

    def test_wrong_tone_does_not_hurt_search(self):
        flat = []
        for n in self.notes:
            m = dict(n)
            m["feeling"] = {"label": "neutral", "intensity": 1}
            flat.append(m)
        idx2 = gb.Index(flat, gb.build_links(flat), REG, THEMES)
        for qid in ("Q01", "Q07", "Q22", "Q08"):
            qq = next(x for x in QUESTIONS if x["id"] == qid)
            plan = gb.rule_plan(qq["question"], idx2, "2026-12-25")
            self.assertTrue(ge.score(qq, gb.retrieve(idx2, plan, qq["question"]), idx2)[0], qid)

    def test_list_question_returns_exact_gifts(self):
        qq, got = self.q("Q01")
        self.assertEqual(set(got) & set(qq["expected"]), set(qq["expected"]))
        self.assertFalse(set(got) & set(qq["must_not"]))

    def test_value_question_prefers_latest(self):
        _, got = self.q("Q08")
        self.assertEqual(got[0], "T04")

    def test_unanswerable_returns_nothing(self):
        for qid in ("Q35", "Q36"):
            self.assertEqual(self.q(qid)[1], [], qid)

    def test_associative_does_not_mix_siblings(self):
        qq, got = self.q("Q24")          # threads of Noé and Mina: Mina's sleep must not be mixed in
        self.assertFalse(set(got) & set(qq["must_not"]))

    def test_chronological_order(self):
        qq, got = self.q("Q18")
        dates = [gb.date_key(self.idx.notes[i]) for i in got]
        self.assertEqual(dates, sorted(dates))

    def test_theme_words_make_french_questions_match_english_theme_ids(self):
        # "maison" in the question must find notes whose theme is `home`, although the id is English
        plan = gb.rule_plan("Historique de l'humidité dans la maison", self.idx, "2026-12-25")
        self.assertIn("home", plan["themes"])
        self.assertEqual(set(self.q("Q20")[1]), {"M04", "M05", "M06"})

    # --- model planner
    def test_llm_plan_is_sanitized(self):
        FakeOllama.mode = "plan"
        plan = gb.llm_plan("Tout ce que j'ai offert à papa", self.idx, "2026-12-25", self.url, "m")
        self.assertEqual(plan["mode"], "list")
        self.assertIn("papa", [e.lower() for e in plan["entities"]])
        self.assertTrue(set(plan["themes"]) <= set(THEMES))

    def test_hybrid_keeps_rule_filters_and_takes_model_words(self):
        FakeOllama.mode = "plan"          # the fake model returns a "list / gifts / papa" plan: its filters must not get through
        q = "Qu'est-ce que je dois vérifier ?"
        plan = gb.hybrid_plan(q, self.idx, "2026-12-25", self.url, "m")
        self.assertEqual(plan["mode"], "to_verify")
        self.assertEqual(plan["themes"], [])
        self.assertEqual(plan["entities"], [])

    def test_hybrid_falls_back_to_rules_when_model_down(self):
        q = "Quels cadeaux j'ai faits en 2026 ?"
        plan = gb.hybrid_plan(q, self.idx, "2026-12-25", "http://127.0.0.1:9", "m", timeout=1)
        self.assertEqual(plan, gb.rule_plan(q, self.idx, "2026-12-25"))

    def test_llm_plan_down_raises(self):
        with self.assertRaises(RuntimeError):
            gb.llm_plan("x", self.idx, "2026-12-25", "http://127.0.0.1:9", "m", timeout=1)

    # --- embeddings
    def test_embeddings_add_semantic_links(self):
        vs = gb.embed_texts(["il dort mal", "le Raspberry est lent"], self.url, "m")
        self.assertEqual(len(vs), 2)
        self.assertGreater(gb.cosine(vs[0], vs[0]), 0.99)
        self.assertLess(gb.cosine(vs[0], vs[1]), 0.3)

    def test_meaning_links_are_weak_and_flagged(self):
        notes = ge.oracle_fields(RAW)
        base = gb.build_links(notes)
        have = {tuple(sorted((l["a"], l["b"]))) for l in base}
        # two notes with nothing in common (no entity, no theme) but the same direction in the embedding space;
        # every other note gets its own axis, so no other pair looks alike
        self.assertNotIn(("A03", "A04"), have)
        dim = len(notes)
        vecs = {n["id"]: [1.0 if k == j else 0.0 for k in range(dim)] for j, n in enumerate(notes)}
        ia = [n["id"] for n in notes].index("A03")
        vecs["A04"] = [0.05 if k != ia else 1.0 for k in range(dim)]
        vecs["A04"][[n["id"] for n in notes].index("A04")] = 0.3
        links = gb.build_links(notes, vecs)
        new = [l for l in links if tuple(sorted((l["a"], l["b"]))) not in have]
        self.assertEqual([{l["a"], l["b"]} for l in new], [{"A03", "A04"}])
        l = new[0]
        self.assertEqual((l["types"], l["quality"]), (["semantic"], "meaning"))
        self.assertTrue(1.0 <= l["score"] <= 4.0, l["score"])
        self.assertEqual(l["tier"], "weak")
        self.assertIn("similar meaning", l["why"][0])
        # a higher minimum cosine removes it
        self.assertEqual(len(gb.build_links(notes, vecs, sem_min=0.999)), len(base))

    def test_meaning_adds_to_a_rule_link_without_changing_its_quality(self):
        notes = ge.oracle_fields(RAW)
        rule = {tuple(sorted((l["a"], l["b"]))): l for l in gb.build_links(notes)}
        theme_only = next(k for k, l in rule.items() if l["quality"] == "theme")
        vecs = {n["id"]: [0.0, 1.0] for n in notes}
        vecs[theme_only[0]] = [1.0, 0.0]
        vecs[theme_only[1]] = [1.0, 0.0]
        got = {tuple(sorted((l["a"], l["b"]))): l for l in gb.build_links(notes, vecs)}
        self.assertEqual(got[theme_only]["quality"], "theme")
        self.assertGreater(got[theme_only]["score"], rule[theme_only]["score"])
        self.assertIn("semantic", got[theme_only]["types"])

    # --- extraction
    def test_extraction_scoring_with_perfect_model(self):
        for n in RAW[:20]:
            t = n["truth"]
            pred = schema.clean({"title": "t", "kind": t["kind"], "event_date": t["event_date"], "date_uncertain": t["date_uncertain"],
                                 "confidence": t["confidence"], "entities": t["entities"], "themes": t["themes"], "keywords": [],
                                 "feeling": t["feeling"], "status": t["status"], "impact": 1, "attribute": t["attribute"],
                                 "value": t["value"], "text": n["text"]},
                                n["text"], n["written_on"], THEMES, REG)
            sc = ee.score_note(t, pred)
            for f in ("kind", "date", "themes_f1", "entities_recall", "feeling", "status"):
                self.assertEqual(float(sc[f]), 1.0, f"{n['id']} {f}")

    def test_undated_event_gets_writing_date(self):
        base = {"title": "t", "kind": "event", "event_date": "", "date_uncertain": False, "confidence": "sure", "entities": [],
                "themes": [], "keywords": [], "feeling": {"label": "neutral", "intensity": 1}, "status": "not_applicable",
                "impact": 1, "attribute": "", "value": "", "text": "Un cadeau offert."}
        out = schema.clean(dict(base), "Un cadeau offert.", "2026-12-24", THEMES, REG)
        self.assertEqual(out["event_date"], "2026-12-24")
        out = schema.clean(dict(base, kind="measurement"), "Un cadeau offert.", "2026-12-24", THEMES, REG)
        self.assertEqual(out["event_date"], "")

    def test_clean_replaces_garbage_with_safe_defaults(self):
        out = schema.clean({"kind": "nonsense", "confidence": 3, "status": None, "themes": "x", "feeling": []}, "Une note.", "2026-12-24", THEMES, REG)
        self.assertEqual((out["kind"], out["confidence"], out["status"]), ("fact", "sure", "not_applicable"))
        self.assertEqual(out["feeling"], {"label": "neutral", "intensity": 1})
        self.assertEqual(out["themes"], [])

    def test_prompt_mentions_english_field_names_and_registry(self):
        p = schema.build_prompt(THEMES, REG, "2026-12-24", schema.load_themes_help())
        for word in ("event_date", "date_uncertain", "not_applicable", "Noé", "jeudi"):
            self.assertIn(word, p)

    def test_date_tolerance_and_precision(self):
        t = {"event_date": "2026-11-11"}
        self.assertTrue(ee.date_ok(t, {"event_date": "2026-11-12"}))
        self.assertFalse(ee.date_ok(t, {"event_date": "2026-11-20"}))
        self.assertTrue(ee.date_ok({"event_date": "2007-06"}, {"event_date": "2007-06-15"}))
        self.assertFalse(ee.date_ok({"event_date": "2007-06-15"}, {"event_date": "2007"}))
        self.assertTrue(ee.date_ok({"event_date": ""}, {"event_date": ""}))
        self.assertFalse(ee.date_ok({"event_date": ""}, {"event_date": "2026-01-01"}))

    def test_extract_eval_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            argv = ["extract_eval.py", "--ollama-url", self.url, "--label", "t", "--limit", "8", "--results-dir", d]
            old, sys.argv = sys.argv, argv
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    ee.main()
            finally:
                sys.argv = old
            rows = ge.load_jsonl(pathlib.Path(d) / "extract_t.jsonl")
            self.assertEqual(len(rows), 8)
            self.assertIn("RESULT PER FIELD", buf.getvalue())
            # these cards can be reloaded by graph_eval
            notes = ge.extracted_fields(RAW, str(pathlib.Path(d) / "extract_t.jsonl"))
            self.assertEqual(len(notes), len(RAW))
            self.assertEqual(notes[0]["kind"], RAW[0]["truth"]["kind"])

    def test_extract_eval_stops_when_ollama_down(self):
        with tempfile.TemporaryDirectory() as d:
            old, sys.argv = sys.argv, ["extract_eval.py", "--ollama-url", "http://127.0.0.1:9", "--results-dir", d, "--timeout", "1"]
            try:
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit):
                    ee.main()
            finally:
                sys.argv = old

    def test_graph_eval_runs_with_oracle_fields(self):
        with tempfile.TemporaryDirectory() as d:
            old, sys.argv = sys.argv, ["graph_eval.py", "--fields", "oracle", "--results-dir", d, "--label", "t"]
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    ge.main()
            finally:
                sys.argv = old
            out = buf.getvalue()
            self.assertIn("SUMMARY PER QUESTION TYPE", out)
            self.assertTrue(list(pathlib.Path(d).glob("graph_*_t.csv")))
            self.assertTrue(list(pathlib.Path(d).glob("graph_*_t.sqlite")))


if __name__ == "__main__":
    unittest.main(verbosity=1)
