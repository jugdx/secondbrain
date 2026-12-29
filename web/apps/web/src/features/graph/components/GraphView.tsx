import { useEffect, useLayoutEffect, useRef } from "react";
import { useToast } from "@brain/ui";
import { useBrain } from "../model/BrainProvider";
import { useFocus } from "../model/useFocus";
import type { EngineView, GraphEngine, Insets } from "../engine/types";
import { createEngine2d } from "../engine/engine2d";

interface GraphViewProps {
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  /** A panel is open: framing leaves room for it. */
  panelOpen: boolean;
}

const DESKTOP = "(min-width: 721px)";

/** The network, full screen. The engine is imperative; this component wires it to the state of the app. */
export function GraphView({ selectedId, onSelect, panelOpen }: GraphViewProps) {
  const { graph, search, hiddenTiers } = useBrain();
  const { focus, labelIds, fitIds } = useFocus(selectedId);
  const { toast } = useToast();

  const elRef = useRef<HTMLDivElement>(null);
  const engineRef = useRef<GraphEngine | null>(null);

  // The engines read these values on every frame: they are exposed through a ref instead of being recreated.
  const view = useRef<EngineView>({ selectedId, focus, labelIds, hiddenTiers });
  const latest = useRef({ graph, onSelect, panelOpen, selectedId });
  useLayoutEffect(() => {
    view.current = { selectedId, focus, labelIds, hiddenTiers };
    latest.current = { graph, onSelect, panelOpen, selectedId };
  });

  const insets = (): Insets => {
    const desktop = window.matchMedia(DESKTOP).matches;
    const open = latest.current.panelOpen;
    return {
      top: 72,
      right: desktop && open ? 420 : 0,
      bottom: !desktop && open ? Math.round(window.innerHeight * 0.52) : 0,
    };
  };

  // Create the engine.
  useEffect(() => {
    const el = elRef.current;
    if (!el) return;
    let engine: GraphEngine | null = null;
    let flyTimer = 0;

    const deps = {
      el,
      getView: () => view.current,
      getInsets: insets,
      onSelect: (id: string | null) => latest.current.onSelect(id),
    };

    let created: GraphEngine;
    try {
      created = createEngine2d(deps);
    } catch {
      toast("The network could not be displayed.", "error");
      return;
    }
    engine = created;
    engineRef.current = created;
    if (latest.current.graph) created.setData(latest.current.graph);
    const sel = latest.current.selectedId;
    if (sel) flyTimer = window.setTimeout(() => created.fly(sel), 600);

    return () => {
      window.clearTimeout(flyTimer);
      engineRef.current = null;
      engine?.destroy();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- the engine is created once
  }, []);

  // New data (first load, after a note was added).
  useEffect(() => {
    if (graph) engineRef.current?.setData(graph);
  }, [graph]);

  // The highlight changes: the engine redraws by itself.
  useEffect(() => {
    engineRef.current?.refresh();
  }, [focus, selectedId, labelIds, hiddenTiers]);

  // Framing: results of a search or notes of a picked topic, back to the whole network when cleared.
  const hadFit = useRef(false);
  const fitKey = fitIds ? fitIds.join("|") : null;
  useEffect(() => {
    const engine = engineRef.current;
    if (!engine) return;
    if (fitIds && fitIds.length) engine.fit(fitIds);
    else if (hadFit.current && !search && !selectedId) engine.fit(null);
    hadFit.current = !!fitIds;
    // eslint-disable-next-line react-hooks/exhaustive-deps -- stable key: only the content of the results matters
  }, [fitKey]);

  // Selection: fly to the note; clearing a selection while results are active frames the results again.
  const prevSelected = useRef<string | null>(null);
  useEffect(() => {
    const engine = engineRef.current;
    if (engine) {
      if (selectedId) engine.fly(selectedId);
      else if (prevSelected.current && fitIds?.length) engine.fit(fitIds);
    }
    prevSelected.current = selectedId;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);

  // Screen size.
  useEffect(() => {
    const el = elRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => engineRef.current?.resize(el.clientWidth, el.clientHeight));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <div
      ref={elRef}
      role="img"
      aria-label="Note network"
      className="fixed inset-0 bg-[radial-gradient(120%_90%_at_30%_20%,rgb(var(--color-deep))_0%,rgb(var(--color-ink))_60%)]"
    />
  );
}
