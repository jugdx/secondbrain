import { useCallback, useRef, useState } from "react";
import { isApiError, type Card } from "@brain/api";
import { api } from "../../../core/api";
import { isValidPartialDate } from "../../../lib/format";
import { useLinkPreview } from "./useLinkPreview";

export type ComposeStep = "write" | "analysing" | "review";

export interface ComposeError {
  message: string;
  /** The server detected a secret: the user may choose to go on. */
  canForce: boolean;
}

/**
 * The add flow, all in one panel: write → analyse (the model fills the card under the text) → save.
 * The text stays editable; when it changes after the analysis, the next submit analyses again.
 * The links shown during the review are recomputed (without writing anything) after every useful correction.
 */
export function useCompose(
  today: string,
  onSaved: (id: string) => void | Promise<void>,
  onQuickSaved: (id: string) => void | Promise<void>,
) {
  const [step, setStep] = useState<ComposeStep>("write");
  const [text, setText] = useState("");
  const [writtenOn, setWrittenOn] = useState(today);
  const [card, setCard] = useState<Card | null>(null);
  const [analysedText, setAnalysedText] = useState("");
  const [warning, setWarning] = useState("");
  const [force, setForce] = useState(false);
  const [error, setError] = useState<ComposeError | null>(null);
  const [saving, setSaving] = useState(false);
  const abort = useRef<AbortController | null>(null);
  const [links, setLinks] = useLinkPreview(card, text, writtenOn, step === "review");

  const fail = (e: unknown): ComposeError | null => {
    if (isApiError(e) && e.status === 401) return null; // the session asks for the token again
    if (e instanceof DOMException && e.name === "AbortError") return null;
    return {
      message: e instanceof Error ? e.message : "Something went wrong.",
      canForce: isApiError(e) && e.canForce,
    };
  };

  const reset = useCallback(() => {
    abort.current?.abort();
    setStep("write");
    setText("");
    setWrittenOn(today);
    setCard(null);
    setAnalysedText("");
    setLinks([]);
    setWarning("");
    setForce(false);
    setError(null);
    setSaving(false);
  }, [today, setLinks]);

  const analyse = useCallback(
    async (forced = force) => {
      const trimmed = text.trim();
      if (!trimmed) {
        setError({ message: "Write something first.", canForce: false });
        return;
      }
      setText(trimmed);
      setError(null);
      setStep("analysing");
      abort.current?.abort();
      abort.current = new AbortController();
      try {
        const r = await api.notes.preview(
          { text: trimmed, date: writtenOn || undefined, force: forced },
          abort.current.signal,
        );
        setCard((prev) => ({ ...r.card, shared_with: prev?.shared_with ?? [] })); // the model does not choose who sees the note
        setAnalysedText(trimmed);
        setWrittenOn(r.written_on);
        setLinks(r.links);
        setWarning(r.warning);
        setStep("review");
      } catch (e) {
        setStep(card ? "review" : "write");
        setError(fail(e));
      }
    },
    [text, writtenOn, force, card, setLinks],
  );

  /** Edits the card (immutable copy: the link recomputation uses it as a trigger). */
  const edit = useCallback((patch: Partial<Card>) => setCard((f) => (f ? { ...f, ...patch } : f)), []);

  const save = useCallback(async () => {
    if (!card) return;
    if (!isValidPartialDate(card.event_date.trim())) {
      setError({ message: "The date must look like YYYY-MM-DD, YYYY-MM or YYYY.", canForce: false });
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const r = await api.notes.save({
        text,
        date: writtenOn,
        card: { ...card, event_date: card.event_date.trim() },
        force,
      });
      await onSaved(r.id);
      reset();
    } catch (e) {
      setError(fail(e));
      setSaving(false);
    }
  }, [card, text, writtenOn, force, onSaved, reset]);

  /** Saves the text now, as it is: the server asks the model for the card afterwards and the note waits in the "To check" pile. */
  const quick = useCallback(async (forced = force) => {
    const trimmed = text.trim();
    if (!trimmed) {
      setError({ message: "Write something first.", canForce: false });
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const r = await api.notes.quick({ text: trimmed, date: writtenOn || undefined, force: forced });
      await onQuickSaved(r.id);
      reset();
    } catch (e) {
      setError(fail(e));
      setSaving(false);
    }
  }, [text, writtenOn, force, onQuickSaved, reset]);

  /** "Save anyway": the secret check is a false positive. */
  const forceSubmit = useCallback(() => {
    setForce(true);
    if (card) void analyse(true);
    else void quick(true);
  }, [card, analyse, quick]);

  /** The text changed since the card was filled: the card no longer matches it. */
  const stale = step !== "analysing" && card !== null && text.trim() !== analysedText;

  /** The one action of the panel: save the text at once; once a card was filled by hand-picked review, save it (or analyse again). */
  const submit = useCallback(() => {
    if (!card) void quick();
    else if (stale) void analyse();
    else void save();
  }, [card, stale, quick, analyse, save]);

  return {
    step,
    stale,
    submit,
    text,
    setText,
    card,
    edit,
    links,
    warning,
    error,
    saving,
    analyse,
    quick,
    forceSubmit,
    save,
    reset,
  };
}
