import { ApiError } from "../errors";
import graphData from "../mock-data/graph.json";
import notesData from "../mock-data/notes.json";
import registryData from "../mock-data/registry.json";
import type { Card, LinkCandidate } from "../types/compose";
import type { RawGraph, RawLink, RawNode, ReviewState } from "../types/graph";
import type { RawNote } from "../types/note";
import type { RegistryEntry, RegistryList, RegistrySaveRequest } from "../types/registry";
import type { SearchHit } from "../types/search";
import type { BrainApi } from "./contract";
import { tokenStore, unauthorized } from "./token";

/** Token accepted by the demo. */
export const MOCK_TOKEN = "demo";

const wait = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const fold = (s: string) =>
  s
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
// French stop words: the demo notes are written in French.
const STOP = new Set([
  "le",
  "la",
  "les",
  "un",
  "une",
  "des",
  "de",
  "du",
  "et",
  "en",
  "a",
  "au",
  "aux",
  "ce",
  "ces",
  "mon",
  "ma",
  "mes",
  "que",
  "qui",
  "pour",
  "pas",
  "dans",
  "sur",
  "est",
  "ai",
  "j",
  "l",
  "d",
  "il",
  "elle",
]);

// Working copy: "Add" in demo mode changes memory, never files.
let graph = structuredClone(graphData) as unknown as RawGraph;
let notes = structuredClone(notesData) as unknown as Record<string, RawNote>;
let registry = structuredClone(registryData) as unknown as RegistryList;

const words = (s: string) =>
  fold(s)
    .split(/[^a-z0-9]+/)
    .filter((w) => w.length > 2 && !STOP.has(w));

function search(q: string): { plan: string; results: SearchHit[]; message?: string } {
  const qw = new Set(words(q));
  const hits: SearchHit[] = [];
  for (const n of graph.nodes) {
    const note = notes[n.id];
    if (!note) continue;
    const text = new Set(
      words(`${note.title} ${note.text} ${note.themes.join(" ")} ${note.entities.map((e) => e.name).join(" ")}`),
    );
    let score = 0;
    qw.forEach((w) => text.has(w) && (score += 1));
    if (score > 0) hits.push({ id: n.id, title: n.title, score: score / Math.max(qw.size, 1), why: "question words" });
  }
  hits.sort((a, b) => b.score - a.score);
  const results = hits.slice(0, 12);
  return {
    plan: "the words of your question (simplified demo search)",
    results,
    message: results.length ? undefined : "Nothing in your notes about that.",
  };
}

/** Themes whose help text shares a word (first five letters) with the note. Demo only: the real server asks the model. */
function guessThemes(folded: string): string[] {
  return graph.vocab.themes
    .filter((t) =>
      fold(t.help)
        .split(/[^a-z]+/)
        .filter((w) => w.length >= 5)
        .some((w) => folded.includes(w.slice(0, 5))),
    )
    .map((t) => t.id)
    .slice(0, 4);
}

/** Plausible card, without a model: title, entities already known to the network, themes from their help text. */
function guessCard(text: string, writtenOn: string): Card {
  const known = new Map<string, string>();
  Object.values(notes).forEach((n) => n.entities.forEach((e) => known.set(e.name, e.category)));
  const folded = fold(text);
  const entities = [...known]
    .filter(([name]) => folded.includes(fold(name)))
    .map(([name, category]) => ({ name, category }));
  const first = text.trim().split(/[.!?\n]/)[0] ?? text;
  return {
    title: first.length > 80 ? `${first.slice(0, 79)}…` : first,
    kind: "observation",
    event_date: writtenOn,
    date_uncertain: false,
    confidence: "sure",
    entities,
    themes: guessThemes(folded),
    keywords: [],
    feeling: { label: "neutral", intensity: 1 },
    status: "open",
  };
}

function linksFor(card: Card): LinkCandidate[] {
  const mine = new Set(card.entities.map((e) => e.name));
  const myThemes = new Set(card.themes);
  const out: LinkCandidate[] = [];
  for (const n of Object.values(notes)) {
    const sharedE = n.entities.filter((e) => mine.has(e.name)).map((e) => e.name);
    const sharedT = n.themes.filter((t) => myThemes.has(t));
    if (!sharedE.length && !sharedT.length) continue;
    const why = [
      ...(sharedE.length ? [`shared entity: ${sharedE.join(", ")}`] : []),
      ...(sharedT.length ? [`shared theme: ${sharedT.join(", ")}`] : []),
    ];
    // a rough version of the server's points (docs/LINKS.md): about 4 per shared thing, 2 per shared theme
    const score = Math.round((4 * sharedE.length + 2 * sharedT.length) * 10) / 10;
    out.push({
      id: n.id,
      title: n.title,
      weight: Math.min(1, score / 10),
      why,
      quality: sharedE.length ? "fact" : "theme",
      tier: score >= 9 ? "extreme" : score >= 6 ? "strong" : score >= 3.5 ? "medium" : "weak",
      score,
      points: {
        ...(sharedE.length ? { entity: 4 * sharedE.length } : {}),
        ...(sharedT.length ? { theme: 2 * sharedT.length } : {}),
      },
    });
  }
  return out.sort((a, b) => b.score - a.score).slice(0, 6);
}

