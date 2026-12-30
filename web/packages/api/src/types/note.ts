import type { Confidence, LinkQuality, LinkTier, ReviewState, Status } from "./graph";

export interface Entity {
  name: string;
  category: string;
}

export interface Feeling {
  label: string;
  intensity: number;
}

export interface RawNeighbor {
  id: string;
  title: string;
  weight: number;
  why: string[];
  types?: string[];
  quality: LinkQuality;
  tier: LinkTier;
  score: number;
  points: Record<string, number>;
}

export interface RawNote {
  id: string;
  title: string;
  written_on: string;
  text: string;
  kind: string;
  event_date: string;
  date_uncertain: boolean;
  confidence: Confidence;
  entities: Entity[];
  themes: string[];
  keywords: string[];
  feeling: Feeling;
  status: Status;
  attribute?: string;
  value?: string;
  neighbors: RawNeighbor[];
  /** Account id of the owner when another account shared the note with you (read-only). Null: it is yours. */
  owner: string | null;
  owner_name: string | null;
  /** Account ids you share this note with (your notes only). */
  shared_with: string[];
  review: ReviewState;
}
