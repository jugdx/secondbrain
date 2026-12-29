import type { ReactNode } from "react";

/** Floating top bar: the children receive clicks, the space between them lets clicks through to the network. */
export function TopBar({ children }: { children: ReactNode }) {
  return (
    <header className="pointer-events-none fixed inset-x-3 top-[max(12px,env(safe-area-inset-top))] z-10 flex items-center gap-2 max-desk:gap-1.5 [&>*]:pointer-events-auto">
      {children}
    </header>
  );
}
