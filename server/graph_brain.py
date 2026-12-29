#!/usr/bin/env python3
"""Engine of the note network: typed and weighted links, index, question planner, retrieval.

Principle (the same as for the benchmark tables): the model never answers from memory.
  1. A planner turns the question into a plan (mode, filters): with rules, or with the local model.
  2. The code runs the plan: exact filters for lists, lexical search (and semantic search when available),
     then expansion to graph neighbours for association questions.
  3. Only later does a model write the answer from the notes found.

Language-specific parts (stop words, question patterns, prompts) are in ``lang_fr.py``. Standard library only.
"""
import collections
import datetime
import json
import math
import operator
import re
import sqlite3

import lang_fr as lang
import ollama
import schema
from schema import fold, has_phrase


def stem(t):
    return t[:-1] if len(t) > 4 and t[-1] in "sx" else t


def tokens(s, drop=()):
    out = []
    for w in fold(s).split():
        if w in lang.STOP or len(w) < 2 or w in drop:
            continue
        out.append(stem(w))
    return out


def to_day(s):
    p = schema.parse_partial_date(s) if s else None
    if not p:
        return None
    return datetime.date(p[0], p[1] or 1, p[2] or 1)


def date_key(n):
    """Date used to sort and filter: the event date when known, otherwise the writing date."""
    return n["event_date"] or n["written_on"]


def day_precise(n):
    d = n["event_date"] or n["written_on"]
    return to_day(d) if len(d) == 10 else None


def ent_names(n):
    return {fold(e["name"]) for e in n["entities"]}


# ---------------------------------------------------------------- embeddings (optional)
def embed_texts(texts, ollama_url, model="bge-m3", timeout=300):
    return ollama.embed(ollama_url, texts, model, timeout)


def cosine(a, b):
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


# ---------------------------------------------------------------- links
# A link exists as soon as two notes have at least one thing in common (a person or thing, a theme, a
# similar meaning, an update). Nothing is dropped for being weak. Every piece of evidence earns POINTS; the sum of the
# points of a pair is its SCORE, and the score decides its TIER, which is the strength shown in the app.
#
# rule      points for each item in common                                     cap per pair
POINTS = {
    "entity":   {"base": 1.5, "rarity": 4.5, "cap": 9.0},   # person or thing: 1.5 (in every note) to 6 (only these 2 notes)
    "theme":    {"base": 1.0, "rarity": 2.0, "cap": 4.0},   # theme: 1 to 3
    "semantic": {"base": 1.0, "rarity": 3.0, "cap": 4.0},   # AI guess: 1 (just above the minimum cosine) to 4 (identical)
    "replaces": 6.0,                                       # a newer measurement of the same attribute: certain
    "time":     1.5,                                       # written within a few days of each other: 0 to 1.5, and only
}                                                          # on top of 2+ other points (dates alone prove nothing)
# Tier of a link from its score, strongest first: (name, minimum score).
TIERS = (("extreme", 9.0), ("strong", 6.0), ("medium", 3.5), ("weak", 0.0))   # "weak" starts at MIN_LINK_SCORE
TIER_NAMES = tuple(t for t, _ in reversed(TIERS))          # weak, medium, strong, extreme
SCORE_FULL = 10.0                                          # score that draws a full-strength line (weight 1.0)
# Minimum cosine similarity (embeddings) for a "similar meaning" link. To calibrate on your corpus:
# python3 graph_eval.py --embed bge-m3 --sem-min 0.6. Set by --semantic-min / BRAIN_SEMANTIC_MIN.
SEMANTIC_MIN = 0.62
# Lowest score that is kept: below 2 points the only evidence is a lone theme that half the notes share or a lone common
# word, which links notes that have nothing to do with each other. Dropping them loses no expected pair (measured on the
# test corpus). Set by --min-link-score / BRAIN_MIN_LINK_SCORE; 0 keeps every pair with something in common.
MIN_LINK_SCORE = 2.0

