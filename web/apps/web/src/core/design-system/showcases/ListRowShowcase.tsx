import { ListRow } from "@brain/ui";
import { Showcase } from "../Showcase";

export function ListRowShowcase() {
  return (
    <Showcase
      id="listrow"
      title="ListRow"
      description="Serif title, reason in grey below. Clickable when given an onClick."
    >
      <ul className="max-w-md">
        <ListRow
          title="Noël : un circuit de train en bois pour Noé"
          subtitle="In common: Noé / Same theme: gifts"
          onClick={() => undefined}
        />
        <ListRow title="Third quiet night in a row" subtitle="Same theme: sleep" onClick={() => undefined} />
        <ListRow title="Row without an action" subtitle="Preview only" />
      </ul>
    </Showcase>
  );
}
