/** An entry of the registry: a person or a thing the notes mention, with the other ways to name it. */
export interface RegistryEntry {
  name: string;
  category: string;
  /** Other ways to write the name in a note ("my son"). The code recognises them, the model does not have to. */
  aliases: string[];
  /** One short line given to the model to fill the cards better ("my son, 5 years old"). */
  description: string;
  /** Birth date (person) or date of purchase (object): YYYY, YYYY-MM or YYYY-MM-DD. Empty: unknown. */
  date: string;
  /** Account ids this entry is shared with. They can edit it too, but only you decide who sees it. */
  shared_with: string[];
  /** Account id of the owner when another account shares the entry with you (you can edit it, they stay its owner). Null: it is yours. */
  owner: string | null;
  /** Why a shared entry reaches you: "entry" (shared on purpose) or "note" (a note shared with you mentions it). */
  via?: "entry" | "note";
  /** True when it was merged with one of your own entries and the two differ in a way nobody settled yet. */
  review: boolean;
  /** Names of your own entries merged into this shared one (yours stay in your file, untouched). */
  merged_from: string[];
  /** Number of notes that mention it. */
  notes: number;
}

/** What the user types in the form (the server validates it and counts the notes). */
export type RegistryDraft = Omit<RegistryEntry, "notes" | "owner" | "via" | "review" | "merged_from">;

/** A name found in the notes that the registry does not know yet. */
export interface UnregisteredEntity {
  name: string;
  category: string;
  notes: number;
}

/** One field of two matching entries: yours, theirs, and how they compare. */
export interface MergeField {
  field: "category" | "description" | "date";
  local: string;
  foreign: string;
  /** same: equal. local_only / foreign_only: only one side has a value (taken without asking). conflict: both differ. */
  state: "same" | "local_only" | "foreign_only" | "conflict";
}

/** An entry of yours and a shared one that look like the same person or thing, with differences to settle. */
export interface MergeReview {
  local: string;
  owner: string;
  owner_name: string;
  foreign: string;
  fields: MergeField[];
  aliases: { local: string[]; foreign: string[] };
  /** What the server would keep: the shared name, every alias, the shared value where the two conflict. */
  proposal: { name: string; category: string; description: string; date: string; aliases: string[] };
}

export interface RegistryList {
  entries: RegistryEntry[];
  unregistered: UnregisteredEntity[];
  categories: string[];
  /** Matching entries with real differences, waiting for a decision. */
  reviews: MergeReview[];
}

export interface RegistryNoteRef {
  id: string;
  title: string;
}

/** Notes that would start (or stop) being linked to the entry if it were saved as it is. */
export interface RegistryPreview {
  gained: RegistryNoteRef[];
  lost: RegistryNoteRef[];
}

export interface RegistrySaveRequest {
  entry: RegistryDraft;
  /** Name of the entry being edited (it may be renamed). Omitted: a new entry. */
  previous?: string;
  /** Account id of the owner when the entry is a shared one: it is then saved in the owner's registry. */
  owner?: string;
}

export interface RegistryMergeRequest {
  local: string;
  owner: string;
  foreign: string;
  /** same: one entry, with `entry` as the result. separate: two different people or things, never proposed again. */
  action: "same" | "separate";
  entry?: RegistryDraft;
}
