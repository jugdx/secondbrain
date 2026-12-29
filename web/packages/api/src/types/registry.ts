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
  /** Account ids this entry is shared with (read-only for them). */
  shared_with: string[];
  /** Account id of the owner when another account shared the entry with you (read-only). Null: it is yours. */
  owner: string | null;
  /** Number of notes that mention it. */
  notes: number;
}

/** What the user types in the form (the server validates it and counts the notes). */
export type RegistryDraft = Omit<RegistryEntry, "notes" | "owner">;

/** A name found in the notes that the registry does not know yet. */
export interface UnregisteredEntity {
  name: string;
  category: string;
  notes: number;
}

export interface RegistryList {
  entries: RegistryEntry[];
  unregistered: UnregisteredEntity[];
  categories: string[];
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
}
