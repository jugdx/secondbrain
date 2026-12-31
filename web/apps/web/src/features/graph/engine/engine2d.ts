import ForceGraph, { type LinkObject, type NodeObject } from "force-graph";
import type { RawGraph, RawLink, RawNode } from "@brain/api";
import { tokenColor } from "@brain/ui";
import { whyList } from "../../../lib/format";
import { familyOf, familyToken } from "../families";
import { TIER_STYLES, linkTitle, qualityOf, rgba, tierOf } from "../linkStyle";
import { escapeHtml, nodeRadius, type EngineDeps, type GraphEngine } from "./types";

type GNode = NodeObject & RawNode;
type GLink = LinkObject<GNode> & Pick<RawLink, "weight" | "why" | "quality" | "tier">;

const TAU = Math.PI * 2;
const ACTIVE = new Set(["open", "in_progress"]);
const MAX_ZOOM_ON_FIT = 1.9;

const linkEnd = (x: unknown): string => (typeof x === "object" && x ? String((x as GNode).id) : String(x));

export function createEngine2d({ el, getView, getInsets, onSelect }: EngineDeps): GraphEngine {
  let hover: string | null = null;
  let fitted = false;

  const colors = new Map<string, { solid: string; glow: string; clear: string }>();
  const colorsOf = (n: GNode) => {
    const token = familyToken(familyOf(n));
    let c = colors.get(token);
    if (!c) {
      c = { solid: tokenColor(token), glow: tokenColor(token, 0.34), clear: tokenColor(token, 0) };
      colors.set(token, c);
    }
    return c;
  };
  const ink = tokenColor("ink");
  const textColor = tokenColor("text");
  const ringColor = tokenColor("text", 0.85);

  function drawNode(n: GNode, ctx: CanvasRenderingContext2D, k: number) {
    const x = n.x;
    const y = n.y;
    if (x === undefined || y === undefined || !Number.isFinite(x) || !Number.isFinite(y)) return;
    const view = getView();
    const r = nodeRadius(n.degree);
    const col = colorsOf(n);
    const dim = view.focus !== null && !view.focus.has(n.id);

    ctx.globalAlpha = dim ? 0.12 : 1;
    const halo = ctx.createRadialGradient(x, y, r * 0.3, x, y, r * 2.6);
    halo.addColorStop(0, col.glow);
    halo.addColorStop(1, col.clear);
    ctx.fillStyle = halo;
    ctx.beginPath();
    ctx.arc(x, y, r * 2.6, 0, TAU);
    ctx.fill();
    ctx.fillStyle = col.solid;
    ctx.beginPath();
    ctx.arc(x, y, r, 0, TAU);
    ctx.fill();

    if (ACTIVE.has(n.status)) {
      // ring: the subject is still open
      ctx.strokeStyle = ringColor;
      ctx.lineWidth = 1.1 / k;
      ctx.beginPath();
      ctx.arc(x, y, r + 2.2 / k + 1, 0, TAU);
      ctx.stroke();
    }
    if (n.owner) {
      // dashed ring: the note belongs to another account and was shared with you
      ctx.strokeStyle = ringColor;
      ctx.lineWidth = 1.1 / k;
      ctx.setLineDash([2.5 / k, 2.5 / k]);
      ctx.beginPath();
      ctx.arc(x, y, r + 5.5 / k + 1, 0, TAU);
      ctx.stroke();
      ctx.setLineDash([]);
    }
    if (n.id === view.selectedId) {
      // selection: a wider, thicker ring in the colour of the node, so it cannot be mistaken for the thin white
      // "still open" ring right next to the node
      ctx.strokeStyle = col.solid;
      ctx.lineWidth = 3 / k;
      ctx.beginPath();
      ctx.arc(x, y, r + 9 / k + 1, 0, TAU);
      ctx.stroke();
    }

    ctx.globalAlpha = 1;
  }

  const linkColor = (l: GLink) => {
    const { selectedId, focus } = getView();
    const a = linkEnd(l.source);
    const b = linkEnd(l.target);
    if (selectedId && (a === selectedId || b === selectedId)) return tokenColor("text", 0.3 + TIER_STYLES[l.tier].alpha);
    if (focus && !(focus.has(a) && focus.has(b))) return rgba(0.025);
    return rgba(TIER_STYLES[l.tier].alpha);
  };
  const linkWidth = (l: GLink) => {
    const { selectedId } = getView();
    const sel = selectedId && (linkEnd(l.source) === selectedId || linkEnd(l.target) === selectedId);
    return TIER_STYLES[l.tier].width * (sel ? 1.8 : 1);
  };

  // Titles are drawn after every link and every note, so that no note ever covers a title. The title under the
  // pointer or of the selection comes last and has a backdrop: it stays readable over the busiest area.
  function drawLabels(ctx: CanvasRenderingContext2D, k: number) {
    const view = getView();
    const fontSize = Math.max(11 / k, 3.2);
    ctx.font = `500 ${fontSize}px "Geist Variable", system-ui, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    ctx.lineJoin = "round";
    // Boxes of the titles already drawn: a title that would touch one of them is not drawn (the most linked notes go first).
    const taken: { x0: number; y0: number; x1: number; y1: number }[] = [];
    const free = (x0: number, y0: number, x1: number, y1: number) =>
      !taken.some((b) => x0 < b.x1 && x1 > b.x0 && y0 < b.y1 && y1 > b.y0);
    const draw = (n: GNode, strong: boolean) => {
      if (n.x === undefined || n.y === undefined || !Number.isFinite(n.x) || !Number.isFinite(n.y)) return;
      const dim = view.focus !== null && !view.focus.has(n.id);
      const t = n.title.length > (strong ? 90 : 46) ? `${n.title.slice(0, strong ? 89 : 45)}…` : n.title;
      const y = n.y + nodeRadius(n.degree) + 4 / k;
      const half = ctx.measureText(t).width / 2 + 3 / k;
      if (!strong && !free(n.x - half, y, n.x + half, y + fontSize)) return;
      if (!strong) taken.push({ x0: n.x - half, y0: y, x1: n.x + half, y1: y + fontSize });
      ctx.globalAlpha = dim && !strong ? 0.2 : 1;
      if (strong) {
        const w = ctx.measureText(t).width;
        const pad = 4 / k;
        ctx.fillStyle = tokenColor("ink", 0.88);
        ctx.beginPath();
        ctx.roundRect(n.x - w / 2 - pad, y - pad * 0.6, w + 2 * pad, fontSize + pad * 1.4, 4 / k);
        ctx.fill();
      }
      ctx.lineWidth = 3 / k;
      ctx.strokeStyle = ink;
      ctx.strokeText(t, n.x, y);
      ctx.fillStyle = textColor;
      ctx.fillText(t, n.x, y);
    };
    const priority = new Set([view.selectedId, hover]);
    // the selection and the hovered note always show their title, so their boxes are reserved first
    for (const id of priority) {
      const n = id ? fg.graphData().nodes.find((x) => x.id === id) : null;
      if (!n || n.x === undefined || n.y === undefined) continue;
      const t = n.title.length > 90 ? `${n.title.slice(0, 89)}…` : n.title;
      const y = n.y + nodeRadius(n.degree) + 4 / k;
      const half = ctx.measureText(t).width / 2 + 3 / k;
      taken.push({ x0: n.x - half, y0: y, x1: n.x + half, y1: y + fontSize });
    }
    const shown = fg
      .graphData()
      .nodes.filter((n) => {
        if (priority.has(n.id)) return false;
        const dim = view.focus !== null && !view.focus.has(n.id);
        return (view.selectedId === null && view.labelIds.has(n.id)) || (k > 2.6 && !dim && n.degree >= 4) || (k > 4.5 && !dim);
      })
      .sort((a, b) => b.degree - a.degree);
    for (const n of shown) draw(n, false);
    for (const id of priority) {
      const n = id ? fg.graphData().nodes.find((x) => x.id === id) : null;
      if (n) draw(n, true);
    }
    ctx.globalAlpha = 1;
  }

  const fg = new ForceGraph<GNode, GLink>(el)
    .width(el.clientWidth)
    .height(el.clientHeight)
    .backgroundColor("rgba(0,0,0,0)")
    .autoPauseRedraw(false)
    .nodeRelSize(1)
    .nodeLabel(() => "")
    .linkLabel((l) => `<b>${escapeHtml(linkTitle(l))}</b><br/>${escapeHtml(whyList(l.why))}`)
    .nodeCanvasObject(drawNode)
    .onRenderFramePost((ctx, k) => drawLabels(ctx, k))
    .nodePointerAreaPaint((n, color, ctx) => {
      if (n.x === undefined || n.y === undefined) return;
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.arc(n.x, n.y, nodeRadius(n.degree) + 5, 0, TAU);
      ctx.fill();
    })
    .linkColor(linkColor)
    .linkWidth(linkWidth)
    .linkVisibility((l) => !getView().hiddenTiers.has(l.tier))
    .warmupTicks(80)
    .cooldownTicks(220)
    .onNodeClick((n) => onSelect(n.id))
    .onBackgroundClick(() => onSelect(null))
    .onNodeHover((n) => {
      hover = n ? n.id : null;
      el.style.cursor = n ? "pointer" : "default";
    })
    .onEngineStop(() => {
      if (!fitted) {
        fitted = true;
        fit(null);
      }
    });

  fg.d3Force("charge")?.strength(-120).distanceMax(190);
  fg.d3Force("link")
    ?.distance((l: GLink) => TIER_STYLES[l.tier].distance)
    .strength((l: GLink) => TIER_STYLES[l.tier].pull);

  function fit(ids: readonly string[] | null) {
    // Frames the wanted notes in the free area of the screen, never zooming beyond 1.9x.
    const wanted = ids ? new Set(ids) : null;
    const nodes = fg
      .graphData()
      .nodes.filter((n) => n.x !== undefined && Number.isFinite(n.x) && (!wanted || wanted.has(n.id)));
    if (!nodes.length) return;
    const xs = nodes.map((n) => n.x as number);
    const ys = nodes.map((n) => n.y as number);
    const x0 = Math.min(...xs);
    const x1 = Math.max(...xs);
    const y0 = Math.min(...ys);
    const y1 = Math.max(...ys);
    const W = el.clientWidth;
    const H = el.clientHeight;
    const { top, right, bottom } = getInsets();
    const pad = 70;
    const uw = Math.max(W - right - 2 * pad, 120);
    const uh = Math.max(H - top - bottom - 2 * pad, 120);
    const k = Math.min(uw / Math.max(x1 - x0, 1), uh / Math.max(y1 - y0, 1), MAX_ZOOM_ON_FIT);
    const ucx = (W - right) / 2;
    const ucy = top + (H - top - bottom) / 2;
    fg.centerAt((x0 + x1) / 2 + (W / 2 - ucx) / k, (y0 + y1) / 2 + (H / 2 - ucy) / k, 600);
    fg.zoom(k, 600);
  }

  return {
    setData(graph: RawGraph) {
      const old = new Map(fg.graphData().nodes.map((n) => [n.id, n]));
      const nodes = graph.nodes.map((n) => {
        const o = old.get(n.id);
        return { ...n, ...(o ? { x: o.x, y: o.y, vx: 0, vy: 0 } : {}) } as GNode;
      });
      const links = graph.links.map(
        (l) => ({ source: l.source, target: l.target, weight: l.weight, why: l.why, quality: qualityOf(l), tier: tierOf(l) }) as GLink,
      );
      fg.graphData({ nodes, links });
    },
    refresh() {
      /* the canvas is redrawn continuously (autoPauseRedraw is off) */
    },
    fit,
    fly(id) {
      const n = fg.graphData().nodes.find((x) => x.id === id);
      if (!n || n.x === undefined || n.y === undefined) return;
      fg.centerAt(n.x, n.y, 500);
      fg.zoom(Math.min(Math.max(fg.zoom(), 2.2), 4), 500);
    },
    resize(w, h) {
      fg.width(w).height(h);
    },
    destroy() {
      fg._destructor();
      el.replaceChildren();
      el.style.cursor = "default";
    },
  };
}
