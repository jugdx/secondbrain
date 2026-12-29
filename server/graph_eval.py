#!/usr/bin/env python3
"""Measure the note network: quality of the links, then answers to the questions (notes found).

  python3 graph_eval.py --fields oracle                       # perfect extraction: the ceiling of the link and search rules
  python3 graph_eval.py --fields results/extract_e4b.jsonl    # with the cards the model really extracted
  python3 graph_eval.py --fields oracle --planner llm --ollama-url http://your-ollama-host:11434
  python3 graph_eval.py --fields oracle --embed bge-m3 --ollama-url http://your-ollama-host:11434

Nothing leaves your network. Standard library only.
"""
import argparse
import collections
import csv
import datetime
import json
import pathlib
import sys

import graph_brain as gb
import schema

HERE = pathlib.Path(__file__).resolve().parent
NO_THREAD = {"misc"}


def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def oracle_fields(notes):
    out = []
    for n in notes:
        t = n["truth"]
        out.append({"id": n["id"], "written_on": n["written_on"], "thread": n["thread"], "title": "", "text": n["text"], "kind": t["kind"],
                    "event_date": t["event_date"], "date_uncertain": t["date_uncertain"], "confidence": t["confidence"],
                    "entities": t["entities"], "themes": t["themes"], "keywords": [], "feeling": t["feeling"],
                    "status": t["status"], "attribute": t["attribute"], "value": t["value"]})
    return out


def extracted_fields(notes, path):
    pred = {r["id"]: r["pred"] for r in load_jsonl(path)}
    out = []
    for n in notes:
        p = pred.get(n["id"])
        if p is None:
            p = {"kind": "fact", "event_date": "", "date_uncertain": False, "confidence": "sure", "entities": [], "themes": [],
                 "keywords": [], "feeling": {"label": "neutral", "intensity": 1}, "status": "not_applicable", "attribute": "", "value": "",
                 "title": "", "text": n["text"]}
        d = dict(p)
        d.update({"id": n["id"], "written_on": n["written_on"], "thread": n["thread"]})
        d.setdefault("title", "")
        out.append(d)
    return out


# ---------------------------------------------------------------- links
def true_pairs(notes, cross):
    by = collections.defaultdict(list)
    for n in notes:
        if n["thread"] not in NO_THREAD:
            by[n["thread"]].append(n["id"])
    pairs = set()
    for ids in by.values():
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                pairs.add(tuple(sorted((ids[i], ids[j]))))
    for a, b in cross:
        pairs.add(tuple(sorted((a, b))))
    return pairs


def eval_links(notes, links, cross):
    """Links against the ground truth (pairs of notes of the same thread), for each tier and everything above it."""
    truth = true_pairs(notes, cross)
    res = {}
    groups = [("all links", links)]
    for k, t in enumerate(gb.TIER_NAMES[1:], 1):
        groups.append((f"tier {t} or above", [l for l in links if gb.TIER_NAMES.index(l["tier"]) >= k]))
    for name, sel in groups:
        got = {tuple(sorted((l["a"], l["b"]))) for l in sel}
        tp = got & truth
        in_thread = {n["id"] for n in notes if n["thread"] not in NO_THREAD}
        covered = {i for p in tp for i in p}
        res[name] = {"n": len(got), "precision": len(tp) / len(got) if got else 0.0,
                     "pair_recall": len(tp) / len(truth) if truth else 0.0,
                     "linked_notes": len(covered & in_thread) / len(in_thread)}
    false = sorted((l for l in links if tuple(sorted((l["a"], l["b"]))) not in truth), key=lambda l: -l["score"])
    return res, false, truth


