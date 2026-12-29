#!/usr/bin/env python3
"""Measure what your local model extracts from a note (kind, date, entities, themes, feeling, status).

  python3 extract_eval.py --label e4b
  python3 extract_eval.py --label e4b --limit 10          # quick trial
  python3 extract_eval.py --dry-run                       # print the prompt of one note, call nothing

Writes results/extract_<label>.jsonl (extracted cards, to feed to graph_eval.py --fields) and a detail CSV.
Only your own Ollama is contacted. Standard library only.
"""
import argparse
import csv
import datetime
import json
import pathlib
import sys
import time

import ollama
import schema

HERE = pathlib.Path(__file__).resolve().parent


def load_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


# ---------------------------------------------------------------- scoring
def date_ok(truth, pred):
    t, p = truth["event_date"], pred["event_date"]
    if not t:
        return not p
    if not p:
        return False
    if len(t) < len(p):                       # the model is more precise than the truth: compare at the level of the truth
        p = p[:len(t)]
    if len(p) < len(t):
        return False
    if len(t) == 10:
        try:
            return abs((datetime.date.fromisoformat(t) - datetime.date.fromisoformat(p)).days) <= 1
        except ValueError:
            return False
    return t == p


def prf(truth, pred):
    t, p = set(truth), set(pred)
    if not t and not p:
        return 1.0, 1.0, 1.0
    tp = len(t & p)
    r = tp / len(t) if t else 1.0
    pr = tp / len(p) if p else 1.0
    f = 2 * r * pr / (r + pr) if r + pr else 0.0
    return r, pr, f


def ent_match(a, b):
    a, b = schema.fold(a), schema.fold(b)
    return bool(a and b and (a == b or a in b or b in a))


def ent_scores(truth, pred):
    tn, pn = [e["name"] for e in truth], [e["name"] for e in pred]
    rec = sum(1 for t in tn if any(ent_match(t, p) for p in pn)) / len(tn) if tn else 1.0
    pre = sum(1 for p in pn if any(ent_match(t, p) for t in tn)) / len(pn) if pn else 1.0
    return rec, pre


def coarse(status):
    return "active" if status in schema.ACTIVE else "closed"


def score_note(truth, pred):
    f_t, f_p = truth["feeling"], pred["feeling"]
    er, ep = ent_scores(truth["entities"], pred["entities"])
    th_r, th_p, th_f = prf(truth["themes"], pred["themes"])
    return {
        "kind": pred["kind"] == truth["kind"],
        "date": date_ok(truth, pred),
        "date_uncertain": pred["date_uncertain"] == truth["date_uncertain"],
        "confidence": pred["confidence"] == truth["confidence"],
        "themes_f1": th_f, "themes_recall": th_r, "themes_precision": th_p,
        "entities_recall": er, "entities_precision": ep,
        "feeling": f_p["label"] == f_t["label"],
        "valence": schema.VALENCE.get(f_p["label"], "0") == schema.VALENCE.get(f_t["label"], "0"),
        "status": coarse(pred["status"]) == coarse(truth["status"]),
    }


FIELDS = ["kind", "date", "date_uncertain", "confidence", "themes_f1", "entities_recall", "entities_precision", "feeling", "valence", "status"]
PRED_KEYS = ("kind", "event_date", "date_uncertain", "confidence", "entities", "themes", "keywords", "feeling", "status",
             "attribute", "value", "title", "text")
LABELS = {"kind": "kind", "date": "event date (±1 day)", "date_uncertain": "date uncertain", "confidence": "confidence",
          "themes_f1": "themes (F1)", "entities_recall": "entities: recall", "entities_precision": "entities: precision",
          "feeling": "feeling (exact label)", "valence": "feeling (positive / negative)", "status": "status (active / closed)"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ollama-url", default="http://localhost:11434")
    ap.add_argument("--model", default="gemma4:e4b")
    ap.add_argument("--notes", default=str(HERE / "notes.jsonl"))
    ap.add_argument("--label", default="e4b")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="comma-separated note ids")
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--results-dir", default=str(HERE / "results"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    notes = load_jsonl(a.notes)
    if a.only:
        notes = [n for n in notes if n["id"] in set(a.only.split(","))]
    if a.limit:
        notes = notes[:a.limit]
    themes, registry, helps = schema.load_themes(), schema.load_registry(), schema.load_themes_help()
    fmt = schema.build_schema(themes)

    if a.dry_run:
        n = notes[0]
        print(schema.build_prompt(themes, registry, n["written_on"], helps))
        print("\n--- note ---\n" + n["text"])
        return

    out_dir = pathlib.Path(a.results_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl = out_dir / f"extract_{a.label}.jsonl"
    rows, sums, failures = [], {f: 0.0 for f in FIELDS}, 0
    t0 = time.time()
    with open(jsonl, "w", encoding="utf-8") as fo:
        for k, n in enumerate(notes, 1):
            system = schema.build_prompt(themes, registry, n["written_on"], helps)
            t1 = time.time()
            try:
                raw = ollama.chat_json(a.ollama_url, a.model, system, n["text"], fmt, a.timeout, retries=2)
            except RuntimeError as e:
                print(f"  {n['id']} model failure: {e}")
                failures += 1
                if failures >= 3 and failures == k:
                    sys.exit("Three failures in a row: is Ollama reachable? (--ollama-url)")
                continue
            pred = schema.clean(raw, n["text"], n["written_on"], themes, registry)
            pred_light = {key: pred[key] for key in PRED_KEYS}
            fo.write(json.dumps({"id": n["id"], "pred": pred_light}, ensure_ascii=False) + "\n")
            sc = score_note(n["truth"], pred)
            for f in FIELDS:
                sums[f] += float(sc[f])
            bad = [f for f in FIELDS if float(sc[f]) < 1.0 and f not in ("feeling", "valence")]
            rows.append({"id": n["id"], "seconds": f"{time.time() - t1:.1f}", **{f: f"{float(sc[f]):.2f}" for f in FIELDS},
                         "kind_truth": n["truth"]["kind"], "kind_model": pred["kind"],
                         "date_truth": n["truth"]["event_date"], "date_model": pred["event_date"],
                         "themes_truth": " ".join(n["truth"]["themes"]), "themes_model": " ".join(pred["themes"]),
                         "entities_truth": " ".join(e["name"] for e in n["truth"]["entities"]),
                         "entities_model": " ".join(e["name"] for e in pred["entities"]),
                         "feeling_truth": n["truth"]["feeling"]["label"], "feeling_model": pred["feeling"]["label"],
                         "status_truth": n["truth"]["status"], "status_model": pred["status"]})
            print(f"  {n['id']} {time.time() - t1:4.1f}s  " + ("OK" if not bad else "differences: " + ", ".join(bad)))
            fo.flush()

    done = len(rows)
    if not done:
        sys.exit("No note extracted.")
    print(f"\n{done} notes in {time.time() - t0:.0f} s ({(time.time() - t0) / done:.1f} s per note), {failures} failure(s)")
    print("\nRESULT PER FIELD (share of correct notes; for entities and themes, the average of the scores)")
    print("  (the feeling is informative: it is not used by the search)")
    for f in FIELDS:
        print(f"  {LABELS[f]:<32} {sums[f] / done:.0%}")
    path = out_dir / f"extract_{a.label}.csv"
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"\nExtracted cards: {jsonl}\nDetail per note: {path}")
    print(f"Next step: python3 graph_eval.py --fields {jsonl.relative_to(HERE) if jsonl.is_relative_to(HERE) else jsonl} --label {a.label}")


if __name__ == "__main__":
    main()
