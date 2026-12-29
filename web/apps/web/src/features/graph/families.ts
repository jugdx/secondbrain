import type { RawNode } from "@brain/api";

/**
 * Theme families: they group the 24 themes of the server into a few readable colours.
 * The colour of each family is the token `--color-fam-<id>` of @brain/ui (src/theme.css).
 */
export interface Family {
  id: string;
  label: string;
  themes: string[];
}

export const FAMILIES: Family[] = [
  { id: "kids", label: "Kids and family", themes: ["children", "sleep", "screens", "family"] },
  { id: "health", label: "Health", themes: ["health"] },
  { id: "leisure", label: "Leisure and ideas", themes: ["gifts", "ideas", "leisure", "reading", "sport"] },
  { id: "travel", label: "Vehicles and travel", themes: ["vehicles", "travel"] },
  { id: "home", label: "Home and daily life", themes: ["home", "renovation", "garden", "cooking", "neighborhood"] },
  { id: "tech", label: "Computing", themes: ["computing", "homelab"] },
  { id: "work", label: "Work", themes: ["career", "team"] },
  { id: "money", label: "Money and paperwork", themes: ["finances", "admin"] },
  { id: "clothing", label: "Clothing", themes: ["clothing"] },
  { id: "other", label: "Other", themes: [] },
];

const OTHER = FAMILIES[FAMILIES.length - 1]!;
const BY_THEME = new Map(FAMILIES.flatMap((f) => f.themes.map((t) => [t, f] as const)));

export const familyOfTheme = (theme: string): Family => BY_THEME.get(theme) ?? OTHER;

/** A note takes the colour of the family of its first theme. */
export const familyOf = (node: Pick<RawNode, "themes">): Family => {
  const first = node.themes[0];
  return first ? familyOfTheme(first) : OTHER;
};

export const familyToken = (f: Family) => `fam-${f.id}`;
