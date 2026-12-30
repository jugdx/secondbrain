import { useEffect, useRef, useState } from "react";
import type { Entity } from "@brain/api";
import { Button, useToast } from "@brain/ui";
import { useSession } from "./auth/model/SessionProvider";
import { StatusLine } from "../components/layout/StatusLine";
import { TopBar } from "../components/layout/TopBar";
import { ComposePanel } from "./compose/components/ComposePanel";
import { GraphView } from "./graph/components/GraphView";
import { Legend } from "./graph/components/Legend";
import { TopicPill } from "./graph/components/TopicPill";
import { useBrain } from "./graph/model/BrainProvider";
import { useSelection } from "./graph/model/useSelection";
import { NotePanel } from "./notes/components/NotePanel";
import { PilePanel } from "./notes/components/PilePanel";
import { pileOf } from "./notes/model/pile";
import { PeoplePanel, type PeopleView } from "./people/components/PeoplePanel";
import { ResultsPanel } from "./search/components/ResultsPanel";
import { SearchBar } from "./search/components/SearchBar";

/** The main screen: the network full screen, the search on top, a panel (note or results) on the right. */
export function Explorer() {
  const { graph, loading, error, reload, search, clearSearch, topic, pickTopic, clearTopic } = useBrain();
  const { selectedId, select } = useSelection();
  const { toast } = useToast();
  const { user, lock } = useSession();
  const [composing, setComposing] = useState(false);
  const [people, setPeople] = useState<PeopleView | null>(null);
  const [pileOpen, setPileOpen] = useState(false);
  const searchInput = useRef<HTMLInputElement>(null);

  const pile = pileOpen && !search; // a search takes the panel
  const toCheck = graph ? pileOf(graph.nodes).length : 0;
  const panelOpen = selectedId !== null || search !== null || people !== null || pile;

  // Shortcuts: "/" to search, Escape to clear the highlight, then close the note, then the search.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (document.querySelector("dialog[open]") || composing) return;
      if (e.key === "Escape") {
        if (people) setPeople(null);
        else if (pile) setPileOpen(false);
        else if (topic) clearTopic();
        else if (selectedId) select(null);
        else if (search) clearSearch();
      } else if (e.key === "/" && document.activeElement === document.body) {
        e.preventDefault();
        searchInput.current?.focus();
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [selectedId, search, topic, people, pile, composing, select, clearSearch, clearTopic]);

  /** A person or a thing of a note: its notes are highlighted and its page opens next to the network. */
  const openEntity = (e: Entity) => {
    pickTopic({ kind: "entity", value: e.name });
    setPeople({ mode: "edit", name: e.name, initial: { name: e.name, category: e.category }, back: "note" });
  };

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
      <GraphView selectedId={selectedId} onSelect={(id) => { setPileOpen(false); select(id); }} panelOpen={panelOpen || composing} />

      <TopBar>
        <SearchBar inputRef={searchInput} onClear={() => select(null)} />
        {toCheck > 0 && (
          <Button
            variant="quiet"
            onClick={() => {
              setPeople(null);
              select(null);
              setPileOpen(true);
            }}
            title="Notes saved quickly: check the card the model filled"
          >
            To check ({toCheck})
          </Button>
        )}
        <Button
          variant="quiet"
          onClick={() => {
            setPileOpen(false);
            setPeople({ mode: "list" });
          }}
          title="The people and things your notes mention"
        >
          <span className="max-desk:hidden">People and things</span>
          <span className="desk:hidden">People</span>
        </Button>
        <Button onClick={() => setComposing(true)}>Add</Button>
        <Button
          variant="ghost"
          onClick={lock}
          title={user ? `Signed in as ${user.name}: sign out` : "Sign out"}
          aria-label={user ? `Sign out (${user.name})` : "Sign out"}
        >
          Sign out
        </Button>
      </TopBar>

      {graph.nodes.length === 0 && (
        <div className="pointer-events-none fixed inset-0 z-0 grid place-content-center text-center text-muted">
          <p className="mb-1 text-2xl font-semibold tracking-tight text-text">The network is empty.</p>
          <p>Add a first note: the model files it and links it.</p>
        </div>
      )}

      {!composing && people ? (
        <PeoplePanel
          view={people}
          onView={setPeople}
          onSaved={(name) => {
            // a renamed person keeps being highlighted under its new name
            if (topic?.kind === "entity") pickTopic({ kind: "entity", value: name });
          }}
        />
      ) : !composing && pile ? (
        <PilePanel
          onClose={() => setPileOpen(false)}
          onOpen={(id) => {
            setPileOpen(false);
            select(id);
          }}
        />
      ) : !composing && selectedId ? (
        <NotePanel id={selectedId} onOpen={select} onClose={() => select(null)} onEntity={openEntity} />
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
        onQuickSaved={async () => {
          setComposing(false);
          await reload();
          toast("Saved. The model is filling the card.", "success");
        }}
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
