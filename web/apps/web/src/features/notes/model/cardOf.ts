import type { Card, RawNote } from "@brain/api";

/** The card of a saved note as the forms edit and save it (the neighbours and the id are not part of it). */
export const cardOf = (n: RawNote): Card => ({
  title: n.title,
  kind: n.kind,
  event_date: n.event_date,
  date_uncertain: n.date_uncertain,
  confidence: n.confidence,
  entities: n.entities,
  themes: n.themes,
  keywords: n.keywords,
  feeling: n.feeling,
  status: n.status,
  shared_with: n.shared_with,
  ...(n.attribute ? { attribute: n.attribute } : {}),
  ...(n.value ? { value: n.value } : {}),
});
