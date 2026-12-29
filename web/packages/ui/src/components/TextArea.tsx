import * as React from "react";
import { cn } from "../lib/utils";
import { controlClass } from "./Input";

export interface TextAreaProps extends React.TextareaHTMLAttributes<HTMLTextAreaElement> {
  /** Serif font: for writing a note rather than filling a field. */
  prose?: boolean;
}

export const TextArea = React.forwardRef<HTMLTextAreaElement, TextAreaProps>(({ className, prose, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(controlClass, "min-h-[150px] resize-y", prose && "text-[16.5px] leading-relaxed", className)}
    {...props}
  />
));
TextArea.displayName = "TextArea";
