import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { isApiError, type LinkTier, type RawGraph, type SearchResponse } from "@brain/api";
import { api } from "../../../core/api";
import { buildAdjacency, type Adjacency } from "./adjacency";

/** A theme or a person picked in a note panel: the notes that share it are highlighted. */
export interface Topic {
  kind: "theme" | "entity";
  value: string;
}

interface BrainContextValue {
  graph: RawGraph | null;
  adjacency: Adjacency;
  /** Initial load, or reload after a note was added. */
  loading: boolean;
  /** Message when the network could not be loaded. */
  error: string | null;
  reload: () => Promise<void>;

  search: SearchResponse | null;
  searching: boolean;
  searchError: string | null;
  runSearch: (q: string) => Promise<void>;
  clearSearch: () => void;

  families: ReadonlySet<string>;
  toggleFamily: (id: string) => void;

  /** Link tiers hidden from the graph (legend). */
  hiddenTiers: ReadonlySet<LinkTier>;
  toggleTier: (t: LinkTier) => void;

  topic: Topic | null;
  /** Picks a topic, or clears it when it is already the current one. */
  toggleTopic: (t: Topic) => void;
  /** Picks a topic (no toggle): used when a panel opens on a person. */
  pickTopic: (t: Topic) => void;
  clearTopic: () => void;

}

const BrainContext = createContext<BrainContextValue | null>(null);
const NO_ADJACENCY: Adjacency = new Map();

export function BrainProvider({ children }: { children: ReactNode }) {
  const [graph, setGraph] = useState<RawGraph | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState<SearchResponse | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);
  const [families, setFamilies] = useState<ReadonlySet<string>>(new Set());
  const [hiddenTiers, setHiddenTiers] = useState<ReadonlySet<LinkTier>>(new Set());
  const [topic, setTopic] = useState<Topic | null>(null);
  const searchSeq = useRef(0);

  const fail = (e: unknown) => {
    // a 401 is handled by the session (token screen); anything else is shown here
    if (!(isApiError(e) && e.status === 401)) setError(e instanceof Error ? e.message : "Could not load the network.");
  };

  // Initial load.
  useEffect(() => {
    let current = true;
    api.graph
      .get()
      .then((g) => {
        if (!current) return;
        setGraph(g);
        setError(null);
      })
      .catch((e: unknown) => current && fail(e))
      .finally(() => current && setLoading(false));
    return () => {
      current = false;
    };
  }, []);

  /** Reloads after a note was added, or when the user retries. */
  const reload = useCallback(async () => {
    setLoading(true);
    try {
      setGraph(await api.graph.get());
      setError(null);
    } catch (e) {
      fail(e);
    } finally {
      setLoading(false);
    }
  }, []);

  // While the model fills the card of a quickly saved note, look again every few seconds (without the loading state).
  const waiting = graph?.nodes.some((n) => n.review === "analysing") ?? false;
  useEffect(() => {
    if (!waiting) return;
    const timer = setInterval(() => {
      api.graph.get().then(setGraph, () => undefined);
    }, 4000);
    return () => clearInterval(timer);
  }, [waiting]);

  const runSearch = useCallback(async (q: string) => {
    const seq = ++searchSeq.current;
    setSearching(true);
    setSearchError(null);
    try {
      const r = await api.search.query(q);
      if (seq === searchSeq.current) setSearch(r);
    } catch (e) {
      if (seq === searchSeq.current && !(isApiError(e) && e.status === 401)) {
        setSearchError(e instanceof Error ? e.message : "Search failed.");
      }
    } finally {
      if (seq === searchSeq.current) setSearching(false);
    }
  }, []);

  const clearSearch = useCallback(() => {
    searchSeq.current++;
    setSearch(null);
    setSearching(false);
    setSearchError(null);
  }, []);

  const toggleFamily = useCallback((id: string) => {
    setFamilies((cur) => {
      const next = new Set(cur);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }, []);

  const toggleTier = useCallback((t: LinkTier) => {
    setHiddenTiers((cur) => {
      const next = new Set(cur);
      if (!next.delete(t)) next.add(t);
      return next;
    });
  }, []);

  const toggleTopic = useCallback(
    (t: Topic) => setTopic((cur) => (cur && cur.kind === t.kind && cur.value === t.value ? null : t)),
    [],
  );
  const pickTopic = useCallback((t: Topic) => setTopic(t), []);
  const clearTopic = useCallback(() => setTopic(null), []);

  const adjacency = useMemo(() => (graph ? buildAdjacency(graph) : NO_ADJACENCY), [graph]);

  const value = useMemo<BrainContextValue>(
    () => ({
      graph,
      adjacency,
      loading,
      error,
      reload,
      search,
      searching,
      searchError,
      runSearch,
      clearSearch,
      families,
      toggleFamily,
      hiddenTiers,
      toggleTier,
      topic,
      toggleTopic,
      pickTopic,
      clearTopic,
    }),
    [
      graph,
      adjacency,
      loading,
      error,
      reload,
      search,
      searching,
      searchError,
      runSearch,
      clearSearch,
      families,
      toggleFamily,
      hiddenTiers,
      toggleTier,
      topic,
      toggleTopic,
      pickTopic,
      clearTopic,
    ],
  );

  return <BrainContext.Provider value={value}>{children}</BrainContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useBrain(): BrainContextValue {
  const ctx = useContext(BrainContext);
  if (!ctx) throw new Error("useBrain must be used inside <BrainProvider>");
  return ctx;
}
