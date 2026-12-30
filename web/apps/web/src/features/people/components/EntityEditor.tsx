import { useState, type KeyboardEvent } from "react";
import {
  isApiError,
  type RegistryDraft,
  type RegistryEntry,
  type RegistryList,
  type RegistryPreview,
  type RegistrySaveRequest,
} from "@brain/api";
import { Button, Chip, Field, Input, Select, Spinner, useToast } from "@brain/ui";
import { api } from "../../../core/api";
import { isValidPartialDate } from "../../../lib/format";
import { CATEGORY } from "../../../lib/labels";
import { useBrain } from "../../graph/model/BrainProvider";
import { useSession } from "../../auth/model/SessionProvider";
import { SharePicker } from "../../sharing/components/SharePicker";

/** What the date means, by category. */
const DATE_LABEL: Record<string, string> = {
  person: "Birth date",
  object: "Date of purchase",
  place: "Since",
  brand: "Since",
  organization: "Since",
  work: "Released",
  project: "Started",
};
const MAX_ALIASES = 20;

interface EntityEditorProps {
  /** The saved entry, or null when the name is not in the registry yet (new, or seen in a note). */
  entry: RegistryEntry | null;
  /** Starting values for a new entry. */
  initial: { name: string; category: string };
  categories: string[];
  /** Number of notes that mention the name (also when it is not in the registry). */
  notes: number;
  backLabel: string;
  onBack: () => void;
  onSaved: (list: RegistryList, name: string) => void;
  onDeleted: (list: RegistryList) => void;
}

