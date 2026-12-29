import type { LinkTier } from "@brain/api";
import { TIER_STYLES, rgba } from "../linkStyle";

/** A short piece of line drawn like a link of this tier in the graph. */
export function LinkSample({ tier, width = 30 }: { tier: LinkTier; width?: number }) {
  const t = TIER_STYLES[tier];
  return (
    <svg aria-hidden="true" width={width} height="8" viewBox={`0 0 ${width} 8`} className="inline-block flex-none align-middle">
      <line x1="1" y1="4" x2={width - 1} y2="4" stroke={rgba(0.35 + t.alpha)} strokeWidth={0.9 + t.width * 0.9} />
    </svg>
  );
}
