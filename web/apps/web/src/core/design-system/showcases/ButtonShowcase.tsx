import { Button, IconButton } from "@brain/ui";
import { Showcase } from "../Showcase";

export function ButtonShowcase() {
  return (
    <Showcase
      id="button"
      title="Button"
      description="One main action per screen (light on dark). The other variants step back behind it."
    >
      <div className="flex flex-wrap items-center gap-3">
        <Button>Add</Button>
        <Button variant="secondary">Cancel</Button>
        <Button variant="quiet">Cancel</Button>
        <Button variant="ghost">Back</Button>
        <Button variant="danger">Delete</Button>
        <Button disabled>Disabled</Button>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button size="sm">Small</Button>
        <IconButton label="Close">×</IconButton>
      </div>
    </Showcase>
  );
}
