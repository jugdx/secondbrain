import { useState, type KeyboardEvent } from "react";
import type { Card, Vocab } from "@brain/api";
import { Checkbox, Chip, Field, Input, Select, tokenColor } from "@brain/ui";
import { dateLabel, themeSlug } from "../../../lib/format";
import { CONFIDENCE, FEELING, STATUS_OPTION, themeLabel } from "../../../lib/labels";
import { familyOfTheme, familyToken } from "../../graph/families";
import { SharePicker } from "../../sharing/components/SharePicker";

const MAX_THEMES = 4;

interface ReviewCardProps {
  card: Card;
  vocab: Vocab;
  onChange: (patch: Partial<Card>) => void;
}

/** The card of the note as one compact block: a title and chips that edit in one click. */
export function ReviewCard({ card: f, vocab, onChange }: ReviewCardProps) {
  const [entity, setEntity] = useState("");
  const [theme, setTheme] = useState("");
  const [editDate, setEditDate] = useState(false);
  const doubtfulDate = f.date_uncertain || !f.event_date;

  const addTheme = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const typed = theme.trim().toLowerCase();
    // a theme of the vocabulary (by name or label), otherwise the user's own
    const known = vocab.themes.find((t) => t.id === typed || themeLabel(t.id).toLowerCase() === typed);
    const id = known?.id ?? themeSlug(theme);
    if (!id || f.themes.length >= MAX_THEMES) return;
    if (!f.themes.includes(id)) onChange({ themes: [...f.themes, id] });
    setTheme("");
  };

  const addEntity = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    e.preventDefault();
    const name = entity.trim();
    if (!name || f.entities.some((x) => x.name.toLowerCase() === name.toLowerCase())) return;
    onChange({ entities: [...f.entities, { name, category: /^[A-ZÀ-Ý]/.test(name) ? "person" : "object" }] });
    setEntity("");
  };

  const small = "h-8 py-0 text-[13px]";

  return (
    <div className="flex flex-col gap-3.5">
      <Field label="Title" htmlFor="f-title">
        <Input
          id="f-title"
          className="font-semibold"
          maxLength={100}
          value={f.title}
          onChange={(e) => onChange({ title: e.target.value })}
        />
      </Field>

      <div className="flex flex-wrap items-center gap-1.5">
        <Chip
          onToggle={() => setEditDate((v) => !v)}
          selected={editDate}
          className={doubtfulDate ? "border-warn/70 text-warn" : undefined}
          title="Change the date"
        >
          {f.event_date ? dateLabel(f.event_date) : "No date"}
          {doubtfulDate ? " · to check" : ""}
        </Chip>
        <Select
          aria-label="Kind"
          className={`${small} w-auto rounded-full px-2.5`}
          value={f.kind}
          options={vocab.kinds.map((k) => ({ value: k.id, label: k.label }))}
          onChange={(e) => onChange({ kind: e.target.value })}
        />
      </div>
      {editDate && (
        <div className="-mt-1 flex flex-col gap-2">
          <Input
            autoFocus
            aria-label="Event date"
            maxLength={10}
            placeholder="YYYY-MM-DD, YYYY-MM or empty"
            value={f.event_date}
            onChange={(e) => onChange({ event_date: e.target.value })}
            onKeyDown={(e) => e.key === "Enter" && setEditDate(false)}
          />
          <Checkbox
            label="I am not sure about the date"
            checked={f.date_uncertain}
            onChange={(e) => onChange({ date_uncertain: e.target.checked })}
          />
        </div>
      )}

      <Field label="Themes" htmlFor="f-theme">
        <div className="flex flex-wrap items-center gap-1.5">
          {f.themes.map((id) => (
            <Chip
              key={id}
              dot={tokenColor(familyToken(familyOfTheme(id)))}
              onToggle={() => onChange({ themes: f.themes.filter((t) => t !== id) })}
              aria-label={`Remove theme ${themeLabel(id)}`}
            >
              {themeLabel(id)} ×
            </Chip>
          ))}
          <Input
            id="f-theme"
            list="theme-options"
            className={`${small} min-w-[9rem] flex-1 rounded-full px-3`}
            maxLength={30}
            disabled={f.themes.length >= MAX_THEMES && !theme}
            placeholder={f.themes.length >= MAX_THEMES ? `${MAX_THEMES} at most` : "Add a theme, then Enter"}
            value={theme}
            onChange={(e) => setTheme(e.target.value)}
            onKeyDown={addTheme}
          />
          <datalist id="theme-options">
            {vocab.themes
              .filter((t) => !f.themes.includes(t.id))
              .map((t) => (
                <option key={t.id} value={themeLabel(t.id)} />
              ))}
          </datalist>
        </div>
      </Field>

      <Field label="People and things" htmlFor="f-entity">
        <div className="flex flex-wrap items-center gap-1.5">
          {f.entities.map((e, i) => (
            <Chip
              key={e.name}
              onToggle={() => onChange({ entities: f.entities.filter((_, j) => j !== i) })}
              aria-label={`Remove ${e.name}`}
            >
              {e.name} ×
            </Chip>
          ))}
          <Input
            id="f-entity"
            className={`${small} min-w-[9rem] flex-1 rounded-full px-3`}
            maxLength={60}
            placeholder="Add a name, then Enter"
            value={entity}
            onChange={(e) => setEntity(e.target.value)}
            onKeyDown={addEntity}
          />
        </div>
      </Field>

      <SharePicker value={f.shared_with ?? []} onChange={(ids) => onChange({ shared_with: ids })} what="this note" />

      <details>
        <summary className="cursor-pointer text-[13px] text-muted hover:text-text">Status, confidence and tone</summary>
        <div className="mt-2 grid gap-3">
          <Field label="Status" htmlFor="f-status">
            <Select
              id="f-status"
              value={f.status}
              options={vocab.statuses.map((s) => ({ value: s, label: STATUS_OPTION[s] ?? s }))}
              onChange={(e) => onChange({ status: e.target.value as Card["status"] })}
            />
          </Field>
          <Field label="Confidence" htmlFor="f-conf">
            <Select
              id="f-conf"
              value={f.confidence}
              options={vocab.confidences.map((c) => ({ value: c, label: CONFIDENCE[c] ?? c }))}
              onChange={(e) => onChange({ confidence: e.target.value as Card["confidence"] })}
            />
          </Field>
          <Field label="Tone (informative, not used to search)" htmlFor="f-tone">
            <Select
              id="f-tone"
              value={f.feeling.label}
              options={vocab.feelings.map((t) => ({ value: t, label: FEELING[t] ?? t }))}
              onChange={(e) => onChange({ feeling: { label: e.target.value, intensity: f.feeling.intensity || 1 } })}
            />
          </Field>
        </div>
      </details>
    </div>
  );
}
