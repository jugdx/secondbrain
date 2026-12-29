#!/usr/bin/env python3
"""Converts a vault written by the previous French-keyed version into the current English format.

  python3 migrate_vault.py --src /path/to/old_vault --out /path/to/new_vault

The source vault is never modified: notes, registry.json and themes.json are written to --out. Check the result
(start the server on --out), then swap the folders. Note files keep their names and their text; only the front
matter keys, the card keys and the enum values change (see the tables below).
"""
import argparse
import json
import pathlib
import re
import sys

FRONT = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.S)

KINDS = {"fait": "fact", "evenement": "event", "observation": "observation", "projet": "project",
         "question_ouverte": "open_question", "a_verifier": "to_verify", "regle": "rule", "mesure": "measurement",
         "objectif": "goal", "idee": "idea"}
CONFIDENCE = {"sur": "sure", "incertain": "uncertain", "a_verifier": "to_verify"}
STATUS = {"ouvert": "open", "en_cours": "in_progress", "resolu": "resolved", "sans_objet": "not_applicable"}
CATEGORY = {"personne": "person", "lieu": "place", "objet": "object", "marque": "brand", "organisation": "organization",
            "oeuvre": "work", "projet": "project"}
FEELING = {"neutre": "neutral", "joyeux": "joyful", "enthousiaste": "enthusiastic", "fier": "proud", "serein": "serene",
           "preoccupe": "worried", "inquiet": "anxious", "frustre": "frustrated", "indecis": "undecided",
           "ambitieux": "ambitious", "fatigue": "tired", "agace": "annoyed"}
THEMES = {"enfants": "children", "sommeil": "sleep", "ecrans": "screens", "sante": "health", "famille": "family",
          "cadeaux": "gifts", "vehicules": "vehicles", "finances": "finances", "maison": "home", "travaux": "renovation",
          "informatique": "computing", "nas-ia": "homelab", "vetements": "clothing", "carriere": "career",
          "equipe": "team", "loisirs": "leisure", "voyages": "travel", "administratif": "admin", "cuisine": "cooking",
          "jardin": "garden", "lecture": "reading", "sport": "sport", "voisinage": "neighborhood", "idees": "ideas"}


def card(old):
    ents = [{"name": e.get("nom", ""), "category": CATEGORY.get(e.get("categorie"), "object")}
            for e in old.get("entites") or [] if isinstance(e, dict)]
    r = old.get("ressenti") or {}
    new = {
        "title": old.get("titre", ""),
        "kind": KINDS.get(old.get("genre"), "observation"),
        "event_date": old.get("date_evenement", ""),
        "date_uncertain": bool(old.get("date_incertaine", False)),
        "confidence": CONFIDENCE.get(old.get("confiance"), "sure"),
        "entities": ents,
        "themes": [THEMES.get(t, t) for t in old.get("themes") or []],
        "feeling": {"label": FEELING.get(r.get("etiquette"), "neutral"), "intensity": r.get("intensite", 1)},
        "status": STATUS.get(old.get("statut"), "open"),
        "attribute": old.get("attribut", ""),
        "value": old.get("valeur", ""),
    }
    if "mots_cles" in old:
        new["keywords"] = old["mots_cles"]
    if "impact" in old:
        new["impact"] = old["impact"]
    return new


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", required=True, help="old vault (contains notes/)")
    ap.add_argument("--out", required=True, help="new vault to create (must not exist yet)")
    a = ap.parse_args()
    src, out = pathlib.Path(a.src), pathlib.Path(a.out)
    if not (src / "notes").is_dir():
        sys.exit(f"{src}/notes not found")
    if out.exists():
        sys.exit(f"{out} already exists: choose a new folder")
    (out / "notes").mkdir(parents=True)
    done, skipped = 0, []
    for f in sorted((src / "notes").glob("*.md")):
        m = FRONT.match(f.read_text(encoding="utf-8"))
        if not m:
            skipped.append(f.name)
            continue
        kv = {}
        for line in m.group(1).split("\n"):
            k, _, v = line.partition(":")
            kv[k.strip()] = v.strip()
        try:
            old = json.loads(kv["fiche"])
            c = card(old)
            note = (f"---\nid: {kv['id']}\nwritten_on: {kv['saisie']}\n"
                    f"card: {json.dumps(c, ensure_ascii=False, separators=(',', ':'))}\n---\n{m.group(2).strip()}\n")
        except (KeyError, ValueError):
            skipped.append(f.name)
            continue
        (out / "notes" / f.name).write_text(note, encoding="utf-8")
        done += 1
    reg = src / "registry.json"
    if reg.exists():
        old = json.loads(reg.read_text(encoding="utf-8"))
        new = {n: {"category": CATEGORY.get(i.get("categorie"), "object"), "aliases": i.get("alias", [])}
               for n, i in old.items()}
        (out / "registry.json").write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if (src / "themes.json").exists():
        print("themes.json found: it is not converted (theme ids are English now). Edit it by hand, or delete it to "
              "use the built-in list.")
    print(f"{done} note(s) converted, {len(skipped)} skipped {skipped if skipped else ''}")


if __name__ == "__main__":
    main()
