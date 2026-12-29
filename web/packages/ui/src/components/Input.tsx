import * as React from "react";
import { cn } from "../lib/utils";

export const controlClass =
  "w-full rounded border border-line bg-ink px-3 py-[11px] text-base text-text placeholder:text-muted focus:border-muted focus:outline-none disabled:opacity-50";

export type InputProps = React.InputHTMLAttributes<HTMLInputElement>;

export const Input = React.forwardRef<HTMLInputElement, InputProps>(({ className, type = "text", ...props }, ref) => (
  <input ref={ref} type={type} className={cn(controlClass, className)} {...props} />
));
Input.displayName = "Input";
