# How links are scored

A link exists between two notes as soon as they have **enough in common: at least 2 points** (a lone theme that half the
notes share is not enough, and words are never compared). Nothing is dropped for being too many. Each piece of evidence earns **points**; the sum is the link's **score**; the score decides its **tier**
(its strength in the app). Everything lives in one table at the top of `server/graph_brain.py` (`POINTS`, `TIERS`).

## 1. What counts as "something in common"

| Rule | What is shared | Points for each item | Cap per pair |
|---|---|---|---|
| `entity` | a person or a thing (Noé, the Raspberry, the Renault Scénic) | 1.5 + 4.5 × rarity | 9 |
| `theme` | a theme (`sleep`, `health`...) | 1 + 2 × rarity | 4 |
| `replaces` | a newer measurement of the same attribute (weight, price...) | 6 | 6 |
| `semantic` | the AI found the two texts alike (embeddings, cosine from `BRAIN_SEMANTIC_MIN`) | 1 + 3 × (cos − min) / (1 − min) | 4 |
| `time` | written within 7 days of each other, only when the pair already has 2+ other points | 1.5 × (1 − days / 8) | 1.5 |

Dates alone never create a link. Two notes with nothing else in common stay unlinked.

**Minimum score: 2 points** (`MIN_LINK_SCORE`). Below that the only evidence is a very common theme,
which links notes that have nothing to do with each other. On the test corpus, dropping those 66 links loses no expected pair.

**Rarity** is 1 for something only two notes have and 0 for something every note has:
`rarity = ln(N / df) / ln(N / 2)`, where `df` is the number of notes that have it. A rare shared person says more than a
shared person who is in a third of the notes. Values for a vault of 85 notes:

| Notes that have it | rarity | entity | theme |
|---|---|---|---|
| 2 | 1.00 | 6.0 | 3.0 |
| 4 | 0.82 | 5.2 | 2.6 |
| 8 | 0.63 | 4.3 | 2.3 |
| 17 | 0.43 | 3.4 | 1.9 |
| 40 | 0.20 | 2.4 | 1.4 |

**Words are never evidence.** Two notes that use the same word (even a rare one) are not linked for that: the same
things said in other words are found by the **meaning** (`semantic`, embeddings with `bge-m3`), not by counting words. Without
the embeddings (model down, or `BRAIN_EMBED_MODEL` empty) only people, things, themes and updates link notes.

## 2. Tiers

| Tier | Score | Meaning | Typical link |
|---|---|---|---|
| `weak` | 2 to 3.5 | one thing in common, and not a strong one | a single theme; an AI guess alone (medium when the two texts are almost identical) |
| `medium` | 3.5 to 6 | one solid thing, or several light ones | a person who is in many notes; two themes |
| `strong` | 6 to 9 | a person and a theme together, or a rare person | Noé + `children` + `sleep`; a rare person + a theme |
| `extreme` | 9 and above | several independent kinds of evidence | the same rare thing + the same themes |

The tiers are calibrated on the 85-note test corpus (`python3 graph_eval.py`), against the pairs of notes that belong to the
same thread. The stronger the tier, the more often its links are real:

| Tier | Links | Same thread |
|---|---|---|
| weak | 231 | 36 % |
| medium | 139 | 24 % |
| strong | 85 | 75 % |
| extreme | 10 | 80 % |

All 465 links together find 92 % of the expected pairs. This corpus is measured **without** the embeddings: with the AI meaning on, notes that say the same thing in other words are linked by the meaning, so expect the medium tier to look better on real notes. Calibrate the points again on your own notes once you have 10 to 20 of them. "Same thread" is a strict ruler (a link between two notes of
different threads can still be useful), so use it to compare settings, not as a verdict. Re-run `graph_eval.py` after
changing the table.

## 3. What each part of the app does with it

- **Line thickness and opacity** follow the tier. The legend (which can be folded) hides or shows a tier.
- Hovering a link tells its tier, its score and the points per rule.
- The details of a note list its links from the highest score, each with its tier, its score and the points per rule.
- The search follows links from the `medium` tier up (`SEARCH_MIN_TIER`), so that a weak link does not pull unrelated notes
  into an answer.

## 4. Tuning

Change a number in `POINTS` or `TIERS`, then `python3 graph_eval.py` (links) and `python3 test_graph.py`. `--min-link-score`
(`BRAIN_MIN_LINK_SCORE`) sets the minimum score: raise it if the graph is too dense, set it to 0 to keep every pair with
something in common.