/** Writes a note into the working copy (a new one, or a new version of `id`) and links it. */
function put(id: string, text: string, date: string, card: Card, review: ReviewState = "") {
  const links = linksFor(card).filter((l) => l.id !== id);
  const node: RawNode = {
    id,
    title: card.title,
    written_on: date,
    date: card.event_date || date,
    kind: card.kind,
    themes: card.themes,
    entities: card.entities.map((e) => e.name),
    status: card.status,
    degree: links.length,
    tone: card.feeling.label,
    owner: null,
    owner_name: null,
    shared_with: [],
    review,
  };
  const newLinks: RawLink[] = links.map((l) => ({
    source: id,
    target: l.id,
    weight: l.weight,
    why: l.why,
    types: [],
    quality: l.quality,
    tier: l.tier,
    score: l.score,
    points: l.points,
  }));
  const known = new Set(graph.vocab.themes.map((t) => t.id));
  const custom = card.themes.filter((t) => !known.has(t)).map((tid) => ({ id: tid, help: "" }));
  graph = {
    ...graph,
    nodes: [...graph.nodes, node],
    links: [...graph.links, ...newLinks],
    vocab: { ...graph.vocab, themes: [...graph.vocab.themes, ...custom] },
  };
  for (const l of links) {
    const n = graph.nodes.find((x) => x.id === l.id);
    if (n) n.degree += 1;
  }
  notes = {
    ...notes,
    [id]: {
      id,
      title: card.title,
      written_on: date,
      text,
      kind: card.kind,
      event_date: card.event_date,
      date_uncertain: card.date_uncertain,
      confidence: card.confidence,
      entities: card.entities,
      themes: card.themes,
      keywords: card.keywords,
      feeling: card.feeling,
      status: card.status,
      neighbors: links.map((l) => ({
        id: l.id,
        title: l.title,
        weight: l.weight,
        why: l.why,
        quality: l.quality,
        tier: l.tier,
        score: l.score,
        points: l.points,
      })),
      owner: null,
      owner_name: null,
      shared_with: [],
      review,
    },
  };
}

/** Takes a note out of the working copy: its node, its links, and the mentions in the other notes. */
function drop(id: string) {
  const touched = new Set(
    graph.links.filter((l) => l.source === id || l.target === id).map((l) => (l.source === id ? l.target : l.source)),
  );
  graph = {
    ...graph,
    nodes: graph.nodes
      .filter((n) => n.id !== id)
      .map((n) => (touched.has(n.id) ? { ...n, degree: Math.max(0, n.degree - 1) } : n)),
    links: graph.links.filter((l) => l.source !== id && l.target !== id),
  };
  notes = Object.fromEntries(
    Object.entries(notes)
      .filter(([k]) => k !== id)
      .map(([k, n]) => [k, touched.has(k) ? { ...n, neighbors: n.neighbors.filter((x) => x.id !== id) } : n]),
  );
}

// ---------------------------------------------------------------- registry (the real server does the same with the files)
const mentions = (text: string, phrase: string) =>
  phrase.trim() !== "" && new RegExp(`(^|[^a-z0-9])${fold(phrase).replace(/[^a-z0-9 ]/g, " ")}([^a-z0-9]|$)`).test(fold(text));

/** Entities of the notes, counted: the registry list is always derived from them. */
function refreshRegistry() {
  const count = new Map<string, { category: string; notes: number }>();
  for (const n of Object.values(notes)) {
    for (const e of n.entities) {
      const cur = count.get(e.name) ?? { category: e.category, notes: 0 };
      cur.notes += 1;
      count.set(e.name, cur);
    }
  }
  registry = {
    ...registry,
    entries: registry.entries.map((e) => ({ ...e, notes: count.get(e.name)?.notes ?? 0 })),
    unregistered: [...count]
      .filter(([name]) => !registry.entries.some((e) => e.name === name || e.aliases.includes(name)))
      .map(([name, v]) => ({ name, category: v.category, notes: v.notes }))
      .sort((a, b) => b.notes - a.notes || a.name.localeCompare(b.name)),
  };
}

function checkEntry({ entry, previous }: RegistrySaveRequest) {
  const name = entry.name.trim();
  if (!name) throw new ApiError(400, "The name is empty.");
  if (entry.date && !/^\d{4}(-\d{2}(-\d{2})?)?$/.test(entry.date.trim())) {
    throw new ApiError(400, "The date must look like 2024, 2024-05 or 2024-05-17.");
  }
  if (previous !== undefined && !registry.entries.some((e) => e.name === previous)) {
    throw new ApiError(409, "This entry does not exist any more.");
  }
  const other = registry.entries.find((e) => e.name !== previous && fold(e.name) === fold(name));
  if (other) throw new ApiError(409, `"${other.name}" is already in the registry: edit it instead of adding it again.`);
  const aliases = entry.aliases.map((a) => a.trim()).filter((a, i, all) => a && fold(a) !== fold(name) && all.indexOf(a) === i);
  if (previous && previous !== name && !aliases.some((a) => fold(a) === fold(previous))) aliases.unshift(previous);
  return { ...entry, name, aliases };
}

