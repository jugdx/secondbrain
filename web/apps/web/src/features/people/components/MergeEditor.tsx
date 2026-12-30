import { useState } from "react";
import { isApiError, type MergeField, type MergeReview, type RegistryList } from "@brain/api";
import { Button, Chip, Spinner, useToast } from "@brain/ui";
import { api } from "../../../core/api";
import { CATEGORY } from "../../../lib/labels";
import { useBrain } from "../../graph/model/BrainProvider";

type Pick = "local" | "foreign" | "both";

const LABEL: Record<MergeField["field"], string> = { category: "Category", description: "Description", date: "Date" };
const MAX_DESCRIPTION = 200;

const show = (f: MergeField["field"], value: string) => (f === "category" ? (CATEGORY[value] ?? value) : value) || "empty";

interface MergeEditorProps {
  review: MergeReview;
  backLabel: string;
  onBack: () => void;
  onDone: (list: RegistryList) => void;
}

/** Two entries that look like the same person or thing, side by side: simple differences are already merged, these need a choice. */
export function MergeEditor({ review, backLabel, onBack, onDone }: MergeEditorProps) {
  const { reload } = useBrain();
  const { toast } = useToast();
  const conflicts = review.fields.filter((f) => f.state === "conflict");
  // by default the shared value stays: it is the one the other person sees
  const [picks, setPicks] = useState<Partial<Record<MergeField["field"], Pick>>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const pickOf = (f: MergeField["field"]): Pick => picks[f] ?? "foreign";
  const joined = (f: MergeField) => {
    const both = `${f.foreign}; ${f.local}`;
    return both.length <= MAX_DESCRIPTION ? both : f.foreign;
  };
  const value = (f: MergeField) => {
    const p = pickOf(f.field);
    return p === "local" ? f.local : p === "both" ? joined(f) : f.foreign;
  };

  const run = async (req: Parameters<typeof api.registry.merge>[0], message: string) => {
    setBusy(true);
    setError("");
    try {
      const list = await api.registry.merge(req);
      await reload();
      toast(message, "success");
      onDone(list);
    } catch (e) {
      if (!(isApiError(e) && e.status === 401)) setError(e instanceof Error ? e.message : "Something went wrong.");
      setBusy(false);
    }
  };

  const same = () => {
    const entry = { ...review.proposal, shared_with: [] as string[] };
    for (const f of conflicts) entry[f.field] = value(f);
    return run(
      { local: review.local, owner: review.owner, foreign: review.foreign, action: "same", entry },
      `${review.foreign} merged with ${review.local}.`,
    );
  };
  const separate = () =>
    run({ local: review.local, owner: review.owner, foreign: review.foreign, action: "separate" }, "Kept as two different entries.");

  const quiet = review.fields.filter((f) => f.state === "local_only" || f.state === "foreign_only");
  const options = (f: MergeField): { pick: Pick; title: string; text: string }[] => [
    { pick: "foreign", title: `${review.owner_name}’s`, text: show(f.field, f.foreign) },
    { pick: "local", title: "Yours", text: show(f.field, f.local) },
    ...(f.field === "description" && joined(f) !== f.foreign ? [{ pick: "both" as const, title: "Both", text: joined(f) }] : []),
  ];

  return (
    <div className="flex flex-col gap-3.5">
      <Button variant="quiet" size="sm" className="self-start" onClick={onBack}>
        {backLabel}
      </Button>
      <h2 className="pr-8 text-xl font-semibold leading-tight tracking-tight">Same person or thing?</h2>
      <p className="-mt-2 text-[13px] text-muted">
        Your “{review.local}” and {review.owner_name}’s “{review.foreign}” share a name or an alias. If they are the same, pick what to keep
        where they differ. Your entry is not deleted: it stays in your registry and comes back if the sharing stops.
      </p>

      {conflicts.map((f) => (
        <fieldset key={f.field} className="m-0 flex flex-col gap-1.5 border-0 p-0" data-testid={`merge-${f.field}`}>
          <legend className="mb-1.5 p-0 text-[13px] font-semibold text-muted">{LABEL[f.field]}</legend>
          {options(f).map((o) => {
            const on = pickOf(f.field) === o.pick;
            return (
              <label
                key={o.pick}
                className={`flex cursor-pointer items-start gap-2.5 rounded-md border px-3 py-2 text-sm ${on ? "border-text bg-raise" : "border-line"}`}
              >
                <input
                  type="radio"
                  className="mt-1 accent-text"
                  name={`merge-${f.field}`}
                  checked={on}
                  onChange={() => setPicks({ ...picks, [f.field]: o.pick })}
                />
                <span className="min-w-0">
                  <span className="block text-[12px] text-muted">{o.title}</span>
                  <span className="block break-words">{o.text}</span>
                </span>
              </label>
            );
          })}
        </fieldset>
      ))}

      <div className="flex flex-col gap-1.5 border-t border-line pt-3">
        <p className="text-[13px] font-semibold text-muted">Merged without asking</p>
        <div className="flex flex-wrap gap-1.5">
          {review.proposal.aliases.map((a) => (
            <Chip key={a} aria-label={a}>
              {a}
            </Chip>
          ))}
        </div>
        <p className="text-[13px] text-muted">
          Every name and alias of both is kept{quiet.length ? "; " : "."}
          {quiet.map((f) => `${LABEL[f.field].toLowerCase()} “${show(f.field, f.state === "local_only" ? f.local : f.foreign)}” filled in from ${f.state === "local_only" ? "yours" : `${review.owner_name}’s`}`).join("; ")}
          {quiet.length ? "." : ""}
        </p>
      </div>

      {error && (
        <p role="alert" className="text-danger">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <Button disabled={busy} onClick={() => void same()}>
          {busy && <Spinner />}
          Merge into one
        </Button>
        <Button variant="ghost" disabled={busy} onClick={() => void separate()}>
          They are different
        </Button>
      </div>
    </div>
  );
}