# What a link is made of, from the evidence behind it (shown as the line style in the app):
#   fact    a person/thing in common, or a newer measurement that updates an older one (written in the cards)
#   theme   a theme in common (the cards or the texts say the same things), no person/thing
#   meaning only the AI found the two texts similar (embeddings): the least certain
QUALITIES = ("fact", "theme", "meaning")


def link_quality(types):
    t = set(types)
    if t & {"entity", "replaces"}:
        return "fact"
    return "theme" if "theme" in t else "meaning"


def tier_of(score):
    return next(name for name, low in TIERS if score >= low)


def rarity(df, n):
    """1 for something only two notes have, 0 for something every note has."""
    return 1.0 if n <= 2 else min(1.0, max(0.0, math.log(n / df) / math.log(n / 2)))


# Tier from which a link is followed by the search (to widen the results to related notes): weaker links are
# shown in the graph but do not pull unrelated notes into an answer.
SEARCH_MIN_TIER = "medium"


def search_links(links):
    floor = TIER_NAMES.index(SEARCH_MIN_TIER)
    return [l for l in links if TIER_NAMES.index(l["tier"]) >= floor and l["quality"] != "meaning"]


def unit(v):
    n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v] if n else v


def build_links(notes, vecs=None, min_score=None, top_k=None, sem_min=None, time_days=7, sims=None):
    """Weighted, typed links between notes: one per pair that has something in common, with the points it earned.

    Each link carries ``points`` (rule -> points), ``score`` (their sum), ``tier`` (weak/medium/strong/extreme),
    ``weight`` (score / SCORE_FULL, at most 1, for line thickness and sorting), ``types``, ``quality`` and ``why``
    (one sentence per rule, with its points) so that a link can always be explained and the rules tuned.
    ``vecs`` (id -> embedding) adds "similar meaning" evidence for every pair whose cosine reaches ``sem_min``.
    ``top_k`` is only for experiments: a link is never dropped for being too many. ``sims`` caches cosines.
    """
    if min_score is None:
        min_score = MIN_LINK_SCORE
    if sem_min is None:
        sem_min = SEMANTIC_MIN
    N = len(notes)
    df_e, df_t = collections.Counter(), collections.Counter()
    for n in notes:
        df_e.update(ent_names(n))
        df_t.update(set(n["themes"]))
    disp = {}
    for n in notes:
        for e in n["entities"]:
            disp.setdefault(fold(e["name"]), e["name"])
    ev = {}                                    # (a, b) -> {"entity": [(points, text)], ...}

    def add(key, rule, pts, text, direction=None):
        e = ev.setdefault(key, {"dir": None})
        e.setdefault(rule, []).append((pts, text))
        if direction:
            e["dir"] = direction

    def pts(rule, df):
        c = POINTS[rule]
        return c["base"] + c["rarity"] * rarity(df, N)

    # Candidates: pairs that share an entity or a theme, or two measurements. They are listed with an
    # inverted index instead of testing all N² pairs.
    inv, cs = collections.defaultdict(list), set()
    meas = []
    for i, n in enumerate(notes):
        for k in ent_names(n):
            inv[("e", k)].append(i)
        for t in set(n["themes"]):
            inv[("t", t)].append(i)
        if n["kind"] == "measurement":
            meas.append(i)
    for lst in list(inv.values()) + [meas]:
        for x in range(len(lst)):
            for y in range(x + 1, len(lst)):
                cs.add((lst[x], lst[y]))
    for i, j in sorted(cs):
        a, b = notes[i], notes[j]
        key = (a["id"], b["id"])
        for e in sorted(ent_names(a) & ent_names(b)):
            add(key, "entity", pts("entity", df_e[e]), disp.get(e, e))
        for t in sorted(set(a["themes"]) & set(b["themes"])):
            add(key, "theme", pts("theme", df_t[t]), t)
        if a["kind"] == "measurement" and b["kind"] == "measurement" and a["attribute"] and b["attribute"]:
            ta, tb = set(tokens(a["attribute"])), set(tokens(b["attribute"]))
            if ta and tb and len(ta & tb) / len(ta | tb) >= 0.6:
                old, new = (a, b) if date_key(a) <= date_key(b) else (b, a)
                add(key, "replaces", POINTS["replaces"], f"{new['id']} updates {old['id']} ({new['attribute']})",
                    (old["id"], new["id"]))

    # Meaning: every pair of notes that have an embedding.
    if vecs:
        units = {}
        ids = [n["id"] for n in notes if n["id"] in vecs]
        for k, x in enumerate(ids):
            for y in ids[k + 1:]:
                ck = (x, y) if x < y else (y, x)
                c = sims.get(ck) if sims is not None else None
                if c is None:
                    ux = units.get(x) or units.setdefault(x, unit(vecs[x]))
                    uy = units.get(y) or units.setdefault(y, unit(vecs[y]))
                    c = sum(map(operator.mul, ux, uy))
                    if sims is not None:
                        sims[ck] = c
                if c >= sem_min:
                    c0 = POINTS["semantic"]
                    add((x, y), "semantic", c0["base"] + c0["rarity"] * min(1.0, (c - sem_min) / (1 - sem_min)), f"cos {c:.2f}")

    links = []
    for key, e in ev.items():
        total = {r: min(POINTS[r]["cap"], sum(p for p, _ in items)) if r in POINTS and isinstance(POINTS[r], dict)
                 else sum(p for p, _ in items) for r, items in e.items() if r != "dir"}
        a, b = key
        if (a, b) in ev and "time" not in total:
            da, db = day_precise(next(n for n in notes if n["id"] == a)), day_precise(next(n for n in notes if n["id"] == b))
            if sum(total.values()) >= 2.0 and da and db and abs((da - db).days) <= time_days:
                d = abs((da - db).days)
                total["time"] = POINTS["time"] * (1 - d / (time_days + 1))
                e["time"] = [(total["time"], f"{d} day(s) apart")]
        score = round(sum(total.values()), 2)
        if score < min_score:
            continue
        types = sorted(total)
        why = []
        for r in ("entity", "theme", "replaces", "semantic", "time"):
            if r in e:
                names = ", ".join(t for _, t in e[r])
                why.append({"entity": "shared entity: ", "theme": "shared theme: ", 
                            "replaces": "", "semantic": "similar meaning (", "time": ""}[r] + names
                           + (")" if r == "semantic" else "") + f" (+{total[r]:.1f})")
        links.append({"a": a, "b": b, "score": score, "tier": tier_of(score), "weight": round(min(1.0, score / SCORE_FULL), 3),
                      "points": {r: round(v, 2) for r, v in total.items()}, "types": types,
                      "quality": link_quality(types), "why": why, "dir": e["dir"]})
    if top_k:
        # Experiments only: keep the top_k links of every note (a link survives if it is in the top_k of either end).
        keep = set()
        by_node = collections.defaultdict(list)
        for k, l in enumerate(links):
            by_node[l["a"]].append((l["score"], k))
            by_node[l["b"]].append((l["score"], k))
        for lst in by_node.values():
            for _, k in sorted(lst, reverse=True)[:top_k]:
                keep.add(k)
        links = [l for k, l in enumerate(links) if k in keep]
    return links


