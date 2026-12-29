import { useMemo } from "react";
import type { RawGraph } from "@brain/api";
import { familyOf } from "../families";
import { useBrain, type Topic } from "./BrainProvider";

const NONE: ReadonlySet<string> = new Set();

/** Ids of the notes that carry this theme or this person. */
export function topicIds(graph: RawGraph, topic: Topic): string[] {
  return graph.nodes
    .filter((n) => (topic.kind === "theme" ? n.themes : n.entities).includes(topic.value))
    .map((n) => n.id);
}

/**
 * Notes to highlight, in order of priority: the topic picked in a note panel (a theme or a person), the open note
 * and its neighbours, the search results, the families ticked in the legend. null: nothing is highlighted.
 * `fitIds` are the notes the camera should frame (topic or search results).
 */
export function useFocus(selectedId: string | null) {
  const { graph, adjacency, search, families, topic } = useBrain();

  return useMemo(() => {
    const resultIds = search ? search.results.map((r) => r.id) : null;
    const picked = graph && topic ? topicIds(graph, topic) : null;
    let focus: ReadonlySet<string> | null = null;
    if (picked) focus = new Set(picked);
    else if (selectedId) focus = new Set([selectedId, ...(adjacency.get(selectedId) ?? []).map((x) => x.id)]);
    else if (resultIds) focus = new Set(resultIds);
    else if (families.size && graph)
      focus = new Set(graph.nodes.filter((n) => families.has(familyOf(n).id)).map((n) => n.id));
    const fitIds = picked ?? resultIds;
    const labelIds: ReadonlySet<string> = fitIds ? new Set(fitIds.slice(0, 6)) : NONE;
    return { focus, labelIds, fitIds };
  }, [graph, adjacency, search, families, topic, selectedId]);
}
