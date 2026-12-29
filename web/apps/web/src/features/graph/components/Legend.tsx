import { useState } from "react";
import { cn, tokenColor } from "@brain/ui";
import { FAMILIES, familyOf, familyToken } from "../families";
import { LINK_TIERS, TIER_STYLES, tierOf } from "../linkStyle";
import { useBrain } from "../model/BrainProvider";
import { LinkSample } from "./LinkSample";

const KEY = "brain.legend";

const readOpen = () => {
  try {
    return window.localStorage.getItem(KEY) !== "closed";
  } catch {
    return true;
  }
};

/** Legend: strength of the links (click to hide a tier) and theme families (click to highlight their notes). Can be folded. */
export function Legend() {
  const { graph, families, toggleFamily, hiddenTiers, toggleTier } = useBrain();
  const [open, setOpen] = useState(readOpen);
  if (!graph) return null;

  const toggle = () => {
    setOpen(!open);
    try {
      window.localStorage.setItem(KEY, open ? "closed" : "open");
    } catch {
      /* private mode: the legend simply opens again next time */
    }
  };

  const counts = new Map<string, number>();
  graph.nodes.forEach((n) => {
    const id = familyOf(n).id;
    counts.set(id, (counts.get(id) ?? 0) + 1);
  });
  const tierCounts = new Map<string, number>();
  graph.links.forEach((l) => tierCounts.set(tierOf(l), (tierCounts.get(tierOf(l)) ?? 0) + 1));
  const emb = graph.embeddings;
  const embNote = emb?.enabled
    ? emb.error
      ? "Similar-meaning links are off: the embedding model does not answer."
      : emb.done < emb.total
        ? `Similar-meaning links: computing ${emb.done}/${emb.total}, reload to see them.`
        : ""
    : "";

  const heading = "pl-1 text-[12px] font-semibold text-faint";
  const row = "flex items-center gap-2 rounded-md py-[5px] pl-1 pr-2 text-left text-[13px] hover:text-text";

  return (
    <div className="fixed bottom-[max(12px,env(safe-area-inset-bottom))] left-3 z-10 hidden max-w-[240px] flex-col gap-2 desk:flex">
      {open && (
        <>
          <div className="flex flex-col gap-1">
            <h3 className={heading}>Links</h3>
            <nav aria-label="Link strength" className="flex flex-col gap-0.5">
              {LINK_TIERS.filter((t) => tierCounts.has(t)).map((t) => {
                const off = hiddenTiers.has(t);
                return (
                  <button
                    key={t}
                    type="button"
                    aria-pressed={!off}
                    title={`${TIER_STYLES[t].hint}. Click to ${off ? "show" : "hide"} these links.`}
                    onClick={() => toggleTier(t)}
                    className={cn(row, off ? "text-faint line-through" : "text-muted")}
                  >
                    <span className={off ? "opacity-40" : undefined}>
                      <LinkSample tier={t} />
                    </span>
                    {TIER_STYLES[t].label}
                    <small className="ml-0.5 text-faint no-underline">{tierCounts.get(t)}</small>
                  </button>
                );
              })}
              {embNote ? <p className="pl-1 text-[12px] text-faint">{embNote}</p> : null}
            </nav>
            <p className="flex items-center gap-2 pl-1 pt-1 text-[13px] text-muted" title="Status open or in progress">
              <i className="h-2.5 w-2.5 flex-none rounded-full border border-text/85" />
              Ring: still open
            </p>
          </div>
          <div className="flex flex-col gap-1 border-t border-line pt-2">
            <h3 className={heading}>Themes</h3>
            <nav aria-label="Theme families" className="flex flex-col gap-0.5">
              {FAMILIES.filter((f) => counts.has(f.id)).map((f) => {
                const on = families.has(f.id);
                return (
                  <button
                    key={f.id}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggleFamily(f.id)}
                    className={cn(row, on ? "bg-raise/90 text-text" : "text-muted")}
                  >
                    <i
                      className="h-2.5 w-2.5 flex-none rounded-full"
                      style={{ background: tokenColor(familyToken(f)) }}
                    />
                    {f.label}
                    <small className="ml-0.5 text-faint">{counts.get(f.id)}</small>
                  </button>
                );
              })}
            </nav>
          </div>
        </>
      )}
      <button
        type="button"
        aria-expanded={open}
        onClick={toggle}
        className="self-start rounded-md py-1 pl-1 pr-2 text-[12px] text-faint hover:text-text"
      >
        {open ? "Hide legend" : "Legend"}
      </button>
    </div>
  );
}
