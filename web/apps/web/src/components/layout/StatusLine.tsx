import { useBrain } from "../../features/graph/model/BrainProvider";

/** A discreet line at the bottom of the screen: size of the network, search in progress, errors. */
export function StatusLine() {
  const { graph, searching, searchError } = useBrain();
  let text = "";
  if (searching) text = "Searching…";
  else if (searchError) text = searchError;
  else if (graph?.errors.length) text = `${graph.errors.length} file(s) ignored: ${graph.errors[0]}`;
  else if (graph) text = `${graph.label}: ${graph.nodes.length} notes, ${graph.links.length} links`;

  return (
    <p
      role="status"
      className={`pointer-events-none fixed bottom-4 left-1/2 z-10 max-w-[60vw] -translate-x-1/2 text-center text-[13px] ${searchError ? "text-danger" : "text-muted"}`}
    >
      {text}
    </p>
  );
}