/** Notes that name the entry (or one of its aliases) in their text without carrying it yet. */
function gainedNotes(name: string, aliases: string[], carried: string) {
  return Object.values(notes).filter(
    (n) => !n.entities.some((e) => e.name === carried) && [name, ...aliases].some((w) => mentions(n.text, w)),
  );
}

function requireToken() {
  if (tokenStore.get() !== MOCK_TOKEN) {
    const message = "Missing or wrong token.";
    unauthorized.emit(message);
    throw new ApiError(401, message);
  }
}

export const mockApi: BrainApi = {
  auth: {
    hasToken: () => tokenStore.get() !== "",
    async mode() {
      return { accounts: false }; // the demo has the access token only
    },
    async signIn() {
      throw new ApiError(400, "The demo has no accounts: use the access token.");
    },
    async session() {
      requireToken();
      return { accounts: false, user: null, others: [] };
    },
    async login(token) {
      await wait(300);
      if (token !== MOCK_TOKEN) throw new ApiError(401, `Wrong token (demo mode: use "${MOCK_TOKEN}").`);
      tokenStore.set(token);
    },
    logout: () => tokenStore.clear(),
    onUnauthorized: (handler) => unauthorized.subscribe(handler),
  },
  graph: {
    async get() {
      requireToken();
      await wait(250);
      return structuredClone(graph);
    },
  },
  search: {
    async query(q) {
      requireToken();
      await wait(400);
      return search(q);
    },
  },
  notes: {
    async get(id) {
      requireToken();
      await wait(120);
      const n = notes[id];
      if (!n) throw new ApiError(404, "Note not found.");
      return structuredClone(n);
    },
    async preview({ text, date, id }) {
      requireToken();
      await wait(1500); // the real model takes 10 to 20 seconds
      const writtenOn = date ?? graph.today;
      const card = guessCard(text, writtenOn);
      return { card, links: linksFor(card).filter((l) => l.id !== id), warning: "", written_on: writtenOn };
    },
    async links({ card, id }) {
      requireToken();
      await wait(150);
      return { links: linksFor(card).filter((l) => l.id !== id) };
    },
    async save({ text, date, card }) {
      requireToken();
      await wait(300);
      const id = `demo-${Date.now()}`;
      put(id, text, date, card);
      return { id };
    },
    async quick({ text, date }) {
      requireToken();
      await wait(200);
      const id = `demo-${Date.now()}`;
      put(id, text, date ?? graph.today, guessCard(text, date ?? graph.today), "check"); // the demo fills the card at once
      return { id };
    },
    async update({ id, text, card }) {
      requireToken();
      await wait(300);
      const old = notes[id];
      if (!old) throw new ApiError(404, "Note not found.");
      drop(id);
      put(id, text, old.written_on, card); // the writing date never changes
      return { id };
    },
    async remove(id) {
      requireToken();
      await wait(200);
      if (!notes[id]) throw new ApiError(404, "Note not found.");
      drop(id);
    },
  },
  registry: {
    async list() {
      requireToken();
      await wait(120);
      refreshRegistry(); // notes may have been added or edited since
      return structuredClone(registry);
    },
    async preview(req) {
      requireToken();
      await wait(150);
      const e = checkEntry(req);
      const gained = gainedNotes(e.name, e.aliases, req.previous ?? e.name).map((n) => ({ id: n.id, title: n.title }));
      return { gained, lost: [] };
    },
    async save(req) {
      requireToken();
      await wait(250);
      const e = checkEntry(req);
      const carried = req.previous ?? e.name;
      const gained = gainedNotes(e.name, e.aliases, carried);
      const entry: RegistryEntry = { ...e, owner: null, review: false, merged_from: [], notes: 0 };
      const at = registry.entries.findIndex((x) => x.name === req.previous);
      registry = {
        ...registry,
        entries: at >= 0 ? registry.entries.map((x, i) => (i === at ? entry : x)) : [...registry.entries, entry],
      };
      const rename = (names: string[]) => [...new Set(names.map((n) => (n === req.previous ? e.name : n)))];
      for (const n of Object.values(notes)) {
        n.entities = n.entities.map((x) => (x.name === req.previous ? { ...x, name: e.name } : x));
        if (gained.includes(n)) n.entities.push({ name: e.name, category: e.category });
      }
      graph = {
        ...graph,
        nodes: graph.nodes.map((n) => ({
          ...n,
          entities: gained.some((g) => g.id === n.id) ? [...rename(n.entities), e.name] : rename(n.entities),
        })),
      };
      refreshRegistry();
      return structuredClone(registry);
    },
    async merge() {
      requireToken();
      await wait(200);
      return structuredClone(registry); // the demo has one account: nothing to merge
    },
    async remove(name) {
      requireToken();
      await wait(200);
      if (!registry.entries.some((e) => e.name === name)) throw new ApiError(409, "This entry does not exist any more.");
      registry = { ...registry, entries: registry.entries.filter((e) => e.name !== name) };
      refreshRegistry();
      return structuredClone(registry);
    },
  },
};
