import { cn } from "../lib/utils";

export function Spinner({ className }: { className?: string }) {
  return (
    <span
      role="presentation"
      className={cn(
        "inline-block h-3.5 w-3.5 animate-spin rounded-full border-2 border-line border-t-text motion-reduce:[animation-duration:2.4s]",
        className,
      )}
    />
  );
}