# ---------------------------------------------------------------- SQLite storage
def save_sqlite(path, notes, links):
    con = sqlite3.connect(path)
    try:
        con.executescript("DROP TABLE IF EXISTS notes; DROP TABLE IF EXISTS links;"
                          "CREATE TABLE notes(id TEXT PRIMARY KEY, written_on TEXT, data TEXT);"
                          "CREATE TABLE links(a TEXT, b TEXT, weight REAL, data TEXT);"
                          "CREATE INDEX links_a ON links(a); CREATE INDEX links_b ON links(b);")
        con.executemany("INSERT INTO notes VALUES (?,?,?)", [(n["id"], n["written_on"], json.dumps(n, ensure_ascii=False)) for n in notes])
        con.executemany("INSERT INTO links VALUES (?,?,?,?)", [(l["a"], l["b"], l["weight"], json.dumps(l, ensure_ascii=False)) for l in links])
        con.commit()
    finally:
        con.close()


def load_sqlite(path):
    con = sqlite3.connect(path)
    try:
        notes = [json.loads(r[0]) for r in con.execute("SELECT data FROM notes ORDER BY written_on, id")]
        links = [json.loads(r[0]) for r in con.execute("SELECT data FROM links ORDER BY weight DESC")]
    finally:
        con.close()
    return notes, links


