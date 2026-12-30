import type { KeyboardEvent } from "react";
import { Button, IconButton, Panel, Spinner, TextArea } from "@brain/ui";
import { PANEL_POSITION } from "../../../components/layout/panelClasses";
import { LinkGroups } from "../../graph/components/LinkGroups";
import { useBrain } from "../../graph/model/BrainProvider";
import { useCompose } from "../model/useCompose";
import { ReviewCard } from "./ReviewCard";

interface ComposePanelProps {
  open: boolean;
  onClose: () => void;
  /** The note is saved with its reviewed card: the caller reloads the network and opens the note. */
  onSaved: (id: string) => void | Promise<void>;
  /** The note is saved as it is, the card comes later: the caller reloads the network. */
  onQuickSaved: (id: string) => void | Promise<void>;
}

const MAX_TEXT = 6000;

/**
 * Adding a note in one panel next to the network: the text on top. "Add" (⌘↵) saves it at once and the model fills the card
 * afterwards; "Fill the card first" runs the model now and shows the card under the text to check it before saving.
 * Closing the panel keeps the draft.
 */
export function ComposePanel({ open, onClose, onSaved, onQuickSaved }: ComposePanelProps) {
  const { graph } = useBrain();
  const c = useCompose(graph?.today ?? "", onSaved, onQuickSaved);
  if (!open || !graph) return null;

  const analysing = c.step === "analysing";
  const reviewing = c.card !== null;
  const onKey = (e: KeyboardEvent) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      if (!analysing && !c.saving) c.submit();
    } else if (e.key === "Escape") {
      e.stopPropagation();
      onClose();
    }
  };

  const action = analysing
    ? "Analysing, 10 to 20 seconds…"
    : !reviewing
      ? "Add"
      : c.stale
        ? "Analyse again"
        : "Add to the network";

  return (
    <Panel
      className={`${PANEL_POSITION} flex flex-col !p-0 max-desk:!max-h-[88dvh]`}
      aria-label="New note"
      onKeyDown={onKey}
    >
      <div className="flex-1 overflow-auto p-[18px]">
        <IconButton label="Close" onClick={onClose} className="absolute right-2 top-2.5">
          ×
        </IconButton>
        <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">New note</h2>
        <p className="mb-3 mt-1 text-[13px] text-muted">
          Write as you think (in French for now). The note is saved at once. The model fills its card in the background and you
          check it later from the To check pile.
        </p>
        <TextArea
          prose
          autoFocus
          aria-label="Note"
          className={reviewing ? "min-h-[96px]" : "min-h-[170px]"}
          maxLength={MAX_TEXT}
          placeholder="E.g. Ce soir Noé a joué à un jeu de pirates, il a posé plein de questions."
          value={c.text}
          readOnly={analysing}
          onChange={(e) => c.setText(e.target.value)}
        />

        {c.error && (
          <p role="alert" className="mt-3 text-danger">
            {c.error.message}
          </p>
        )}

        {reviewing && c.card && (
          <section className={`mt-5 ${analysing || c.stale ? "opacity-50" : ""}`} aria-label="Card">
            {c.warning && <p className="mb-3 text-warn">{c.warning}</p>}
            {c.stale && (
              <p className="mb-3 text-[13px] text-muted">The text changed: analyse again to refresh the card.</p>
            )}
            <ReviewCard card={c.card} vocab={graph.vocab} onChange={c.edit} />
            <h3 className="mb-1 mt-[22px] text-[13px] font-semibold text-muted">
              {c.links.length
                ? `Will link to ${c.links.length} note${c.links.length > 1 ? "s" : ""}`
                : "No link with existing notes yet"}
            </h3>
            <LinkGroups links={c.links} />
          </section>
        )}
      </div>

      <div className="flex items-center justify-end gap-2 border-t border-line p-3">
        {c.error?.canForce && (
          <Button variant="quiet" onClick={c.forceSubmit}>
            Save anyway
          </Button>
        )}
        {c.text && !c.saving && (
          <Button variant="ghost" onClick={c.reset} disabled={analysing} title="Throw the draft away">
            Discard
          </Button>
        )}
        {!reviewing && (
          <Button
            variant="quiet"
            onClick={() => void c.analyse()}
            disabled={analysing || c.saving || !c.text.trim()}
            title="Run the model now and check the card before saving"
          >
            Fill the card first
          </Button>
        )}
        <Button onClick={c.submit} disabled={analysing || c.saving || !c.text.trim()}>
          {(analysing || c.saving) && <Spinner />}
          {action}
          <kbd className="ml-1 text-[12px] font-normal opacity-60">⌘↵</kbd>
        </Button>
      </div>
    </Panel>
  );
}
