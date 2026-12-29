import type { ReactNode } from "react";

/** Common frame of the showcase sheets: a title, one sentence on usage, then the variants. */
export function Showcase({
  id,
  title,
  description,
  children,
}: {
  id: string;
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section id={`showcase-${id}`} className="scroll-mt-6 border-b border-line py-8 first:pt-0">
      <h2 className="text-xl font-semibold tracking-tight">{title}</h2>
      <p className="mb-5 mt-1 max-w-[60ch] text-muted">{description}</p>
      {children}
    </section>
  );
}
