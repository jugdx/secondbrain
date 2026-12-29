import { themeLabel } from "../../../lib/labels";
import { topicIds } from "../model/useFocus";
import { useBrain } from "../model/BrainProvider";

/** Shows which theme or person is highlighted in the network, and lets the user clear it. */
export function TopicPill() {
  const { graph, topic, clearTopic } = useBrain();
  if (!graph || !topic) return null;
  const n = topicIds(graph, topic).length;
  const what = topic.kind === "theme" ? `theme ${themeLabel(topic.value)}` : topic.value;
  return (
    <button
      type="button"
      onClick={clearTopic}
      title="Stop highlighting (Escape)"
      className="fixed left-3 top-[max(64px,calc(env(safe-area-inset-top)+52px))] z-10 inline-flex items-center gap-2 rounded-full border border-line bg-deep/90 px-3 py-1 text-[13px] text-text hover:border-muted"
    >
      Highlighting {what}
      <span className="text-muted">
        {n} {n === 1 ? "note" : "notes"}
      </span>
      <span aria-hidden="true" className="text-muted">
        ×
      </span>
    </button>
  );
}
