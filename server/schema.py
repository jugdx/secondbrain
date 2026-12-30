#!/usr/bin/env python3
"""Note card schema (v1): the fields the model extracts from a note, plus validation and guard rails.

The local model fills one *card* per note (kind, date, entities, themes, feeling, confidence, status...). Everything the code
can decide by itself (aliases known to the registry, impossible dates, invented numbers, values outside a list) is decided by
the code: the model only does what only a model can do.

Language-specific text (prompts, help texts) lives in ``lang_fr.py``. Standard library only.
"""
import datetime
import json
import pathlib
import re
import unicodedata

import lang_fr as lang

HERE = pathlib.Path(__file__).resolve().parent

KINDS = ["fact", "event", "observation", "project", "open_question", "to_verify", "rule", "measurement", "goal", "idea"]
CONFIDENCE = ["sure", "uncertain", "to_verify"]
STATUSES = ["open", "in_progress", "resolved", "not_applicable"]
ACTIVE = {"open", "in_progress"}
CATEGORIES = ["person", "place", "object", "brand", "organization", "work", "project"]
FEELING_LABELS = ["neutral", "joyful", "enthusiastic", "proud", "serene", "worried", "anxious", "frustrated", "undecided", "ambitious",
                  "tired", "annoyed"]
VALENCE = {"joyful": "+", "enthusiastic": "+", "proud": "+", "serene": "+", "ambitious": "+",
           "worried": "-", "anxious": "-", "frustrated": "-", "tired": "-", "annoyed": "-", "neutral": "0", "undecided": "0"}
VALIDITY = {"fact": "lasting", "event": "one_off", "observation": "one_off", "project": "ongoing", "open_question": "ongoing",
            "to_verify": "ongoing", "rule": "lasting", "measurement": "until_changed", "goal": "ongoing", "idea": "lasting"}


# ---------------------------------------------------------------- text helpers
def fold(s):
    """Lower case, no accents, no punctuation: used to compare names and words."""
    s = str(s).lower().replace("œ", "oe").replace("æ", "ae")
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def one_line(s):
    return re.sub(r"\s+", " ", str(s)).strip()


def numbers(s):
    return set(re.findall(r"\d+(?:[.,]\d+)?", s))


def has_phrase(folded_text, folded_phrase):
    return bool(folded_phrase) and re.search(r"(?<![a-z0-9])" + re.escape(folded_phrase) + r"(?![a-z0-9])", folded_text) is not None


# ---------------------------------------------------------------- themes and registry
def load_themes(path=None):
    p = pathlib.Path(path) if path else HERE / "themes.json"
    return [t["id"] for t in json.loads(p.read_text(encoding="utf-8"))]


def load_themes_help(path=None):
    p = pathlib.Path(path) if path else HERE / "themes.json"
    return {t["id"]: t.get("help", "") for t in json.loads(p.read_text(encoding="utf-8"))}


def load_registry(path=None):
    """Registry of the people and things you mention: ``{canonical name: {category, aliases[], description?, date?}}``.
    Known aliases are detected by the code, not by the model."""
    p = pathlib.Path(path) if path else HERE / "registry.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def registry_hits(text, registry):
    """Registry entities mentioned in the text (by name or by alias)."""
    ft = fold(text)
    out = []
    for name, info in registry.items():
        if any(has_phrase(ft, fold(a)) for a in [name] + list(info.get("aliases", []))):
            out.append({"name": name, "category": info.get("category", "object")})
    return out


def entry_keys(name, info):
    """Every way an entry of the registry is written (its name and its aliases), folded: two entries that share one are the same person or thing."""
    return {fold(name)} | {fold(a) for a in info.get("aliases", []) if fold(a)}


def merge_plan(local, foreign):
    """How two entries of the same person or thing become one. ``foreign`` is the one that stays (its name is kept; ours becomes an alias).

    Returns ``{entry, fields, aliases, simple}``: ``entry`` is the proposal, ``fields`` lists category, description and date with both values
    and a state (same, local_only, foreign_only, conflict), ``simple`` is true when nothing conflicts: aliases are always added together."""
    fields, result = [], {"name": foreign["name"]}
    for f in ("category", "description", "date"):
        l, g = (local.get(f) or "").strip(), (foreign.get(f) or "").strip()
        if fold(l) == fold(g):
            state, value = "same", g or l
        elif not l:
            state, value = "foreign_only", g
        elif not g:
            state, value = "local_only", l
        else:
            state, value = "conflict", g
        fields.append({"field": f, "local": l, "foreign": g, "state": state})
        result[f] = value
    aliases, seen = [], {fold(foreign["name"])}
    for a in [*foreign.get("aliases", []), local["name"], *local.get("aliases", [])]:
        if fold(a) and fold(a) not in seen:
            seen.add(fold(a))
            aliases.append(a)
    result["aliases"] = aliases[:REGISTRY_ALIASES]
    return {"entry": result, "fields": fields,
            "aliases": {"local": [local["name"], *local.get("aliases", [])], "foreign": [foreign["name"], *foreign.get("aliases", [])]},
            "simple": all(f["state"] != "conflict" for f in fields)}


