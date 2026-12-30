import { useMemo, useState } from "react";
import type { RegistryList } from "@brain/api";
import { Button, IconButton, Input, ListRow, Panel } from "@brain/ui";
import { useSession } from "../../auth/model/SessionProvider";
import { PANEL_POSITION } from "../../../components/layout/panelClasses";
import { CATEGORY } from "../../../lib/labels";
import { useRegistry } from "../model/useRegistry";
import { EntityEditor } from "./EntityEditor";
import { MergeEditor } from "./MergeEditor";

/** What the panel shows: the list, or the form of one person or thing (`name` null: a new one). */
export type PeopleView =
  | { mode: "list" }
  | { mode: "edit"; name: string | null; initial?: { name: string; category: string }; back: "list" | "note" }
  /** Two matching entries (yours, then a shared one) to settle. */
  | { mode: "merge"; local: string; owner: string };

interface PeoplePanelProps {
  view: PeopleView;
  onView: (view: PeopleView | null) => void;
  /** An entry was saved under this name (it may have been renamed). */
  onSaved: (name: string) => void;
}

/** "People and things": the registry of the names the notes mention, editable. */
export function PeoplePanel({ view, onView, onSaved }: PeoplePanelProps) {
  const { list, error, setList } = useRegistry();
  const { others } = useSession();
  const [filter, setFilter] = useState("");

  const shown = useMemo(() => {
    const f = filter.trim().toLowerCase();
    if (!list) return { entries: [], unregistered: [] };
    const hit = (words: string[]) => !f || words.some((w) => w.toLowerCase().includes(f));
    return {
      entries: list.entries.filter((e) => hit([e.name, ...e.aliases])),
      unregistered: list.unregistered.filter((u) => hit([u.name])),
    };
  }, [list, filter]);

  const close = () => onView(null);
  const backToList = (l?: RegistryList) => {
    if (l) setList(l);
    onView({ mode: "list" });
  };

  let body;
  if (!list) {
    body = error ? <p className="text-[13px] text-danger">{error}</p> : <p className="text-[13px] text-muted">Loading…</p>;
  } else if (view.mode === "merge") {
    const review = list.reviews.find((r) => r.local === view.local && r.owner === view.owner);
    body = review ? (
      <MergeEditor review={review} backLabel="Back to the list" onBack={() => backToList()} onDone={backToList} />
    ) : (
      <div className="flex flex-col gap-3">
        <p className="text-[13px] text-muted">Nothing to merge here any more.</p>
        <Button variant="quiet" size="sm" className="self-start" onClick={() => backToList()}>
          Back to the list
        </Button>
      </div>
    );
  } else if (view.mode === "edit") {
    const entry = view.name === null ? null : (list.entries.find((e) => e.name === view.name) ?? null);
    const seen = view.name === null ? undefined : list.unregistered.find((u) => u.name === view.name);
    const initial = view.initial ?? { name: view.name ?? "", category: seen?.category ?? "person" };
    const finish = (l: RegistryList, name: string) => {
      setList(l);
      onSaved(name);
      if (view.back === "list") onView({ mode: "list" });
      else close();
    };
    body = (
      <EntityEditor
        key={`${view.name ?? "new"}`}
        entry={entry}
        initial={initial}
        categories={list.categories}
        notes={entry?.notes ?? seen?.notes ?? 0}
        backLabel={view.back === "list" ? "Back to the list" : "Back to the note"}
        onBack={() => (view.back === "list" ? backToList() : close())}
        onSaved={finish}
        onDeleted={(l) => {
          if (view.back === "list") return backToList(l);
          setList(l);
          close();
        }}
      />
    );
  } else {
    body = (
      <>
        <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">People and things</h2>
        <p className="mb-3.5 mt-1.5 text-[13px] text-muted">
          The names your notes mention. Add the other ways you write them (“my son”), so they are recognised without asking
          the model.
        </p>
        <div className="mb-2 flex gap-2">
          <Input
            aria-label="Filter the list"
            placeholder="Filter by name or alias"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
          <Button
            onClick={() => onView({ mode: "edit", name: null, initial: { name: "", category: "person" }, back: "list" })}
          >
            Add
          </Button>
        </div>
        {list.reviews.length > 0 && (
          <section aria-label="To check" className="mb-3 rounded-md border border-line p-2.5">
            <h3 className="mb-1 text-[13px] font-semibold text-muted">To check</h3>
            <p className="mb-1.5 text-[13px] text-muted">
              These look like the same person or thing as one of yours, but they differ. Until you decide, the shared one is used.
            </p>
            <ul className="m-0 list-none p-0">
              {list.reviews.map((r) => (
                <ListRow
                  key={`${r.owner}:${r.foreign}:${r.local}`}
                  title={`${r.local} and ${r.foreign}`}
                  subtitle={`yours and ${r.owner_name}’s · ${r.fields.filter((f) => f.state === "conflict").length} difference${r.fields.filter((f) => f.state === "conflict").length === 1 ? "" : "s"}`}
                  onClick={() => onView({ mode: "merge", local: r.local, owner: r.owner })}
                />
              ))}
            </ul>
          </section>
        )}
        {list.entries.length === 0 && !filter && (
          <p className="text-[13px] text-muted">The registry is empty. Add the people and things you write about most.</p>
        )}
        <ul className="m-0 list-none p-0">
          {shown.entries.map((e) => (
            <ListRow
              key={e.name}
              title={e.name}
              subtitle={[
                CATEGORY[e.category] ?? e.category,
                `${e.notes} note${e.notes === 1 ? "" : "s"}`,
                e.aliases.length ? e.aliases.join(", ") : "",
                e.owner ? `shared by ${others.find((a) => a.id === e.owner)?.name ?? e.owner}` : "",
                e.merged_from.length ? `merged with yours (${e.merged_from.join(", ")})` : "",
                !e.owner && e.shared_with.length ? "shared" : "",
              ]
                .filter(Boolean)
                .join(" · ")}
              onClick={() => onView({ mode: "edit", name: e.name, back: "list" })}
            />
          ))}
        </ul>
        {shown.unregistered.length > 0 && (
          <>
            <h3 className="mb-1 mt-[22px] text-[13px] font-semibold text-muted">In your notes, not in the registry</h3>
            <ul className="m-0 list-none p-0">
              {shown.unregistered.map((u) => (
                <ListRow
                  key={u.name}
                  title={u.name}
                  subtitle={`${CATEGORY[u.category] ?? u.category} · ${u.notes} note${u.notes === 1 ? "" : "s"}`}
                  onClick={() => onView({ mode: "edit", name: u.name, back: "list" })}
                />
              ))}
            </ul>
          </>
        )}
      </>
    );
  }

  return (
    <Panel className={PANEL_POSITION} aria-label="People and things" aria-live="polite">
      <IconButton label="Close" onClick={close} className="absolute right-2 top-2.5">
        ×
      </IconButton>
      {body}
    </Panel>
  );
}
