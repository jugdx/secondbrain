import { useEffect, useState } from "react";
import type { Card, LinkCandidate } from "@brain/api";
import { api } from "../../../core/api";

/**
 * Links a card would have, recomputed (without writing anything) shortly after each useful correction.
 * `noteId` is set when an existing note is edited: it must not be linked to its own old version.
 */
export function useLinkPreview(card: Card | null, text: string, date: string, enabled: boolean, noteId?: string) {
  const [links, setLinks] = useState<LinkCandidate[]>([]);
  // only the fields that matter for links trigger the computation
  const key = card ? JSON.stringify([card.themes, card.entities, card.event_date, card.kind, card.status]) : "";

  useEffect(() => {
    if (!enabled || !card) return;
    const ctl = new AbortController();
    const t = window.setTimeout(() => {
      api.notes
        .links({ text, date, card, id: noteId }, ctl.signal)
        .then((r) => setLinks(r.links))
        .catch(() => {
          /* the link preview is optional */
        });
    }, 450);
    return () => {
      window.clearTimeout(t);
      ctl.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- key summarises the useful fields of the card
  }, [key, enabled]);

  return [links, setLinks] as const;
}
