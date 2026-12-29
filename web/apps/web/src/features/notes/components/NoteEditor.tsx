import { useState } from "react";
import { isApiError, type Card, type RawNote } from "@brain/api";
import { Button, Spinner, TextArea } from "@brain/ui";
import { api } from "../../../core/api";
import { dateLabel, isValidPartialDate } from "../../../lib/format";
import { useLinkPreview } from "../../compose/model/useLinkPreview";
import { ReviewCard } from "../../compose/components/ReviewCard";
import { LinkGroups } from "../../graph/components/LinkGroups";
import { useBrain } from "../../graph/model/BrainProvider";

const MAX_TEXT = 6000;

/** The card of a note as the form edits it (the neighbours and the id are not part of it). */
const cardOf = (n: RawNote): Card => ({
  title: n.title,
  kind: n.kind,
  event_date: n.event_date,
  date_uncertain: n.date_uncertain,
  confidence: n.confidence,
  entities: n.entities,
  themes: n.themes,
  keywords: n.keywords,
  feeling: n.feeling,
  status: n.status,
  shared_with: n.shared_with,
  ...(n.attribute ? { attribute: n.attribute } : {}),
  ...(n.value ? { value: n.value } : {}),
});

interface NoteEditorProps {
  note: RawNote;
  onCancel: () => void;
  onSaved: () => void | Promise<void>;
}

/**
 * Edits the text and the card of a saved note. A new text goes back through the model, which refills the whole card
 * (⌘↵ analyses, then ⌘↵ saves); the links it would have are recomputed as the card changes.
 */
export function NoteEditor({ note, onCancel, onSaved }: NoteEditorProps) {
  const { graph } = useBrain();
  const [text, setText] = useState(note.text);
  const [card, setCard] = useState<Card>(() => cardOf(note));
  const [analysedText, setAnalysedText] = useState(note.text.trim());
  const [analysing, setAnalysing] = useState(false);
  const [warning, setWarning] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [force, setForce] = useState(false);
  const [canForce, setCanForce] = useState(false);
  const [links, setLinks] = useLinkPreview(card, text, note.written_on, true, note.id);
  if (!graph) return null;

  const stale = text.trim() !== analysedText;
  const busy = analysing || saving;
  const edit = (patch: Partial<Card>) => setCard((c) => ({ ...c, ...patch }));

  const fail = (e: unknown) => {
    if (isApiError(e) && e.status === 401) return; // the session asks for the token again
    setError(e instanceof Error ? e.message : "Something went wrong.");
    setCanForce(isApiError(e) && e.canForce);
  };

  /** The model reads the new text again and refills the card (the writing date stays the one of the note). */
  const analyse = async (forced = force) => {
    const trimmed = text.trim();
    if (!trimmed) return setError("The note cannot be empty.");
    setAnalysing(true);
    setError("");
    setCanForce(false);
    try {
      const r = await api.notes.preview({ text: trimmed, date: note.written_on, force: forced, id: note.id });
      setWarning(r.warning);
      // when the model does not answer, the card is kept as it is rather than replaced by an empty one
      if (!r.warning) {
        setCard((c) => ({ ...r.card, shared_with: c.shared_with ?? [] }));
        setLinks(r.links);
      }
      setText(trimmed);
      setAnalysedText(trimmed);
    } catch (e) {
      fail(e);
    } finally {
      setAnalysing(false);
    }
  };

  const save = async (forced = force) => {
    if (!text.trim()) return setError("The note cannot be empty.");
    if (!isValidPartialDate(card.event_date.trim()))
      return setError("The date must look like YYYY-MM-DD, YYYY-MM or YYYY.");
    setSaving(true);
    setError("");
    try {
      await api.notes.update({
        id: note.id,
        text: text.trim(),
        card: { ...card, event_date: card.event_date.trim() },
        force: forced,
      });
      await onSaved();
    } catch (e) {
      fail(e);
      setSaving(false);
    }
  };

  const submit = (forced = force) => void (stale ? analyse(forced) : save(forced));

  return (
    <div
      onKeyDown={(e) => {
        if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !busy) {
          e.preventDefault();
          submit();
        }
      }}
    >
      <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">Edit the note</h2>
      <p className="mb-3 mt-1 text-[13px] text-muted">
        Written on {dateLabel(note.written_on)}: that date does not change.
      </p>
      <TextArea
        prose
        aria-label="Note"
        className="min-h-[120px]"
        maxLength={MAX_TEXT}
        value={text}
        readOnly={analysing}
        onChange={(e) => setText(e.target.value)}
      />
      <div className={`mt-5 ${analysing || stale ? "opacity-50" : ""}`}>
        {warning && <p className="mb-3 text-warn">{warning}</p>}
        {stale && (
          <p className="mb-3 text-[13px] text-muted">The text changed: analyse again to refresh the whole card.</p>
        )}
        <ReviewCard card={card} vocab={graph.vocab} onChange={edit} />
        <h3 className="mb-1 mt-[22px] text-[13px] font-semibold text-muted">
          {links.length
            ? `Will link to ${links.length} note${links.length > 1 ? "s" : ""}`
            : "No link with other notes"}
        </h3>
        <LinkGroups links={links} />
      </div>

      {error && (
        <p role="alert" className="mt-3 text-danger">
          {error}
        </p>
      )}
      <div className="mt-5 flex items-center justify-end gap-2">
        {canForce && (
          <Button
            variant="quiet"
            onClick={() => {
              setForce(true);
              submit(true);
            }}
          >
            Save anyway
          </Button>
        )}
        {stale && !analysing && (
          <Button variant="ghost" onClick={() => void save()} disabled={busy} title="Keep the card as it is">
            Save without analysing
          </Button>
        )}
        <Button variant="quiet" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <Button onClick={() => submit()} disabled={busy}>
          {busy && <Spinner />}
          {analysing ? "Analysing, 10 to 20 seconds…" : stale ? "Analyse again" : "Save changes"}
          <kbd className="ml-1 text-[12px] font-normal opacity-60">⌘↵</kbd>
        </Button>
      </div>
    </div>
  );
}
