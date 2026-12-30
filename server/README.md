# secondbrain server

The Python server behind secondbrain. It stores notes as markdown files, computes the links between them, answers questions and asks a local model ([Ollama](https://ollama.com), CPU is enough) to fill the card of a new note. It exposes a small HTTP API; the interface is the React app in [`../web`](../web).

Notes are the source of truth: cards and links are recomputed from the files. The model never decides links or lists: it fills a card, and the code counts and links.

Python standard library only, no dependency.

## Try it locally (fictional notes only)

```bash
python3 test_graph.py
python3 test_graph_server.py
python3 make_demo_vault.py --out ./demo_vault
export BRAIN_TOKEN=$(openssl rand -hex 24)        # 20 characters minimum
python3 graph_server.py --vault ./demo_vault --ollama-url http://localhost:11434
```

With the web app: build it (`pnpm build` in `../web`) and add `--web ../web/apps/web/dist`, or run `pnpm dev` in `../web` (it forwards `/api` to this server). Without `--web`, `/` only returns a JSON hint.

Do not put real notes on a machine you do not control (a work laptop, for example): real notes stay on your own server.

## Configuration

| Variable | Role |
|---|---|
| `BRAIN_TOKEN` | access token (required, 20 characters minimum) |
| `BRAIN_VAULT` | vault folder (contains `notes/`) |
| `BRAIN_OLLAMA`, `BRAIN_MODEL` | Ollama address (default `http://localhost:11434`) and chat model (`gemma4:e4b`) |
| `BRAIN_LABEL` | name of the vault shown in the app (`personal`) |
| `BRAIN_PLANNER` | `rules` (default, instant) or `hybrid` (better, +10 s per question) |
| `BRAIN_MIN_LINK_SCORE` | links scoring less than this many points are dropped (default `2`: a lone common word or a theme half the notes share is not enough); `0` keeps every pair that has something in common, see [docs/LINKS.md](../docs/LINKS.md) |
| `BRAIN_EMBED_MODEL` | Ollama embedding model for the "similar meaning" links (`bge-m3`); empty turns them off |
| `BRAIN_SEMANTIC_MIN` | minimum cosine similarity for such a link (`0.62`): calibrate it with `graph_eval.py --embed` |
| `BRAIN_WEB` | folder of a compiled web app to serve |
| `BRAIN_HOST`, `BRAIN_PORT` | `127.0.0.1` and `8099` (the container uses `0.0.0.0`) |

See [`.env.example`](.env.example). The token goes in an environment variable only, never in a file of the repository.

## The vault

- Each note is written as `<vault>/notes/YYYYMMDD-HHMMSS.md`: the card in the front matter, your text below.
- `registry.json` (optional, in the vault) lists the people and things you mention, with their aliases ("my daughter", ...). Copy [`registry.example.json`](registry.example.json). Without it, search cannot filter by person. The `registry.json` of this folder is a fictional demo. You do not have to edit the file by hand: the **People and things** page of the web app reads and writes it (name, category, aliases, short description, date). Adding an alias shows first which notes it would link; renaming an entry rewrites the name in every note and keeps the old name as an alias.
- `themes.json` (optional, in the vault) replaces the list of themes.
- Put the vault on its own storage (a ZFS dataset, for example) with daily snapshots.

## Accounts and sharing

With only `BRAIN_TOKEN`, the server has one vault. To give each person their own vault and let them share notes and registry entries
(read-only) with each other, create accounts with `accounts.py`: see [docs/ACCOUNTS.md](../docs/ACCOUNTS.md). The sign-in and session
routes are `POST /api/login`, `GET /api/auth-mode` (no token needed) and `GET /api/session`.

## Themes

The model only picks from the themes of `themes.json` (24 by default). In the "Add" form you can also type **your own theme** ("Binge watching" is saved as `binge-watching`, 4 themes per note at most): it is kept on the note, offered in the form from then on, and used for links and search words. In the note panel, click a theme or a person to highlight in the network every note that shares it.

## Links

Two notes are linked as soon as they have enough in common (a person or thing, a theme, a similar meaning, an update: at least 2 points): there is no limit per note. Every piece of evidence earns points, the sum is the **score**, and the score gives the **tier** (`weak`, `medium`, `strong`, `extreme`) drawn as the line thickness. The full points table, the tier thresholds and how they were calibrated are in [docs/LINKS.md](../docs/LINKS.md).

"Similar meaning" links come from `bge-m3` embeddings of every note (title and text): they are computed in the background at startup, cached in `<vault>/.embeddings.json` (one entry per note, recomputed when its text changes), and the search never walks through them. If Ollama or the model is missing, the app keeps working with the other links and the legend says so.

## Migrating an older vault

Versions before the English rename wrote notes with French keys (`saisie:`, `fiche:`, `titre`, ...). Convert such a vault into a new folder; the source is never modified:

```bash
python3 migrate_vault.py --src /path/to/old_vault --out /path/to/new_vault
```

Notes keep their file names and text; `registry.json` is converted too. A custom `themes.json` must be edited by hand (theme ids are English now). Start the server on the new folder, check it, then swap the folders.

## API

All routes except `/healthz` need `Authorization: Bearer <token>`.

| Call | Role |
|---|---|
| `GET /healthz` | liveness check |
| `GET /api/graph` | notes, links, and the lists of values used by the forms |
| `GET /api/note?id=` | one note and its neighbours |
| `POST /api/search` | question → notes found + how the question was understood |
| `POST /api/preview` | the model fills the card of a new note (10 to 20 s) |
| `POST /api/links` | links the note would get, without writing anything (`id`: when editing, ignores the note itself) |
| `POST /api/save` | saves the note with the card you checked |
| `POST /api/quick` | quick add: saves the text at once with a basic card (`review: "analysing"`); a background worker asks the model for the real card, then the note is `review: "check"` (or `"failed"` if the model did not answer) until `/api/update` confirms it. Notes still waiting after a restart are analysed again. `GET /api/graph` and `/api/note` expose `review` |
| `POST /api/update` | rewrites a note (`id`, `text`, `card`): same id, same writing date, links and vectors recomputed |
| `POST /api/delete` | deletes a note (`id`): the file moves to `<vault>/trash/`, nothing is erased; put it back in `notes/` to restore it |
| `GET /api/registry` | the registry with the number of notes of each entry, and the names found in notes but not registered |
| `POST /api/registry/preview` | `entry`, `previous`: the notes the change would link or unlink, without writing anything |
| `POST /api/registry/save` | `entry`, `previous` (the old name, for a rename), `owner` (for an entry another account shares with you: it is saved in their registry): adds or edits an entry and returns the new list |
| `POST /api/registry/merge` | `local`, `owner`, `foreign`, `action` (`same` with the chosen `entry`, or `separate`): settles one of your entries and a shared one that match. `GET /api/registry` lists the pending ones under `reviews` |
| `POST /api/registry/delete` | `name`: removes an entry (only its owner can delete a shared one); the notes keep the name as a plain entity |
| `GET /api/auth-mode` | `{accounts}`: does this server have accounts? (no token needed) |
| `POST /api/login` | `username`, `password` → a session token (30 days) |
| `GET /api/session` | the signed-in account and the other accounts you can share with |

A note that looks like a secret (password, key...) is refused unless the user forces it.

## Language

Code, comments, API field names and UI strings are English. Everything that depends on the language of your **notes** lives in one place, [`lang_fr.py`](lang_fr.py): stop words, date and keyword patterns, the extraction and planning prompts. The models were measured with these French prompts. To write notes in another language, add a `lang_xx.py` with the same names and switch the import in `schema.py` and `graph_brain.py`, then re-measure with the evaluation scripts below.

## Evaluation

Two measurements, kept separate to know where errors come from:

1. **Extraction**: the model reads a note and fills a card.
2. **Network**: from the cards, the code links notes and finds notes for a question.

```bash
python3 graph_eval.py --fields oracle                                  # ceiling: perfect extraction
python3 extract_eval.py --label e4b                                    # the model on the 85 notes (15 to 30 min)
python3 graph_eval.py --fields results/extract_e4b.jsonl --label e4b   # network with the model's cards
```

Variants: `--planner hybrid`, `--planner llm`, `--embed bge-m3`. `extract_eval.py --dry-run` prints the prompt without calling anything; `--limit 10` runs a quick trial.

The corpus (`notes.jsonl`, `questions_graph.jsonl`, `links_cross.json`) is fictional and is regenerated by `build_notes.py`.

Reference results (previous French-keyed version, `gemma4:e4b`): date 75 %, kind 81 %, themes F1 84 %, status 81 %; 25 of 33 questions (76 %) with the model's cards, 30 of 33 (91 %) with perfect extraction. The keys and prompts changed in the English version: measure again on your own machine.

## Limits

- No edit or delete from the app yet (delete the `.md` file and restart the container; snapshots keep the old version).
- No written answer with citations: the server returns the relevant notes and their links.
- The tone (feeling) is stored but not used for search.
- Tests use a fake Ollama: the real Ollama path is not covered.
