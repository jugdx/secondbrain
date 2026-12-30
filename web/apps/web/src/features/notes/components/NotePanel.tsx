import { useEffect, useRef, useState } from "react";
import { isApiError, type Entity, type RawNote } from "@brain/api";
import { Button, Chip, IconButton, Panel, Spinner, tokenColor, useToast } from "@brain/ui";
import { api } from "../../../core/api";
import { PANEL_POSITION } from "../../../components/layout/panelClasses";
import { dateLabel } from "../../../lib/format";
import { CATEGORY, CONFIDENCE, FEELING, STATUS_META, themeLabel } from "../../../lib/labels";
import { familyOfTheme, familyToken } from "../../graph/families";
import { useSession } from "../../auth/model/SessionProvider";
import { useBrain, type Topic } from "../../graph/model/BrainProvider";
import { LinkGroups } from "../../graph/components/LinkGroups";
import { cardOf } from "../model/cardOf";
import { useNote } from "../model/useNote";
import { NoteEditor } from "./NoteEditor";

interface NotePanelProps {
  id: string;
  onOpen: (id: string) => void;
  onClose: () => void;
  /** A person or a thing of the note was clicked: highlight its notes and open its panel. */
  onEntity: (e: Entity) => void;
}

export function NotePanel({ id, onOpen, onClose, onEntity }: NotePanelProps) {
  const [version, setVersion] = useState(0);
  const [editing, setEditing] = useState(false);
  const state = useNote(id, version);
  const { search, graph, topic, toggleTopic, reload } = useBrain();
  const { toast } = useToast();

  // The model finished the card of a quickly saved note: show the new card.
  const nodeReview = graph?.nodes.find((n) => n.id === id)?.review ?? "";
  const seenReview = useRef(nodeReview);
  useEffect(() => {
    if (seenReview.current !== nodeReview) {
      seenReview.current = nodeReview;
      setVersion((v) => v + 1);
    }
  }, [nodeReview]);

  return (
    <Panel key={id} className={PANEL_POSITION} aria-live="polite">
      <IconButton label="Close" onClick={onClose} className="absolute right-2 top-2.5">
        ×
      </IconButton>
      {state.status === "loading" && <p className="text-[13px] text-muted">Loading…</p>}
      {state.status === "error" && <p className="text-[13px] text-danger">{state.message}</p>}
      {state.status === "ready" && editing && (
        <NoteEditor
          note={state.note}
          onCancel={() => setEditing(false)}
          onSaved={async () => {
            await reload();
            setVersion((v) => v + 1);
            setEditing(false);
            toast("Note updated.", "success");
          }}
        />
      )}
      {state.status === "ready" && !editing && (
        <NoteBody
          note={state.note}
          kindLabel={graph?.vocab.kinds.find((k) => k.id === state.note.kind)?.label}
          onOpen={onOpen}
          backToResults={search ? onClose : undefined}
          topic={topic}
          onTopic={toggleTopic}
          onEntity={onEntity}
          onEdit={() => setEditing(true)}
          onConfirmed={async () => {
            await reload();
            setVersion((v) => v + 1);
            toast("Card confirmed.", "success");
          }}
          onDeleted={async () => {
            await reload();
            onClose();
            toast("Note deleted.", "success");
          }}
        />
      )}
    </Panel>
  );
}