# ---------------------------------------------------------------- index
class Index:
    def __init__(self, notes, links, registry=None, themes=None, vecs=None, embed_query=None):
        self.notes = {n["id"]: n for n in notes}
        self.order = [n["id"] for n in notes]
        self.registry = registry or {}
        self.themes = themes or schema.load_themes()
        self.vecs = vecs or {}
        self.embed_query = embed_query
        self.adj = collections.defaultdict(list)
        self.replaced = set()
        for l in links:
            self.adj[l["a"]].append((l["b"], l["weight"]))
            self.adj[l["b"]].append((l["a"], l["weight"]))
            if l.get("dir"):
                self.replaced.add(l["dir"][0])
        self.docs = {}
        for n in notes:
            text = " ".join([n["text"], n.get("title", ""), " ".join(n["keywords"]) if n.get("keywords") else "",
                             " ".join(e["name"] for e in n["entities"]), " ".join(lang.THEME_WORDS.get(th, th) for th in n["themes"]),
                             n.get("attribute", ""), n.get("value", "")])
            self.docs[n["id"]] = collections.Counter(tokens(text))
        self.dl = {i: sum(c.values()) for i, c in self.docs.items()}
        self.avg = sum(self.dl.values()) / max(len(self.dl), 1)
        self.df = collections.Counter(t for c in self.docs.values() for t in c)
        self.known = {}
        for n in notes:
            for e in n["entities"]:
                self.known.setdefault(fold(e["name"]), e["name"])
        for name in self.registry:
            self.known.setdefault(fold(name), name)

    def bm25(self, q_tokens, ids=None, k1=1.5, b=0.75):
        N = len(self.docs)
        out = {}
        for i in (ids if ids is not None else self.docs):
            c, s = self.docs[i], 0.0
            for t in set(q_tokens):
                if t in c:
                    idf = math.log(1 + (N - self.df[t] + 0.5) / (self.df[t] + 0.5))
                    s += idf * c[t] * (k1 + 1) / (c[t] + k1 * (1 - b + b * self.dl[i] / self.avg))
            if s > 0:
                out[i] = s
        return out

    def coverage(self, q_tokens, i):
        qs = set(q_tokens)
        return len(qs & set(self.docs[i])) / len(qs) if qs else 0.0


# ---------------------------------------------------------------- plan
MODES = ["list", "value", "timeline", "associative", "cross", "to_verify"]
PLAN_EMPTY = {"mode": "associative", "kinds": [], "themes": [], "entities": [], "year": 0, "statuses": [], "feelings": [],
              "since": "", "search_text": ""}


