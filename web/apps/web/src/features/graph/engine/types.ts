import type { LinkTier, RawGraph } from "@brain/api";

/** What the engine needs to know to draw, read again on every frame (never copied). */
export interface EngineView {
  selectedId: string | null;
  /** Highlighted notes (neighbours of the selection, results, family); null: everything has the same level. */
  focus: ReadonlySet<string> | null;
  /** Notes whose title is always shown (first results). */
  labelIds: ReadonlySet<string>;
  /** Link tiers switched off in the legend: those links are not drawn. */
  hiddenTiers: ReadonlySet<LinkTier>;
}

/** Margins taken by the interface (top bar, panel): framing targets the rest of the screen. */
export interface Insets {
  top: number;
  right: number;
  bottom: number;
}

export interface EngineDeps {
  el: HTMLElement;
  getView: () => EngineView;
  getInsets: () => Insets;
  onSelect: (id: string | null) => void;
}

export interface GraphEngine {
  /** Updates the data, keeping the position of the notes that are already there. */
  setData: (graph: RawGraph) => void;
  /** Call when EngineView changes while the data does not. */
  refresh: () => void;
  /** Frames these notes (or the whole network if null). */
  fit: (ids: readonly string[] | null) => void;
  fly: (id: string) => void;
  resize: (w: number, h: number) => void;
  destroy: () => void;
}

export const nodeRadius = (degree: number) => 3.2 + Math.sqrt(degree) * 1.5;

export const escapeHtml = (s: string) =>
  s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c] ?? c);
