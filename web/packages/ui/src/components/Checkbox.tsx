import * as React from "react";
import { cn } from "../lib/utils";

export interface CheckboxProps extends Omit<React.InputHTMLAttributes<HTMLInputElement>, "type"> {
  label: React.ReactNode;
}

export const Checkbox = React.forwardRef<HTMLInputElement, CheckboxProps>(({ className, label, id, ...props }, ref) => {
  const auto = React.useId();
  const inputId = id ?? auto;
  return (
    <div className={cn("flex items-center gap-2 text-sm text-muted", className)}>
      <input ref={ref} id={inputId} type="checkbox" className="h-4 w-4 accent-text" {...props} />
      <label htmlFor={inputId}>{label}</label>
    </div>
  );
});
Checkbox.displayName = "Checkbox";