def rule_plan(question, idx, today):
    """Rule-based planner: the baseline for comparison, and the fallback when the model is unavailable."""
    q = fold(question)
    P = lang.PATTERNS
    p = json.loads(json.dumps(PLAN_EMPTY))
    # entities: registry (aliases) + entities already known in the notes
    for name, info in idx.registry.items():
        if any(has_phrase(q, fold(a)) for a in [name] + list(info.get("aliases", []))):
            p["entities"].append(name)
    for f, name in idx.known.items():
        if name not in p["entities"] and len(f) > 2 and has_phrase(q, f):
            p["entities"].append(name)
    for th, kws in lang.THEME_KW.items():
        if any(re.search(r"(?<![a-z0-9])" + re.escape(k), q) for k in kws):
            p["themes"].append(th)
    p["themes"] = [t for t in p["themes"] if t in idx.themes]
    m = re.search(r"\b(20\d\d)\b", q)
    if m:
        p["year"] = int(m.group(1))
    elif lang.THIS_YEAR in q:
        p["year"] = int(today[:4])
    if P["recent"].search(q):
        p["since"] = (datetime.date.fromisoformat(today) - datetime.timedelta(days=30)).isoformat()
    if P["to_verify"].search(q):
        p["mode"] = "to_verify"
    elif P["timeline"].search(q):
        p["mode"] = "timeline"
    elif P["list"].search(q):
        p["mode"] = "list"
    elif P["value"].search(q):
        p["mode"] = "value"
    if P["cross"].search(q):
        p["mode"] = "cross"
    for kind, kws in lang.KIND_KW.items():
        if any(k in q for k in kws):
            p["kinds"].append(kind)
    if P["pending"].search(q):
        p["statuses"] = ["open", "in_progress"]
    if P["gift_done"].search(q) and "idea" not in p["kinds"]:
        p["kinds"].append("event")
    for label, kws in lang.FEELING_KW.items():
        if any(re.search(r"(?<![a-z0-9])" + re.escape(k), q) for k in kws):
            p["feelings"].append(label)
    if P["worry"].search(q):
        p["statuses"] = p["statuses"] or ["open", "in_progress"]
    p["search_text"] = question
    return fix_plan(p, idx, today)


def fix_plan(p, idx, today):
    """Validate a plan (from the rules or from the model): values outside the lists dropped, entities brought back to their canonical name."""
    out = json.loads(json.dumps(PLAN_EMPTY))
    p = p if isinstance(p, dict) else {}
    out["mode"] = p.get("mode") if p.get("mode") in MODES else "associative"
    out["kinds"] = [k for k in (p.get("kinds") or []) if k in schema.KINDS]
    out["themes"] = [t for t in (p.get("themes") or []) if t in idx.themes]
    out["statuses"] = [s for s in (p.get("statuses") or []) if s in schema.STATUSES]
    out["feelings"] = [f for f in (p.get("feelings") or []) if f in schema.FEELING_LABELS]
    ents = []
    for e in (p.get("entities") or []):
        e = str(e)
        f = fold(e)
        canon = idx.known.get(f)
        if not canon:
            for name, info in idx.registry.items():
                if f in {fold(a) for a in info.get("aliases", [])}:
                    canon = name
        if canon and canon not in idx.registry:
            continue                    # only registry entities (detected by the code) filter; the other names extracted by the
                                        # model vary from one note to the next: their words go through the text search instead
        if canon and canon not in ents:
            ents.append(canon)
    out["entities"] = ents
    try:
        out["year"] = int(p.get("year") or 0)
    except (TypeError, ValueError):
        out["year"] = 0
    d = str(p.get("since") or "")
    out["since"] = d if to_day(d) else ""
    out["search_text"] = str(p.get("search_text") or "")
    return out


PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "mode": {"type": "string", "enum": MODES},
        "kinds": {"type": "array", "items": {"type": "string", "enum": schema.KINDS}},
        "themes": {"type": "array", "items": {"type": "string"}},
        "entities": {"type": "array", "items": {"type": "string"}},
        "year": {"type": "integer"},
        "statuses": {"type": "array", "items": {"type": "string", "enum": schema.STATUSES}},
        "feelings": {"type": "array", "items": {"type": "string", "enum": schema.FEELING_LABELS}},
        "since": {"type": "string"},
        "search_text": {"type": "string"},
    },
    "required": ["mode", "kinds", "themes", "entities", "year", "statuses", "feelings", "since", "search_text"],
}