function NoteBody({
  note: n,
  kindLabel,
  onOpen,
  backToResults,
  topic,
  onTopic,
  onEntity,
  onEdit,
  onConfirmed,
  onDeleted,
}: {
  note: RawNote;
  kindLabel: string | undefined;
  onOpen: (id: string) => void;
  backToResults: (() => void) | undefined;
  topic: Topic | null;
  onTopic: (t: Topic) => void;
  onEntity: (e: Entity) => void;
  onEdit: () => void;
  onConfirmed: () => void | Promise<void>;
  onDeleted: () => void | Promise<void>;
}) {
  const { others } = useSession();
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");
  const [confirmingCard, setConfirmingCard] = useState(false);
  const [cardError, setCardError] = useState("");
  const confirmCard = async () => {
    setConfirmingCard(true);
    setCardError("");
    try {
      await api.notes.update({ id: n.id, text: n.text, card: cardOf(n) }); // saving the card as it is takes the note out of the pile
      await onConfirmed();
    } catch (e) {
      if (isApiError(e) && e.status === 401) return;
      setCardError(e instanceof Error ? e.message : "Could not confirm the card.");
    }
    setConfirmingCard(false);
  };
  const remove = async () => {
    setDeleting(true);
    setDeleteError("");
    try {
      await api.notes.remove(n.id);
      await onDeleted();
    } catch (e) {
      if (isApiError(e) && e.status === 401) return;
      setDeleteError(e instanceof Error ? e.message : "Could not delete the note.");
      setDeleting(false);
    }
  };
  const picked = (kind: Topic["kind"], value: string) => topic?.kind === kind && topic.value === value;
  const meta = [
    dateLabel(n.event_date || n.written_on) + (n.date_uncertain ? " (uncertain date)" : ""),
    kindLabel,
    STATUS_META[n.status],
    n.confidence !== "sure" ? CONFIDENCE[n.confidence] : "",
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <>
      {backToResults && (
        <Button variant="quiet" size="sm" className="mb-3" onClick={backToResults}>
          Back to results
        </Button>
      )}
      <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">{n.title}</h2>
      <p className="mb-3.5 mt-1.5 text-[13px] text-muted">{meta}</p>
      {!n.owner && n.review && (
        <div className="-mt-1.5 mb-3.5 rounded-md border border-line p-2.5 text-[13px]" data-testid="card-review" role="status">
          {n.review === "analysing" ? (
            <p className="flex items-center gap-2 text-muted">
              <Spinner /> The model is filling the card. You can leave this page: the note is saved.
            </p>
          ) : (
            <>
              <p className="text-muted">
                {n.review === "check"
                  ? "The model filled this card. Check it, then confirm."
                  : "The model did not answer, so the card is a basic one. Edit it, or keep it as it is."}
              </p>
              {cardError && (
                <p role="alert" className="mt-1.5 text-danger">
                  {cardError}
                </p>
              )}
              <div className="mt-2 flex gap-2">
                <Button size="sm" onClick={() => void confirmCard()} disabled={confirmingCard}>
                  {confirmingCard && <Spinner />}
                  {n.review === "check" ? "Looks good" : "Keep it"}
                </Button>
                <Button variant="quiet" size="sm" onClick={onEdit} disabled={confirmingCard}>
                  Edit
                </Button>
              </div>
            </>
          )}
        </div>
      )}
      {n.owner && (
        <p className="-mt-1.5 mb-3.5 text-[13px] text-ok" data-testid="shared-by">
          Shared with you by {n.owner_name ?? n.owner}. You can read it, only they can change it.
        </p>
      )}
      {!n.owner && n.shared_with.length > 0 && (
        <p className="-mt-1.5 mb-3.5 text-[13px] text-muted">
          Shared with {n.shared_with.map((id) => others.find((a) => a.id === id)?.name ?? id).join(", ")}.
        </p>
      )}
      <p className="whitespace-pre-wrap text-[16px] leading-[1.6] [overflow-wrap:anywhere]">{n.text}</p>
      {n.attribute && (
        <p className="mt-3 text-[13px] text-muted">
          {n.attribute}: {n.value}
        </p>
      )}

      <h3 className="mb-2 mt-[22px] text-[13px] font-semibold text-muted">Themes and people</h3>
      <ul className="m-0 flex list-none flex-wrap gap-1.5 p-0">
        {n.themes.map((t) => (
          <li key={t}>
            <Chip
              dot={tokenColor(familyToken(familyOfTheme(t)))}
              selected={picked("theme", t)}
              onToggle={() => onTopic({ kind: "theme", value: t })}
              title="Highlight the notes with this theme"
            >
              {themeLabel(t)}
            </Chip>
          </li>
        ))}
        {n.entities.map((e) => (
          <li key={e.name}>
            <Chip
              selected={picked("entity", e.name)}
              onToggle={() => onEntity(e)}
              title={`Highlight the notes that mention ${e.name} and open its page (${CATEGORY[e.category] ?? e.category})`}
            >
              {e.name}
            </Chip>
          </li>
        ))}
      </ul>

      <h3 className="mb-1 mt-[22px] text-[13px] font-semibold text-muted">
        {n.neighbors.length
          ? `Linked to ${n.neighbors.length} note${n.neighbors.length > 1 ? "s" : ""}`
          : "No link yet"}
      </h3>
      <LinkGroups links={n.neighbors} onOpen={onOpen} />

      <p className="mt-[18px] text-[13px] text-muted">
        Written on {dateLabel(n.written_on)} · tone: {FEELING[n.feeling.label] ?? n.feeling.label}
      </p>

      <div className="mt-3 border-t border-line pt-3">
        {n.owner ? (
          <p className="text-[13px] text-muted">Read-only: this note belongs to {n.owner_name ?? n.owner}.</p>
        ) : confirming ? (
          <div role="alertdialog" aria-label="Delete this note?">
            <p className="text-[13px] text-muted">
              Delete this note? Its links disappear. The file is kept in the trash folder of the vault.
            </p>
            {deleteError && (
              <p role="alert" className="mt-2 text-danger">
                {deleteError}
              </p>
            )}
            <div className="mt-2 flex gap-2">
              <Button variant="danger" size="sm" onClick={() => void remove()} disabled={deleting}>
                {deleting && <Spinner />}
                Delete the note
              </Button>
              <Button variant="quiet" size="sm" onClick={() => setConfirming(false)} disabled={deleting}>
                Keep it
              </Button>
            </div>
          </div>
        ) : (
          <div className="flex gap-2">
            <Button variant="quiet" size="sm" onClick={onEdit}>
              Edit
            </Button>
            <Button variant="ghost" size="sm" onClick={() => setConfirming(true)}>
              Delete
            </Button>
          </div>
        )}
      </div>
    </>
  );
}
