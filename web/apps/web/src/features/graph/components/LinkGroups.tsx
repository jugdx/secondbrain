import type { LinkTier } from "@brain/api";
import { ListRow } from "@brain/ui";
import { whyList } from "../../../lib/format";
import { LINK_TIERS, TIER_STYLES, linkTitle, tierOf } from "../linkStyle";
import { LinkSample } from "./LinkSample";

export interface LinkItem {
  id: string;
  title: string;
  why: string[];
  tier?: LinkTier;
  score?: number;
  points?: Record<string, number>;
}

interface LinkGroupsProps {
  links: readonly LinkItem[];
  /** Makes the rows clickable (the note panel); the preview of a draft has none. */
  onOpen?: (id: string) => void;
}

/** Links grouped by tier, strongest first. Every group folds; only the strongest one starts open. */
export function LinkGroups({ links, onOpen }: LinkGroupsProps) {
  return LINK_TIERS.map((tier) => ({ tier, group: links.filter((l) => tierOf(l) === tier) }))
    .filter(({ group }) => group.length > 0)
    .map(({ tier, group }, i) => (
      <details key={tier} open={i === 0} className="mt-2">
        <summary className="cursor-pointer py-1 text-[13px] text-muted hover:text-text">
          <span title={TIER_STYLES[tier].hint}>
            {TIER_STYLES[tier].label} <small className="text-faint">{group.length}</small>
          </span>
        </summary>
        <ul>
          {group.map((v) => (
            <ListRow
              key={v.id}
              title={v.title}
              onClick={onOpen && (() => onOpen(v.id))}
              subtitle={
                <>
                  {whyList(v.why)}
                  <span className="ml-1.5" title={linkTitle(v)}>
                    <LinkSample tier={tierOf(v)} />
                  </span>
                </>
              }
            />
          ))}
        </ul>
      </details>
    ));
}
