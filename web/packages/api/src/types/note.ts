import type { Confidence, LinkQuality, LinkTier, Status } from "./graph";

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
}
