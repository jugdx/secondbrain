import { useEffect, useState } from "react";
import { isApiError, type RegistryList } from "@brain/api";
import { api } from "../../../core/api";

/** The registry (people and things) as the server sees it, with the number of notes of each entry. */
export function useRegistry() {
  const [list, setList] = useState<RegistryList | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let current = true;
    api.registry
      .list()
      .then((l) => current && setList(l))
      .catch((e: unknown) => {
        if (!current || (isApiError(e) && e.status === 401)) return; // a 401: the session asks for the token again
        setError(e instanceof Error ? e.message : "Could not load the people and things.");
      });
    return () => {
      current = false;
    };
  }, []);

  return { list, error, setList };
}