def llm_plan(question, idx, today, ollama_url, model, timeout=120):
    system = lang.PLAN_PROMPT.format(
        today=today, kinds=", ".join(schema.KINDS), themes=", ".join(idx.themes),
        registry="; ".join(f"{n} ({', '.join(i.get('aliases', []))})" for n, i in idx.registry.items()),
        known=", ".join(sorted(set(idx.known.values()))), year=today[:4],
        since=(datetime.date.fromisoformat(today) - datetime.timedelta(days=30)).isoformat())
    try:
        raw = ollama.chat_json(ollama_url, model, system, question, PLAN_SCHEMA, timeout, num_predict=400)
    except RuntimeError as e:
        raise RuntimeError(f"planner unavailable: {e}")
    plan = fix_plan(raw, idx, today)
    if not plan["search_text"]:
        plan["search_text"] = question
    return plan


def hybrid_plan(question, idx, today, ollama_url, model, timeout=120):
    """Filters from the rules (stable) + search words from the model (synonyms: "motorcycle licence" for "permis moto").
    The model alone over-filters (kind, status, theme) and picks the wrong mode: we only let it write the search text."""
    plan = rule_plan(question, idx, today)
    try:
        text = llm_plan(question, idx, today, ollama_url, model, timeout)["search_text"]
    except RuntimeError:
        return plan
    if text and text.strip() != question.strip() and len(text.split()) <= 20:
        plan["search_text"] = text.strip()
    return plan


# ---------------------------------------------------------------- retrieval
# The feeling is kept on the card (to re-read, for the interface) but is NOT used to search: a badly extracted tone label must
# not make an answer disappear. Set USE_TONE = True (or --tone) to try it as a filter.
USE_TONE = False

LIVED = {"event", "observation"}      # the boundary is blurry, even for a human: search does not tell them apart


def kind_ok(kind, wanted):
    return kind in wanted or (kind in LIVED and bool(LIVED & set(wanted)))


def passes(n, plan, with_entities=True, use_since=False):
    if plan["kinds"] and not kind_ok(n["kind"], plan["kinds"]):
        return False
    if plan["themes"] and not set(plan["themes"]) & set(n["themes"]):
        return False
    if with_entities and plan["entities"] and not {fold(e) for e in plan["entities"]} & ent_names(n):
        return False
    if plan["year"] and date_key(n)[:4] != str(plan["year"]):
        return False
    if plan["statuses"] and n["status"] not in plan["statuses"]:
        return False
    if USE_TONE and plan["feelings"] and n["feeling"]["label"] not in plan["feelings"]:
        return False
    if use_since and plan["since"] and date_key(n) < plan["since"][:len(date_key(n))]:
        return False
    return True


def has_filters(plan, with_entities=True):
    keys = ["kinds", "themes", "statuses"] + (["feelings"] if USE_TONE else []) + (["entities"] if with_entities else [])
    return any(plan[k] for k in keys) or plan["year"] or plan["since"]