# ---------------------------------------------------------------- JSON schema and prompt
def build_schema(themes):
    return {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "kind": {"type": "string", "enum": KINDS},
            "event_date": {"type": "string"},
            "date_uncertain": {"type": "boolean"},
            "confidence": {"type": "string", "enum": CONFIDENCE},
            "entities": {"type": "array", "items": {"type": "object", "properties": {
                "name": {"type": "string"}, "category": {"type": "string", "enum": CATEGORIES}}, "required": ["name", "category"]}},
            "themes": {"type": "array", "items": {"type": "string", "enum": themes}},
            "keywords": {"type": "array", "items": {"type": "string"}},
            "feeling": {"type": "object", "properties": {
                "label": {"type": "string", "enum": FEELING_LABELS}, "intensity": {"type": "integer", "enum": [1, 2, 3]}},
                "required": ["label", "intensity"]},
            "status": {"type": "string", "enum": STATUSES},
            "impact": {"type": "integer", "enum": [1, 2, 3]},
            "attribute": {"type": "string"},
            "value": {"type": "string"},
            "text": {"type": "string"},
        },
        "required": ["title", "kind", "event_date", "date_uncertain", "confidence", "entities", "themes", "keywords",
                     "feeling", "status", "impact", "attribute", "value", "text"],
    }


REGISTRY_NAME_MAX, REGISTRY_ALIAS_MAX, REGISTRY_ALIASES, REGISTRY_DESCRIPTION_MAX = 60, 60, 20, 200


def clean_registry_entry(raw):
    """Entry typed in the web app -> ``{name, category, aliases, description, date}``. Raises ValueError with a message for the user.

    ``date`` is a birth date (person) or a purchase date (object): ``YYYY``, ``YYYY-MM`` or ``YYYY-MM-DD``, or empty."""
    if not isinstance(raw, dict):
        raise ValueError("Invalid entry.")
    name = one_line(raw.get("name") if isinstance(raw.get("name"), str) else "")
    if not name:
        raise ValueError("The name is empty.")
    if len(name) > REGISTRY_NAME_MAX:
        raise ValueError(f"The name is too long ({REGISTRY_NAME_MAX} characters at most).")
    category = raw.get("category") if raw.get("category") in CATEGORIES else "object"
    aliases, seen = [], {fold(name)}
    for a in raw.get("aliases") if isinstance(raw.get("aliases"), list) else []:
        a = one_line(a) if isinstance(a, str) else ""
        if not a or fold(a) in seen:
            continue
        if len(a) > REGISTRY_ALIAS_MAX:
            raise ValueError(f"The alias \"{a[:20]}...\" is too long ({REGISTRY_ALIAS_MAX} characters at most).")
        seen.add(fold(a))
        aliases.append(a)
    if len(aliases) > REGISTRY_ALIASES:
        raise ValueError(f"Too many aliases ({REGISTRY_ALIASES} at most).")
    description = one_line(raw.get("description") if isinstance(raw.get("description"), str) else "")
    if len(description) > REGISTRY_DESCRIPTION_MAX:
        raise ValueError(f"The description is too long ({REGISTRY_DESCRIPTION_MAX} characters at most).")
    date = str(raw.get("date") or "").strip()
    if date and not parse_partial_date(date):
        raise ValueError("The date must look like 2024, 2024-05 or 2024-05-17.")
    shared = []
    for x in raw.get("shared_with") if isinstance(raw.get("shared_with"), list) else []:
        if isinstance(x, str) and re.fullmatch(r"[a-z][a-z0-9_-]{1,31}", x) and x not in shared:
            shared.append(x)
    return {"name": name, "category": category, "aliases": aliases, "description": description, "date": date,
            "shared_with": shared}


def registry_line(name, info):
    """One line of the registry shown to the model: names, then the description and the date when the user wrote them."""
    line = f"  - {name} ({info.get('category', 'object')}) : {', '.join(info.get('aliases', []))}"
    if info.get("description"):
        line += f" - {info['description']}"
    if info.get("date"):
        line += f" [{info['date']}]"
    return line


def build_prompt(themes, registry, written_on, themes_help=None):
    d = datetime.date.fromisoformat(written_on)
    kinds = "\n".join(f"  - {k} : {lang.KIND_HELP[k]}" for k in KINDS)
    th = "\n".join(f"  - {t}" + (f" : {themes_help[t]}" if themes_help and themes_help.get(t) else "") for t in themes)
    reg = "\n".join(registry_line(n, i) for n, i in registry.items()) or lang.EMPTY_REGISTRY
    return lang.EXTRACT_PROMPT.format(weekday=lang.DAYS[d.weekday()], written_on=written_on, kinds=kinds, themes=th, registry=reg)


