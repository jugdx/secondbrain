#!/usr/bin/env python3
"""Create a demo vault with the 85 MADE-UP notes of the test corpus (perfect extraction), to try the app without any real note.

  python3 make_demo_vault.py --out ./demo_vault
  python3 graph_server.py --vault ./demo_vault --ollama-url http://your-ollama-host:11434
"""
import argparse
import json
import pathlib
import shutil

import graph_store as gs

HERE = pathlib.Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fields", default="", help="extracted cards (results/extract_*.jsonl) instead of the ground truth")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    (out / "notes").mkdir(parents=True, exist_ok=True)
    if any((out / "notes").glob("*.md")):
        raise SystemExit(f"{out}/notes already contains notes: pick an empty folder.")
    shutil.copy(HERE / "registry.json", out / "registry.json")
    shutil.copy(HERE / "themes.json", out / "themes.json")
    pred = {}
    if a.fields:
        pred = {r["id"]: r["pred"] for r in (json.loads(l) for l in open(a.fields, encoding="utf-8") if l.strip())}
    n = 0
    for line in open(HERE / "notes.jsonl", encoding="utf-8"):
        r = json.loads(line)
        card = dict(pred.get(r["id"]) or r["truth"])
        if not card.get("title"):
            card["title"] = " ".join(r["text"].split()[:8])
        (out / "notes" / f"{r['id']}.md").write_text(gs.render_note(r["id"], r["written_on"], card, r["text"]), encoding="utf-8")
        n += 1
    print(f"{n} made-up notes written in {out}/notes")


if __name__ == "__main__":
    main()
