import * as React from "react";
import { Button, type ButtonProps } from "./Button";

export interface IconButtonProps extends Omit<ButtonProps, "size" | "children"> {
  /** Required: a button without text needs a name for screen readers. */
  label: string;
  children: React.ReactNode;
}

export const IconButton = React.forwardRef<HTMLButtonElement, IconButtonProps>(
  ({ label, variant = "ghost", children, ...props }, ref) => (
    <Button ref={ref} variant={variant} size="icon" aria-label={label} title={label} {...props}>
      {children}
    </Button>
  ),
);
IconButton.displayName = "IconButton";
