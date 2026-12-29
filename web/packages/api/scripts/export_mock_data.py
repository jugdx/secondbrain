#!/usr/bin/env python3
"""Export the network of a demo server to src/mock-data/ (used by mockApi when VITE_USE_MOCKS=true).

Run it ONLY against the made-up demo vault (server/make_demo_vault.py), never against your real notes:
the files it writes are committed to the repository.

  cd server && python3 make_demo_vault.py --out ./demo_vault
  BRAIN_TOKEN=... python3 graph_server.py --vault ./demo_vault        # still in server/
  BRAIN_TOKEN=... pnpm --filter @brain/api export-mock -- http://127.0.0.1:8099   # from web/
"""
import json
import os
import pathlib
import sys
import urllib.request

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8099").rstrip("/")
token = os.environ.get("BRAIN_TOKEN", "")
if not token:
    sys.exit("BRAIN_TOKEN is missing (the token of the demo server).")
out = pathlib.Path(__file__).resolve().parent.parent / "src" / "mock-data"
out.mkdir(parents=True, exist_ok=True)


def get(path):
    req = urllib.request.Request(base + path, headers={"Authorization": "Bearer " + token})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


graph = get("/api/graph")
notes = {n["id"]: get("/api/note?id=" + n["id"]) for n in graph["nodes"]}
registry = get("/api/registry")
(out / "registry.json").write_text(json.dumps(registry, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "graph.json").write_text(json.dumps(graph, ensure_ascii=False, indent=1), encoding="utf-8")
(out / "notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(graph['nodes'])} notes, {len(graph['links'])} links written to {out}")
