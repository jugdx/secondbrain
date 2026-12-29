import { Panel } from "@brain/ui";
import { Showcase } from "../Showcase";

export function PanelShowcase() {
  return (
    <Showcase
      id="panel"
      title="Panel"
      description="Translucent surface laid over the network: the card of a note, the results of a search."
    >
      <Panel className="max-w-sm">
        <h3 className="text-xl font-semibold tracking-tight">A note</h3>
        <p className="mt-1 text-[13px] text-muted">12 December 2026, observation</p>
        <p className="mt-3 text-[16px] leading-[1.6]">
          Ce soir Noé a joué à un jeu de pirates.
        </p>
      </Panel>
    </Showcase>
  );
}
