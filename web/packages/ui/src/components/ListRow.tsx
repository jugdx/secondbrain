import * as React from "react";
import { cn } from "../lib/utils";

export interface ListRowProps {
  title: React.ReactNode;
  subtitle?: React.ReactNode;
  onClick?: () => void;
  className?: string;
}

/** A list row: serif title, detail in grey below. Clickable when onClick is given. */
export function ListRow({ title, subtitle, onClick, className }: ListRowProps) {
  const inner = (
    <>
      <span className="block text-[15.5px] font-medium leading-snug group-hover:underline group-hover:underline-offset-[3px]">
        {title}
      </span>
      {subtitle && <span className="mt-0.5 block text-[13px] text-muted">{subtitle}</span>}
    </>
  );
  return (
    <li className={cn("border-t border-line first:border-t-0", className)}>
      {onClick ? (
        <button
          type="button"
          onClick={onClick}
          className="group block w-full cursor-pointer px-0.5 py-[11px] text-left"
        >
          {inner}
        </button>
      ) : (
        <div className="px-0.5 py-[11px]">{inner}</div>
      )}
    </li>
  );
}