# ---------------------------------------------------------------- validation
def parse_partial_date(s):
    """'2026-12-24' | '2026-12' | '2026' -> (year, month|None, day|None), or None."""
    m = re.fullmatch(r"(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?", str(s).strip())
    if not m:
        return None
    y, mo, d = int(m.group(1)), m.group(2), m.group(3)
    try:
        datetime.date(y, int(mo) if mo else 1, int(d) if d else 1)
    except ValueError:
        return None
    return y, (int(mo) if mo else None), (int(d) if d else None)


def theme_slug(t):
    """Normalised id of a custom theme ("Binge watching" -> "binge-watching"), or "" if it is not usable."""
    if not isinstance(t, str):
        return ""
    s = re.sub(r"[^a-z0-9]+", "-", fold(t)).strip("-")[:30].strip("-")
    return s if len(s) >= 2 else ""


def clean(data, text, written_on, themes, registry, custom_themes=False):
    """Validate the card produced by the model and fix what can be fixed. Always returns a valid card.

    With ``custom_themes`` (notes read from disk, cards edited by the user) themes outside the vocabulary are kept as
    normalised ids; the model itself is never allowed to invent one."""
    if not isinstance(data, dict):
        data = {}
    ft = fold(text)
    s_day = datetime.date.fromisoformat(written_on)

    kind = data.get("kind") if data.get("kind") in KINDS else "fact"

    date = one_line(data.get("event_date") or "")
    p = parse_partial_date(date)
    if not p or p[0] < s_day.year - 80:
        date = ""
    else:
        first = datetime.date(p[0], p[1] or 1, p[2] or 1)
        if (first - s_day).days > 800:
            date = ""
    uncertain = data.get("date_uncertain") is True
    if not date and kind in ("event", "observation"):
        date = written_on             # written on the spot: with no other hint, the event date is the writing date

    conf = data.get("confidence") if data.get("confidence") in CONFIDENCE else "sure"
    if kind == "to_verify":
        conf = "to_verify"
    elif uncertain and conf == "sure":
        conf = "uncertain"

    # entities: the registry first (detected by the code), then what the model adds if it really is in the text
    entities, seen = [], set()
    for e in registry_hits(text, registry):
        entities.append(e)
        seen.add(fold(e["name"]))
    for e in (data.get("entities") if isinstance(data.get("entities"), list) else []):
        if not isinstance(e, dict):
            continue
        name = one_line(e.get("name") or "")[:60]
        cat = e.get("category") if e.get("category") in CATEGORIES else "object"
        canon = None
        for n, info in registry.items():            # the model may have given an alias instead of the canonical name
            if fold(name) in {fold(n)} | {fold(a) for a in info.get("aliases", [])}:
                canon = n
        if canon:
            continue                                  # already covered by registry detection (or absent from the text)
        if name and fold(name) not in seen and has_phrase(ft, fold(name)):
            seen.add(fold(name))
            entities.append({"name": name, "category": cat})

    th = []
    for t in (data.get("themes") if isinstance(data.get("themes"), list) else []):
        if t not in themes and custom_themes:
            t = theme_slug(t)
        if t and (t in themes or custom_themes) and t not in th:
            th.append(t)
    keywords = []
    for k in (data.get("keywords") if isinstance(data.get("keywords"), list) else []):
        k = one_line(k)[:30] if isinstance(k, str) else ""
        if k and k not in keywords:
            keywords.append(k)

    r = data.get("feeling") if isinstance(data.get("feeling"), dict) else {}
    label = r.get("label") if r.get("label") in FEELING_LABELS else "neutral"
    intensity = r.get("intensity") if r.get("intensity") in (1, 2, 3) else 1

    status = data.get("status") if data.get("status") in STATUSES else "not_applicable"
    impact = data.get("impact") if data.get("impact") in (1, 2, 3) else 2

    title = one_line(data.get("title") or "").strip("\"«» ")[:100]
    if not title or not numbers(title) <= numbers(text):
        words = one_line(text).split(" ")[:8]
        title = " ".join(words).rstrip(".,;:!?…") or "Note"
    body = str(data.get("text") or "").strip()
    ratio = len(body) / max(len(text), 1)
    if not body or not numbers(body) <= numbers(text) or (len(text) > 40 and not 0.5 <= ratio <= 2.5):
        body = text.strip()

    attribute = one_line(data.get("attribute") or "")[:80] if kind == "measurement" else ""
    value = one_line(data.get("value") or "")[:60] if kind == "measurement" else ""

    return {"title": title, "kind": kind, "validity": VALIDITY[kind], "event_date": date, "date_uncertain": uncertain,
            "confidence": conf, "entities": entities[:12], "themes": th[:4], "keywords": keywords[:5],
            "feeling": {"label": label, "intensity": intensity}, "status": status, "impact": impact,
            "attribute": attribute, "value": value, "text": body}
