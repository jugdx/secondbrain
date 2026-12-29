import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "../lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center gap-2 whitespace-nowrap rounded border text-[15px] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-text/80 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        /** Action principale : clair sur fond sombre, sans teinte. */
        default: "border-text bg-text font-semibold text-ink hover:bg-white",
        /** Secondary action laid on a surface. */
        secondary: "border-line bg-deep/90 text-text backdrop-blur hover:border-muted",
        /** Discreet action (cancel, back). */
        quiet: "border-line bg-transparent text-text hover:border-muted",
        ghost: "border-transparent bg-transparent text-muted hover:text-text",
        danger: "border-danger/60 bg-transparent text-danger hover:bg-danger/10",
      },
      size: {
        default: "h-11 px-4",
        sm: "h-8 px-3 text-[13px]",
        icon: "h-11 w-11 p-0 text-[22px] leading-none",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button ref={ref} type={type} className={cn(buttonVariants({ variant, size }), className)} {...props} />
  ),
);
Button.displayName = "Button";

export { buttonVariants };
