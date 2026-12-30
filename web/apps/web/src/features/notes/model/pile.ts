import type { RawNode } from "@brain/api";

/** Your notes of which the card still has to be confirmed (newest first). */
export const pileOf = (nodes: readonly RawNode[]) =>
  nodes
    .filter((n) => !n.owner && n.review)
    .sort((a, b) => (a.written_on === b.written_on ? b.id.localeCompare(a.id) : b.written_on.localeCompare(a.written_on)));
