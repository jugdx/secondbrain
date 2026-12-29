/** Labels shown for the identifiers sent by the server. An unknown identifier is shown as it is. */

const THEME: Record<string, string> = {
  homelab: "homelab and AI",
};

export const themeLabel = (id: string) => THEME[id] ?? id;

/** Status of a note, at the end of a sentence ("..., still open"). Empty: nothing to say. */
export const STATUS_META: Record<string, string> = {
  open: "still open",
  in_progress: "in progress",
  resolved: "settled",
  not_applicable: "",
};
/** Status in a form menu. */
export const STATUS_OPTION: Record<string, string> = {
  open: "Still open",
  in_progress: "In progress",
  resolved: "Settled",
  not_applicable: "Nothing to follow up",
};
export const CONFIDENCE: Record<string, string> = { sure: "sure", uncertain: "uncertain", to_verify: "to verify" };
export const FEELING: Record<string, string> = {
  neutral: "neutral",
  joyful: "joyful",
  enthusiastic: "enthusiastic",
  proud: "proud",
  serene: "serene",
  worried: "worried",
  anxious: "anxious",
  frustrated: "frustrated",
  undecided: "undecided",
  ambitious: "ambitious",
  tired: "tired",
  annoyed: "annoyed",
};
export const CATEGORY: Record<string, string> = {
  person: "person",
  place: "place",
  object: "object",
  brand: "brand",
  organization: "organization",
  work: "work",
  project: "project",
};

/** Why a note comes up in a search. */
const SEARCH_WHY: Record<string, string> = {
  "theme and entity": "Same theme, same person",
  "question words": "Contains the words of your question",
  "most recent value": "Most recent value",
  "similar meaning": "Similar meaning to your question",
  "exact filter": "Matches your filters",
  "to verify": "Marked to verify",
};
export const searchWhyLabel = (why: string) => SEARCH_WHY[why] ?? why;
