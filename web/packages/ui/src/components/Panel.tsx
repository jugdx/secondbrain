import * as React from "react";
import { cn } from "../lib/utils";

/** Floating translucent surface laid over the network (note panel, results panel). */
export const Panel = React.forwardRef<HTMLElement, React.HTMLAttributes<HTMLElement>>(
  ({ className, ...props }, ref) => (
    <aside
      ref={ref}
      className={cn(
        "overflow-auto rounded border border-line bg-deep/95 p-[18px] pb-[22px] backdrop-blur-[10px]",
        className,
      )}
      {...props}
    />
  ),
);
Panel.displayName = "Panel";
