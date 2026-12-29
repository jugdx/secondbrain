import type { RawGraph } from "@brain/api";

export interface Neighbor {
  id: string;
  weight: number;
  why: string[];
}

export type Adjacency = Map<string, Neighbor[]>;

export function buildAdjacency(graph: RawGraph): Adjacency {
  const adj: Adjacency = new Map(graph.nodes.map((n) => [n.id, []]));
  for (const l of graph.links) {
    adj.get(l.source)?.push({ id: l.target, weight: l.weight, why: l.why });
    adj.get(l.target)?.push({ id: l.source, weight: l.weight, why: l.why });
  }
  return adj;
}
