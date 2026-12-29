import { useEffect, useRef, useState } from "react";
import { Button, useToast } from "@brain/ui";
import { StatusLine } from "../components/layout/StatusLine";
import { TopBar } from "../components/layout/TopBar";
import { ComposePanel } from "./compose/components/ComposePanel";
import { GraphView } from "./graph/components/GraphView";
import { Legend } from "./graph/components/Legend";
import { TopicPill } from "./graph/components/TopicPill";
import { useBrain } from "./graph/model/BrainProvider";
import { useSelection } from "./graph/model/useSelection";
import { NotePanel } from "./notes/components/NotePanel";
import { ResultsPanel } from "./search/components/ResultsPanel";
import { SearchBar } from "./search/components/SearchBar";

/** The main screen: the network full screen, the search on top, a panel (note or results) on the right. */
export function Explorer() {
  const { graph, loading, error, reload, search, clearSearch, topic, clearTopic } = useBrain();
  const { selectedId, select } = useSelection();
  const { toast } = useToast();
  const [composing, setComposing] = useState(false);
  const searchInput = useRef<HTMLInputElement>(null);

  const panelOpen = selectedId !== null || search !== null;

  // Shortcuts: "/" to search, Escape to clear the highlight, then close the note, then the search.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open]") || composing) return;
      if (e.key === "Escape") {
        if (topic) clearTopic();
        else if (selectedId) select(null);
        else if (search) clearSearch();
      } else if (e.key === "/" && document.activeElement === document.body) {
        e.preventDefault();
        searchInput.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [selectedId, search, topic, composing, select, clearSearch, clearTopic]);

  if (!graph) {
    return (
      <main className="grid h-full place-content-center gap-3 p-6 text-center">
        {error ? (
          <>
            <p className="text-xl font-semibold tracking-tight">The network could not be loaded.</p>
            <p className="text-muted">{error}</p>
            <div>
              <Button onClick={() => void reload()}>Try again</Button>
            </div>
          </>
        ) : (
          <p className="text-muted">{loading ? "Loading the network…" : ""}</p>
        )}
      </main>
    );
  }

  return (
    <>
      <GraphView selectedId={selectedId} onSelect={select} panelOpen={panelOpen || composing} />

      <TopBar>
        <SearchBar inputRef={searchInput} onClear={() => select(null)} />
        <Button onClick={() => setComposing(true)}>Add</Button>
      </TopBar>

      {graph.nodes.length === 0 && (
        <div className="pointer-events-none fixed inset-0 z-0 grid place-content-center text-center text-muted">
          <p className="mb-1 text-2xl font-semibold tracking-tight text-text">The network is empty.</p>
          <p>Add a first note: the model files it and links it.</p>
        </div>
      )}

      {!composing && selectedId ? (
        <NotePanel id={selectedId} onOpen={select} onClose={() => select(null)} />
      ) : (
        !composing &&
        search && (
          <ResultsPanel
            onOpen={select}
            onClose={() => {
              clearSearch();
              select(null);
            }}
          />
        )
      )}

      <TopicPill />
      <Legend />
      <StatusLine />

      <ComposePanel
        open={composing}
        onClose={() => setComposing(false)}
        onSaved={async (id) => {
          setComposing(false);
          clearSearch();
          await reload();
          select(id);
          toast("Note added to the network.", "success");
        }}
      />
    </>
  );
}
