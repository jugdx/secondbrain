import { IconButton, ListRow, Panel } from "@brain/ui";
import { PANEL_POSITION } from "../../../components/layout/panelClasses";
import { searchWhyLabel } from "../../../lib/labels";
import { useBrain } from "../../graph/model/BrainProvider";

interface ResultsPanelProps {
  onOpen: (id: string) => void;
  onClose: () => void;
}

export function ResultsPanel({ onOpen, onClose }: ResultsPanelProps) {
  const { search } = useBrain();
  if (!search) return null;
  const n = search.results.length;

  return (
    <Panel className={PANEL_POSITION} aria-live="polite">
      <IconButton label="Close" onClick={onClose} className="absolute right-2 top-2.5">
        ×
      </IconButton>
      {search.plan && <p className="mb-1.5 pr-10 text-[13px] text-muted">Understood: {search.plan}</p>}
      {n ? (
        <>
          <h2 className="text-xl font-semibold leading-tight tracking-tight">{n === 1 ? "1 note" : `${n} notes`}</h2>
          <ul className="mt-2">
            {search.results.map((r) => (
              <ListRow key={r.id} title={r.title} subtitle={searchWhyLabel(r.why)} onClick={() => onOpen(r.id)} />
            ))}
          </ul>
        </>
      ) : (
        <>
          <p className="my-1.5 text-[16px] leading-snug">
            {search.message ?? "Nothing in your notes about that."}
          </p>
          <p className="text-[13px] text-muted">Rephrase it, or add a note on this subject.</p>
        </>
      )}
    </Panel>
  );
}
