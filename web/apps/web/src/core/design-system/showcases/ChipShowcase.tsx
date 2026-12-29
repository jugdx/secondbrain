import { useState } from "react";
import { Chip, tokenColor } from "@brain/ui";
import { Showcase } from "../Showcase";

export function ChipShowcase() {
  const [on, setOn] = useState(true);
  return (
    <Showcase
      id="chip"
      title="Chip"
      description="A label (theme, person) or a toggle button when it is used to choose."
    >
      <div className="flex flex-wrap gap-2">
        <Chip>Noé</Chip>
        <Chip dot={tokenColor("fam-kids")}>sleep</Chip>
        <Chip dot={tokenColor("fam-health")} selected={on} onToggle={() => setOn(!on)}>
          health (clickable)
        </Chip>
      </div>
    </Showcase>
  );
}