def retrieve(idx, plan, question, limit=12, expand_min=0.55, dense_min=0.5, cover_min=0.6):
    """Run a plan. Returns an ordered list of (id, score, reason)."""
    mode = plan["mode"]
    query = plan["search_text"] or question
    ent_alias = set()
    for e in plan["entities"]:
        ent_alias.update(fold(e).split())
        for a in idx.registry.get(e, {}).get("aliases", []):
            ent_alias.update(fold(a).split())
    qt = tokens(query, drop=ent_alias)
    all_ids = idx.order

    if mode == "to_verify":
        hits = [i for i in all_ids if (idx.notes[i]["kind"] == "to_verify" or idx.notes[i]["confidence"] == "to_verify")
                and idx.notes[i]["status"] in schema.ACTIVE and passes(idx.notes[i], plan, use_since=True)]
        return [(i, 1.0, "to verify") for i in sorted(hits, key=lambda i: date_key(idx.notes[i]))][:limit]

    if mode == "list":
        if has_filters(plan):
            hits = [i for i in all_ids if passes(idx.notes[i], plan, use_since=True)]
            return [(i, 1.0, "exact filter") for i in sorted(hits, key=lambda i: (date_key(idx.notes[i]), i))][:30]
        mode = "associative"

    sem = {}
    if idx.embed_query and idx.vecs:
        try:
            qv = idx.embed_query(query)
            sem = {i: cosine(qv, v) for i, v in idx.vecs.items()}
        except RuntimeError:
            sem = {}

    if mode == "value":
        cand = [i for i in all_ids if passes(idx.notes[i], plan)] if has_filters(plan) else list(all_ids)
        scores = idx.bm25(qt, cand)
        if lang.PATTERNS["numeric_answer"].search(fold(question)):
            for i in list(scores):
                if re.search(r"\d", idx.notes[i]["text"]):
                    scores[i] *= 1.3
        if not scores and has_filters(plan):
            scores = idx.bm25(qt, list(all_ids))
        if not scores:
            return []
        top = max(scores.values())
        best = [i for i, s in scores.items() if s >= 0.6 * top and idx.coverage(qt, i) >= cover_min * 0.6]
        best.sort(key=lambda i: date_key(idx.notes[i]), reverse=True)
        best.sort(key=lambda i: i in idx.replaced)
        return [(i, scores[i] / top, "most recent value") for i in best][:limit]

    # associative, cross, timeline: seeds first, then expansion to neighbours
    cross = mode == "cross"
    ent_f = {fold(e) for e in plan["entities"]}
    ent_ids = [i for i in all_ids if not ent_f or ent_f & ent_names(idx.notes[i])]
    lexical = {}
    bm = idx.bm25(qt, ent_ids)
    if bm:
        top = max(bm.values())
        for i, s_ in sorted(bm.items(), key=lambda kv: -kv[1])[:6]:
            if s_ / top >= 0.5 and idx.coverage(qt, i) >= cover_min:
                lexical[i] = 0.8 * s_ / top
    seeds = {}
    anchor = [i for i in lexical if idx.coverage(qt, i) >= 0.75]
    if len(lexical) >= 2 or (len(anchor) == 1 and len(qt) >= 3):   # the words of the question are enough to find the subject
        for i, sc in lexical.items():
            seeds[i] = (sc, "question words")
    elif plan["themes"] or plan["kinds"] or plan["statuses"] or (USE_TONE and plan["feelings"]):
        for i in all_ids:
            n = idx.notes[i]
            if cross and plan["entities"]:
                ok = passes(n, plan, with_entities=False) or bool(ent_f & ent_names(n))
            else:
                ok = passes(n, plan)
            if ok:
                seeds[i] = (1.0, "theme and entity")
        for i, sc in lexical.items():
            seeds.setdefault(i, (sc, "question words"))
    else:
        for i, sc in lexical.items():
            seeds[i] = (sc, "question words")
    for i, c in sorted(sem.items(), key=lambda kv: -kv[1])[:5]:
        if c >= dense_min and (not plan["entities"] or i in ent_ids) and i not in seeds:
            seeds[i] = (min(0.9, c), "similar meaning")
    if not seeds:
        return []
    result = dict(seeds)
    for i, (sc, _) in list(seeds.items()):
        for nb, w in ([] if mode == "timeline" else idx.adj[i]):     # a timeline follows its subject, it does not spread to neighbours
            if w < (0.4 if cross else expand_min):
                continue
            if plan["entities"] and not cross and not (ent_f & ent_names(idx.notes[nb])):
                continue
            cand = sc * w * 0.9
            if nb not in result or cand > result[nb][0]:
                result[nb] = (cand, f"linked to {i}")
    ranked = sorted(result.items(), key=lambda kv: (-kv[1][0], date_key(idx.notes[kv[0]])))[:limit]
    ranked = [(i, s, why) for i, (s, why) in ranked if s >= 0.3]
    if mode == "timeline":
        ranked.sort(key=lambda r: (date_key(idx.notes[r[0]]), r[0]))
    return ranked