/** Form of one person or thing: name, category, aliases, a line of description and a date. */
export function EntityEditor({
  entry,
  initial,
  categories,
  notes,
  backLabel,
  onBack,
  onSaved,
  onDeleted,
}: EntityEditorProps) {
  const { reload } = useBrain();
  const { others } = useSession();
  const { toast } = useToast();
  /** An entry of another account that is shared with us: we edit it too, but it stays theirs (they decide who sees it, and delete it). */
  const theirs = entry?.owner ?? null;
  const ownerName = (id: string) => others.find((a) => a.id === id)?.name ?? id;
  const [name, setName] = useState(entry?.name ?? initial.name);
  const [category, setCategory] = useState(entry?.category ?? initial.category);
  const [aliases, setAliases] = useState<string[]>(entry?.aliases ?? []);
  const [alias, setAlias] = useState("");
  const [description, setDescription] = useState(entry?.description ?? "");
  const [date, setDate] = useState(entry?.date ?? "");
  const [shared, setShared] = useState<string[]>(entry?.shared_with ?? []);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState<{ req: RegistrySaveRequest; preview: RegistryPreview } | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  const fail = (e: unknown) => {
    if (isApiError(e) && e.status === 401) return; // the session asks for the token again
    setError(e instanceof Error ? e.message : "Something went wrong.");
  };

  const addAlias = () => {
    const a = alias.trim();
    setAlias("");
    if (!a || aliases.length >= MAX_ALIASES) return aliases;
    if (aliases.some((x) => x.toLowerCase() === a.toLowerCase()) || a.toLowerCase() === name.trim().toLowerCase()) {
      return aliases;
    }
    const next = [...aliases, a];
    setAliases(next);
    return next;
  };
  const onAliasKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter") {
      e.preventDefault();
      addAlias();
    } else if (e.key === "Backspace" && !alias && aliases.length) {
      setAliases(aliases.slice(0, -1));
    }
  };

  const commit = async (req: RegistrySaveRequest) => {
    setBusy(true);
    try {
      const list = await api.registry.save(req);
      await reload(); // the notes carry the entity (and the new name) now
      toast(entry ? "Saved." : `${req.entry.name} added.`, "success");
      onSaved(list, req.entry.name);
    } catch (e) {
      fail(e);
      setBusy(false);
    }
  };

  const save = async () => {
    setError("");
    const typed = alias.trim() ? addAlias() : aliases; // an alias typed but not confirmed is kept
    const draft: RegistryDraft = { name: name.trim(), category, aliases: typed, description: description.trim(), date: date.trim(), shared_with: shared };
    if (!draft.name) return setError("Give it a name.");
    if (draft.date && !isValidPartialDate(draft.date)) return setError("The date must look like 2024, 2024-05 or 2024-05-17.");
    const req: RegistrySaveRequest = { entry: draft, ...(entry ? { previous: entry.name } : {}), ...(theirs ? { owner: theirs } : {}) };
    setBusy(true);
    try {
      const preview = await api.registry.preview(req);
      if (preview.gained.length || preview.lost.length) {
        setPending({ req, preview });
        setBusy(false);
        return;
      }
    } catch (e) {
      fail(e);
      setBusy(false);
      return;
    }
    await commit(req);
  };

  const remove = async () => {
    if (!entry) return;
    setBusy(true);
    setError("");
    try {
      const list = await api.registry.remove(entry.name);
      await reload();
      toast(`${entry.name} removed from the registry.`, "success");
      onDeleted(list);
    } catch (e) {
      fail(e);
      setBusy(false);
    }
  };

  const small = "h-8 py-0 text-[13px]";
  const renamed = entry && entry.name !== name.trim() && name.trim() !== "";

  if (pending) {
    const { gained, lost } = pending.preview;
    const titles = (items: { id: string; title: string }[]) => (
      <ul className="mb-2 mt-1 list-disc pl-5 text-[13px] text-muted">
        {items.slice(0, 6).map((n) => (
          <li key={n.id}>{n.title}</li>
        ))}
        {items.length > 6 && <li>and {items.length - 6} more</li>}
      </ul>
    );
    return (
      <div role="alertdialog" aria-label="Confirm the links" className="flex flex-col gap-2">
        <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">{pending.req.entry.name}</h2>
        {gained.length > 0 && (
          <div>
            <p>
              Saving links {gained.length} more note{gained.length > 1 ? "s" : ""} to {pending.req.entry.name}:
            </p>
            {titles(gained)}
          </div>
        )}
        {lost.length > 0 && (
          <div>
            <p>
              {lost.length} note{lost.length > 1 ? "s" : ""} would no longer be linked to {pending.req.entry.name}:
            </p>
            {titles(lost)}
          </div>
        )}
        {error && (
          <p role="alert" className="text-danger">
            {error}
          </p>
        )}
        <div className="flex gap-2">
          <Button size="sm" disabled={busy} onClick={() => void commit(pending.req)}>
            {busy && <Spinner />}
            Save and link
          </Button>
          <Button variant="quiet" size="sm" disabled={busy} onClick={() => setPending(null)}>
            Keep editing
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-3.5">
      <Button variant="quiet" size="sm" className="self-start" onClick={onBack}>
        {backLabel}
      </Button>
      <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">
        {entry ? entry.name : name.trim() || "New person or thing"}
      </h2>
      {!entry && notes > 0 && (
        <p className="-mt-2 text-[13px] text-muted">
          {notes} note{notes > 1 ? "s" : ""} mention{notes > 1 ? "" : "s"} it, but it is not in the registry yet.
        </p>
      )}
      {entry && (
        <p className="-mt-2 text-[13px] text-muted">
          {entry.notes} note{entry.notes === 1 ? "" : "s"} mention{entry.notes === 1 ? "s" : ""} it.
        </p>
      )}
      {entry?.owner && (
        <p className="-mt-2 text-[13px] text-ok" data-testid="shared-by">
          {entry.via === "note"
            ? `A note ${ownerName(entry.owner)} shared with you mentions it, so you see it too.`
            : `Shared with you by ${ownerName(entry.owner)}.`}{" "}
          You can both edit it. {ownerName(entry.owner)} decides who else sees it.
        </p>
      )}
      {entry && entry.merged_from.length > 0 && (
        <p className="-mt-2 text-[13px] text-muted" data-testid="merged-from">
          Merged with your own {entry.merged_from.map((n) => `“${n}”`).join(", ")}. {entry.merged_from.length > 1 ? "Yours stay" : "Yours stays"}{" "}
          in your registry and come{entry.merged_from.length > 1 ? "" : "s"} back if the sharing stops.
        </p>
      )}
      {entry && !entry.owner && entry.shared_with.length > 0 && (
        <p className="-mt-2 text-[13px] text-muted">Shared with {entry.shared_with.map(ownerName).join(", ")}.</p>
      )}

      <Field label="Name" htmlFor="e-name" hint={renamed ? "The new name is written in every note. The old one stays as an alias." : undefined}>
        <Input id="e-name" maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
      </Field>

      <Field label="Category" htmlFor="e-category">
        <Select
          id="e-category"
          value={category}
         
          options={categories.map((c) => ({ value: c, label: CATEGORY[c] ?? c }))}
          onChange={(e) => setCategory(e.target.value)}
        />
      </Field>

      <Field
        label="Other ways to write it"
        htmlFor="e-alias"
        hint="Words a note may use instead of the name, such as “my son”. The code recognises them, the model does not have to."
      >
        <div className="flex flex-wrap items-center gap-1.5">
          {aliases.map((a) => (
            <Chip key={a} onToggle={() => setAliases(aliases.filter((x) => x !== a))} aria-label={`Remove ${a}`}>
              {a} ×
            </Chip>
          ))}
          <Input
            id="e-alias"
            className={`${small} min-w-[9rem] flex-1 rounded-full px-3`}
            maxLength={60}
            disabled={aliases.length >= MAX_ALIASES}
            placeholder="Add one, then Enter"
            value={alias}
            onChange={(e) => setAlias(e.target.value)}
            onKeyDown={onAliasKey}
          />
        </div>
      </Field>

      <Field label="Description" htmlFor="e-description" hint="One short line. The model reads it to fill the cards better.">
        <Input
          id="e-description"
          maxLength={200}
         
          placeholder={category === "person" ? "e.g. my son, 5 years old" : "e.g. the family car"}
          value={description}
          onChange={(e) => setDescription(e.target.value)}
        />
      </Field>

      <Field label={DATE_LABEL[category] ?? "Date"} htmlFor="e-date">
        <Input
          id="e-date"
          maxLength={10}
         
          placeholder="YYYY, YYYY-MM or YYYY-MM-DD"
          value={date}
          onChange={(e) => setDate(e.target.value)}
        />
      </Field>

      {!theirs && <SharePicker value={shared} onChange={setShared} what="this entry" />}

      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}

      <div className="flex gap-2">
        <Button disabled={busy} onClick={() => void save()}>
          {busy && <Spinner />}
          {entry ? "Save" : "Add to the registry"}
        </Button>
        <Button variant="quiet" disabled={busy} onClick={onBack}>
          Cancel
        </Button>
      </div>

      {entry && !theirs && (
        <div className="border-t border-line pt-3">
          {confirmingDelete ? (
            <div role="alertdialog" aria-label={`Remove ${entry.name}?`}>
              <p className="text-[13px] text-muted">
                Remove {entry.name} from the registry? The {entry.notes} note{entry.notes === 1 ? "" : "s"} keep the name,
                but the aliases stop being recognised in new notes.
              </p>
              <div className="mt-2 flex gap-2">
                <Button variant="danger" size="sm" disabled={busy} onClick={() => void remove()}>
                  {busy && <Spinner />}
                  Remove it
                </Button>
                <Button variant="quiet" size="sm" disabled={busy} onClick={() => setConfirmingDelete(false)}>
                  Keep it
                </Button>
              </div>
            </div>
          ) : (
            <Button variant="ghost" size="sm" onClick={() => setConfirmingDelete(true)}>
              Remove from the registry
            </Button>
          )}
        </div>
      )}
    </div>
  );
}
