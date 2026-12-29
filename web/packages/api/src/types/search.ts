export interface SearchHit {
  id: string;
  title: string;
  score: number;
  /** Why this note comes up ("theme and entity", "question words"...). */
  why: string;
}

export interface SearchResponse {
  /** How the question was understood, in one sentence ("theme sleep, Noé, since ..."). */
  plan: string;
  results: SearchHit[];
  /** Message to show when there is no result. */
  message?: string;
  warning?: string;
}
