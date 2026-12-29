import { Chip } from "@brain/ui";
import { useSession } from "../../auth/model/SessionProvider";

interface SharePickerProps {
  /** Account ids the thing is shared with. */
  value: string[];
  onChange: (ids: string[]) => void;
  /** What is shared, for the label: "this note", "this entry". */
  what: string;
}

/** "Share with": one chip per other account of the server. Renders nothing on a server without other accounts. */
export function SharePicker({ value, onChange, what }: SharePickerProps) {
  const { others } = useSession();
  if (others.length === 0) return null;
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter((x) => x !== id) : [...value, id]);
  return (
    <div role="group" aria-label="Share with" className="flex flex-col gap-1.5">
      <span className="text-[13px] font-semibold text-muted">Share with</span>
      <div className="flex flex-wrap items-center gap-1.5">
        {others.map((a) => (
          <Chip key={a.id} selected={value.includes(a.id)} onToggle={() => toggle(a.id)} title={`${a.name} can read ${what}, not change it`}>
            {a.name}
          </Chip>
        ))}
      </div>
      <span className="text-[12px] text-faint">They can read {what}, never change it. You can stop sharing at any time.</span>
    </div>
  );
}
