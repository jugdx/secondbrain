import type { Confidence, LinkQuality, LinkTier, Status } from "./graph";
import type { Entity, Feeling } from "./note";

/** The card of a note, as the model fills it and as the user corrects it. */
export interface Card {
  title: string;
  kind: string;
  event_date: string;
  date_uncertain: boolean;
  confidence: Confidence;
  entities: Entity[];
  themes: string[];
  keywords: string[];
  feeling: Feeling;
  status: Status;
  impact?: string;
  attribute?: string;
  value?: string;
  /** Account ids the note is shared with (read-only for them). Omitted: unchanged when editing, nobody when adding. */
  shared_with?: string[];
}

export interface LinkCandidate {
  id: string;
  title: string;
  weight: number;
  why: string[];
  quality: LinkQuality;
  tier: LinkTier;
  score: number;
  points: Record<string, number>;
}

export interface PreviewRequest {
  text: string;
  /** Writing date (YYYY-MM-DD). */
  date?: string;
  /** Save despite the "secret detected" warning. */
  force?: boolean;
  /** Editing a saved note: it must not be linked to its own old version. */
  id?: string;
}

export interface PreviewResponse {
  card: Card;
  links: LinkCandidate[];
  /** Set when the model did not answer: the card must then be filled in by hand. */
  warning: string;
  written_on: string;
}

export interface LinksRequest {
  text: string;
  date: string;
  card: Card;
  /** Editing a saved note: it must not be linked to its own old version. */
  id?: string;
}

export interface LinksResponse {
  links: LinkCandidate[];
}

export interface SaveRequest {
  text: string;
  date: string;
  card: Card;
  force?: boolean;
}

/** Quick add: the text is saved at once, the model fills the card afterwards. */
export interface QuickRequest {
  text: string;
  date?: string;
  force?: boolean;
}

export interface SaveResponse {
  id: string;
}

export interface UpdateRequest {
  id: string;
  text: string;
  card: Card;
  force?: boolean;
}

export interface UpdateResponse {
  id: string;
}
