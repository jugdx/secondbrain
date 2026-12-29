import { useEffect, useState } from "react";
import { isApiError, type RawNote } from "@brain/api";
import { api } from "../../../core/api";

type NoteState = { status: "loading" } | { status: "ready"; note: RawNote } | { status: "error"; message: string };

/**
 * Loads the detail of a note; a response that arrives after the note changed is ignored.
 * Bump `version` to load it again (after an edit): the old content stays on screen until the new one arrives.
 */
export function useNote(id: string, version = 0): NoteState {
  const [state, setState] = useState<{ id: string; value: NoteState }>({ id, value: { status: "loading" } });

  useEffect(() => {
    let current = true;
    api.notes
      .get(id)
      .then((note) => current && setState({ id, value: { status: "ready", note } }))
      .catch((e: unknown) => {
        if (!current || (isApiError(e) && e.status === 401)) return;
        setState({
          id,
          value: { status: "error", message: e instanceof Error ? e.message : "Could not load the note." },
        });
      });
    return () => {
      current = false;
    };
  }, [id, version]);

  // until the response for the requested note has arrived, show the loading state (not the previous note)
  return state.id === id ? state.value : { status: "loading" };
}
