import { IconButton, ListRow, Panel } from "@brain/ui";
import type { ReviewState } from "@brain/api";
import { PANEL_POSITION } from "../../../components/layout/panelClasses";
import { dateLabel } from "../../../lib/format";
import { useBrain } from "../../graph/model/BrainProvider";
import { pileOf } from "../model/pile";

const STATE: Record<Exclude<ReviewState, "">, string> = {
  analysing: "preparing the card…",
  check: "card to check",
  failed: "the model did not answer",
};

interface PilePanelProps {
  onOpen: (id: string) => void;
  onClose: () => void;
}

/** The notes saved quickly: open one to read the card the model filled, then confirm or correct it. */
export function PilePanel({ onOpen, onClose }: PilePanelProps) {
  const { graph } = useBrain();
  const pile = graph ? pileOf(graph.nodes) : [];
  return (
    <Panel className={PANEL_POSITION} aria-label="To check" aria-live="polite">
      <IconButton label="Close" onClick={onClose} className="absolute right-2 top-2.5">
        ×
      </IconButton>
      <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">To check</h2>
      {pile.length ? (
        <>
          <p className="mb-1 mt-1 text-[13px] text-muted">
            The model filled these cards after you saved the notes. Open one, check it, then confirm.
          </p>
          <ul className="mt-2">
            {pile.map((n) => (
              <ListRow
                key={n.id}
                title={n.title}
                subtitle={`${dateLabel(n.written_on)} · ${STATE[n.review as Exclude<ReviewState, "">]}`}
                onClick={() => onOpen(n.id)}
              />
            ))}
          </ul>
        </>
      ) : (
        <p className="mt-2 text-[13px] text-muted">Nothing to check: every card is confirmed.</p>
      )}
    </Panel>
  );
}
