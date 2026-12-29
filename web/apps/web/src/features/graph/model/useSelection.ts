import { useCallback } from "react";
import { useMatch, useNavigate } from "react-router-dom";

/** The open note lives in the URL (/note/:id): the Back button closes the note, and the link can be shared. */
export function useSelection() {
  const match = useMatch("/note/:id");
  const navigate = useNavigate();
  const selectedId = match?.params["id"] ? decodeURIComponent(match.params["id"]) : null;

  const select = useCallback(
    (id: string | null) => {
      void navigate(id ? `/note/${encodeURIComponent(id)}` : "/");
    },
    [navigate],
  );
  return { selectedId, select };
}
