/** Raw shapes returned by the server (server/graph_server.py). No logic here: just the contract. */

export type Status = "open" | "in_progress" | "resolved" | "not_applicable";
export type Confidence = "sure" | "uncertain" | "to_verify";

export interface RawNode {
  id: string;
  title: string;
  /** Writing date (YYYY-MM-DD). */
  written_on: string;
  /** Event date when known, otherwise the writing date. May be partial (YYYY, YYYY-MM). */
  date: string;
  kind: string;
  themes: string[];
  /** Names of the people and things of the note. */
  entities: string[];
  status: Status;
  /** Number of links: drives the size of the dot. */
  degree: number;
  /** Feeling label of the note. */
  tone: string;
  /** Account id of the owner when another account shared the note with you (read-only). Null: it is yours. */
  owner: string | null;
  owner_name: string | null;
  /** Account ids you share this note with (your notes only). */
  shared_with: string[];
  /** A note saved quickly: "analysing" (the model is filling its card), "check" (filled, not confirmed yet), "failed" (the model did not answer). "" once confirmed. */
  review: ReviewState;
}

export type ReviewState = "" | "analysing" | "check" | "failed";

/**
 * How much a link can be trusted, from the evidence behind it:
 * - fact: a person or thing in common, or a newer measurement that updates an older one (written in the cards);
 * - theme: only a theme in common (or a theme confirmed by similar meaning);
 * - meaning: only the AI found the two texts similar: the least certain.
 */
export type LinkQuality = "fact" | "theme" | "meaning";

/** Strength of a link, from the points it earned (see docs/LINKS.md). */
export type LinkTier = "weak" | "medium" | "strong" | "extreme";

export interface RawLink {
  source: string;
  target: string;
  /** 0 to 1: strength of the link. */
  weight: number;
  /** Reasons for the link, already written by the server ("shared entity: Noé"). */
  why: string[];
  types: string[];
  quality: LinkQuality;
  tier: LinkTier;
  /** Sum of the points. */
  score: number;
  /** Points per rule (entity, theme, semantic, replaces, time). */
  points: Record<string, number>;
}

export interface KindOption {
  id: string;
  label: string;
}

export interface ThemeOption {
  /** Theme id. Themes typed by the user are normalised ("Binge watching" → "binge-watching") and have no help text. */
  id: string;
  /** What the theme covers, as told to the model (in the language of the notes). */
  help: string;
}

/** Lists of allowed values, so that forms can be built without copying them into the app. */
export interface Vocab {
  themes: ThemeOption[];
  kinds: KindOption[];
  statuses: Status[];
  confidences: Confidence[];
  categories: string[];
  feelings: string[];
}

export interface RawGraph {
  label: string;
  nodes: RawNode[];
  links: RawLink[];
  vocab: Vocab;
  /** Note files the server could not read and ignored. */
  errors: string[];
  /** Today's date on the server (YYYY-MM-DD). */
  today: string;
  /** Progress of the "similar meaning" links (embeddings), when the server computes them. */
  embeddings?: { enabled: boolean; done: number; total: number; error: string };
}
