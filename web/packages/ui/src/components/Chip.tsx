import * as React from "react";
import { cn } from "../lib/utils";

export interface ChipProps extends Omit<React.HTMLAttributes<HTMLElement>, "color"> {
  /** Colour of the dot (e.g. the one of the theme family). A full CSS value. */
  dot?: string;
  /** When set, the chip is a toggle button. */
  selected?: boolean;
  onToggle?: () => void;
}

const base = "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-[3px] text-[13px]";

export function Chip({ dot, selected, onToggle, className, children, ...props }: ChipProps) {
  const dotEl = dot ? <i className="inline-block h-2 w-2 rounded-full" style={{ background: dot }} /> : null;
  if (onToggle) {
    return (
      <button
        type="button"
        aria-pressed={!!selected}
        onClick={onToggle}
        className={cn(
          base,
          "cursor-pointer hover:border-muted",
          selected ? "border-muted bg-raise" : "border-line",
          className,
        )}
        {...(props as React.ButtonHTMLAttributes<HTMLButtonElement>)}
      >
        {dotEl}
        {children}
      </button>
    );
  }
  return (
    <span className={cn(base, "border-line", className)} {...props}>
      {dotEl}
      {children}
    </span>
  );
}