# ---------------------------------------------------------------- questions
def score(q, ranked, idx):
    got = [i for i, _, _ in ranked]
    exp, tol, mn = set(q["expected"]), set(q["tolerated"]), set(q["must_not"])
    kind = q["kind"]
    rec = len(exp & set(got)) / len(exp) if exp else 1.0
    wrong = [i for i in got if i not in exp and i not in tol]
    prec = len(exp & set(got)) / max(1, len(exp & set(got)) + len(wrong)) if exp else (1.0 if not got else 0.0)
    if kind == "empty":
        ok = not got
    elif kind == "value":
        ok = bool(got) and got[0] == q["expected"][0]
    elif kind == "list":
        ok = rec >= 0.9 and prec >= 0.75
    else:
        ok = rec >= 0.7 and prec >= 0.4 and not (mn & set(got))
        if kind == "timeline":
            dates = [gb.date_key(idx.notes[i]) for i in got]
            ok = ok and dates == sorted(dates)
    return ok, rec, prec, wrong, sorted(mn & set(got))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fields", default="oracle", help="'oracle' (ground truth) or a results/extract_*.jsonl file")
    ap.add_argument("--notes", default=str(HERE / "notes.jsonl"))
    ap.add_argument("--questions", default=str(HERE / "questions_graph.jsonl"))
    ap.add_argument("--planner", choices=["rules", "llm", "hybrid"], default="rules",
                    help="rules: rules; llm: plan written by the model; hybrid: filters from the rules + search words from the model")
    ap.add_argument("--ollama-url", default="http://localhost:11434")
    ap.add_argument("--model", default="gemma4:e4b")
    ap.add_argument("--embed", default="", help="Ollama embedding model (e.g. bge-m3): turns on semantic links and search")
    ap.add_argument("--sem-min", type=float, default=gb.SEMANTIC_MIN,
                    help="minimum cosine for a \"similar meaning\" link (only with --embed); try 0.5 to 0.8")
    ap.add_argument("--today", default="2026-12-25")
    ap.add_argument("--min-score", type=float, default=None, help="minimum link score in points (default: graph_brain.MIN_LINK_SCORE)")
    ap.add_argument("--expand-min", type=float, default=0.55)
    ap.add_argument("--label", default="graph")
    ap.add_argument("--results-dir", default=str(HERE / "results"))
    ap.add_argument("--only", default="", help="comma-separated question ids")
    ap.add_argument("--tone", action="store_true", help="use the feeling as a search filter (off by default)")
    ap.add_argument("--show", default="", help="print the links of a note (e.g. S08)")
    a = ap.parse_args()

    gb.USE_TONE = a.tone
    raw = load_jsonl(a.notes)
    notes = oracle_fields(raw) if a.fields == "oracle" else extracted_fields(raw, a.fields)
    questions = load_jsonl(a.questions)
    if a.only:
        questions = [q for q in questions if q["id"] in set(a.only.split(","))]
    registry, themes = schema.load_registry(), schema.load_themes()
    cross = json.loads((HERE / "links_cross.json").read_text(encoding="utf-8")) if (HERE / "links_cross.json").exists() else []

    vecs, embed_query = None, None
    if a.embed:
        try:
            vs = gb.embed_texts([f"{n.get('title', '')} {n['text']}" for n in notes], a.ollama_url, a.embed)
            vecs = {n["id"]: v for n, v in zip(notes, vs)}
            embed_query = lambda t: gb.embed_texts([t], a.ollama_url, a.embed)[0]
        except RuntimeError as e:
            sys.exit(str(e))

    links = gb.build_links(notes, vecs, min_score=a.min_score, sem_min=a.sem_min)
    idx = gb.Index(notes, gb.search_links(links), registry, themes, vecs, embed_query)
    print(f"{len(notes)} notes (cards: {'ground truth' if a.fields == 'oracle' else a.fields}), {len(links)} links, "
          f"planner: {a.planner}{', embeddings ' + a.embed if a.embed else ''}\n")

    lres, false, truth = eval_links(notes, links, cross)
    print("LINKS")
    for name, r in lres.items():
        print(f"  {name:<28} {r['n']:>4} links   precision {r['precision']:.0%}   pair recall {r['pair_recall']:.0%}   thread notes linked {r['linked_notes']:.0%}")
    for tier in reversed(gb.TIER_NAMES):
        sel = [l for l in links if l["tier"] == tier]
        if sel:
            tp = sum(tuple(sorted((l["a"], l["b"]))) in truth for l in sel)
            low = dict(gb.TIERS)[tier]
            print(f"    tier {tier:<8} (score >= {low:<4}) {len(sel):>4} links   precision {tp / len(sel):.0%}")
    for qual in gb.QUALITIES:
        sel = [l for l in links if l["quality"] == qual]
        if sel:
            tp = sum(tuple(sorted((l["a"], l["b"]))) in truth for l in sel)
            print(f"    quality {qual:<8} {len(sel):>4} links   precision {tp / len(sel):.0%}")
    print("  strongest links that are not in the same thread (to review: false links or useful links?):")
    for l in false[:8]:
        print(f"    {l['a']}-{l['b']}  {l['score']:.1f}  {'; '.join(l['why'][:3])}")
    if a.show:
        print(f"\n  links of {a.show}:")
        for l in sorted((l for l in links if a.show in (l["a"], l["b"])), key=lambda l: -l["score"]):
            other = l["b"] if l["a"] == a.show else l["a"]
            print(f"    {other:<4} {l['score']:.1f} {l['tier']:<7}  {','.join(l['types'])}  {'; '.join(l['why'][:3])}")

    rows, per_kind = [], collections.defaultdict(list)
    print("\nQUESTIONS")
    for q in questions:
        if a.planner == "hybrid":
            plan = gb.hybrid_plan(q["question"], idx, a.today, a.ollama_url, a.model)
        elif a.planner == "llm":
            try:
                plan = gb.llm_plan(q["question"], idx, a.today, a.ollama_url, a.model)
            except RuntimeError as e:
                print(f"  {q['id']} planner failed ({e}): rule-based plan")
                plan = gb.rule_plan(q["question"], idx, a.today)
        else:
            plan = gb.rule_plan(q["question"], idx, a.today)
        ranked = gb.retrieve(idx, plan, q["question"], expand_min=a.expand_min)
        ok, rec, prec, wrong, bad = score(q, ranked, idx)
        tone = bool(plan["feelings"]) and not a.tone       # question about the tone: counted apart
        per_kind["tone (not scored)" if tone else q["kind"]].append(ok)
        rows.append({"id": q["id"], "kind": q["kind"], "question": q["question"], "ok": "OK" if ok else "KO", "recall": f"{rec:.2f}",
                     "precision": f"{prec:.2f}", "expected": " ".join(q["expected"]), "found": " ".join(i for i, _, _ in ranked),
                     "extra": " ".join(wrong), "forbidden": " ".join(bad), "plan": json.dumps(plan, ensure_ascii=False)})
        print(f"  {q['id']} {('tone' if tone else q['kind']):<11} {'OK' if ok else 'KO'}  recall {rec:.0%} precision {prec:.0%}  {q['question']}")
        if not ok:
            print(f"        expected : {' '.join(q['expected']) or '(nothing)'}")
            print(f"        found    : {' '.join(i for i, _, _ in ranked) or '(nothing)'}")
            if wrong:
                print(f"        extra    : {' '.join(wrong)}")
            if bad:
                print(f"        FORBIDDEN: {' '.join(bad)}")
            print(f"        plan     : mode={plan['mode']} kinds={plan['kinds']} themes={plan['themes']} entities={plan['entities']} "
                  f"statuses={plan['statuses']} feelings={plan['feelings']} since={plan['since']}")

    print("\nSUMMARY PER QUESTION TYPE")
    tot_ok = tot = 0
    for k, v in per_kind.items():
        print(f"  {k:<18} {sum(v):>2}/{len(v):<2} {sum(v) / len(v):.0%}")
        if not k.startswith("tone"):
            tot_ok += sum(v)
            tot += len(v)
    print(f"  {'TOTAL (no tone)':<18} {tot_ok:>2}/{tot:<2} {tot_ok / tot:.0%}")

    out = pathlib.Path(a.results_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M")
    path = out / f"graph_{stamp}_{a.label}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    gb.save_sqlite(str(out / f"graph_{stamp}_{a.label}.sqlite"), notes, links)
    print(f"\nDetail: {path}\nGraph: {path.with_suffix('.sqlite')}")


if __name__ == "__main__":
    main()
