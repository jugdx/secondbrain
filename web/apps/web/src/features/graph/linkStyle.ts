import type { LinkQuality, LinkTier } from "@brain/api";

/**
 * How a link looks: only its strength shows in the graph (thickness and opacity), one tier from weak to extreme.
 * What the link is made of (a thing in common, a theme, a similar meaning) is told on hover and in the note panel.
 */
export interface TierStyle {
  id: LinkTier;
  label: string;
  hint: string;
  /** Line width in the graph (px at zoom 1). */
  width: number;
  /** Opacity of the line at rest. */
  alpha: number;
  /** Pull between the two notes in the layout, so that faint links do not shape the map. */
  pull: number;
  /** Rest length of the link in the layout. */
  distance: number;
}

export const LINK_TIERS: readonly LinkTier[] = ["extreme", "strong", "medium", "weak"];

export const TIER_STYLES: Record<LinkTier, TierStyle> = {
  extreme: { id: "extreme", label: "Extreme", hint: "9+ points: several independent things in common", width: 2.4, alpha: 0.62, pull: 0.5, distance: 34 },
  strong: { id: "strong", label: "Strong", hint: "6 to 9 points: for example a person and a theme in common", width: 1.6, alpha: 0.42, pull: 0.3, distance: 48 },
  medium: { id: "medium", label: "Medium", hint: "3.5 to 6 points: one solid thing, or several light ones", width: 1, alpha: 0.26, pull: 0.1, distance: 70 },
  weak: { id: "weak", label: "Weak", hint: "2 to 3.5 points: one light thing in common", width: 0.6, alpha: 0.13, pull: 0.015, distance: 100 },
};

const LINK_RGB = [150, 165, 210] as const;

export const rgba = (alpha: number) =>
  `rgba(${LINK_RGB[0]},${LINK_RGB[1]},${LINK_RGB[2]},${Math.min(1, Math.max(0, alpha)).toFixed(3)})`;

export const tierOf = (l: { tier?: LinkTier }): LinkTier => l.tier ?? "medium";

/** Quality of a link from older servers or fixtures that do not send it. */
export const qualityOf = (l: { quality?: LinkQuality }): LinkQuality => l.quality ?? "fact";

const QUALITY: Record<LinkQuality, string> = {
  fact: "Written in the notes",
  theme: "Same theme",
  meaning: "Similar meaning (AI guess)",
};

const RULES: Record<string, string> = {
  entity: "people and things",
  theme: "themes",
  semantic: "similar meaning",
  replaces: "update",
  time: "dates",
};

/** Tooltip of a link: its tier, its score, the points per rule and what kind of link it is. */
export function linkTitle(l: { quality?: LinkQuality; tier?: LinkTier; score?: number; points?: Record<string, number> }): string {
  const pts = Object.entries(l.points ?? {})
    .map(([r, p]) => `${RULES[r] ?? r} ${p.toFixed(1)}`)
    .join(", ");
  return `${TIER_STYLES[tierOf(l)].label}${l.score != null ? `, ${l.score.toFixed(1)} points` : ""}${pts ? ` (${pts})` : ""}. ${QUALITY[qualityOf(l)]}`;
}
