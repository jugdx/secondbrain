import { useState, type ComponentType } from "react";
import { Link } from "react-router-dom";
import { cn } from "@brain/ui";

/** Every `showcases/XxxShowcase.tsx` file that exports `XxxShowcase` shows up here without any declaration. */
const modules = import.meta.glob<Record<string, ComponentType>>("./showcases/*Showcase.tsx", { eager: true });

const showcases = Object.entries(modules)
  .map(([path, mod]) => {
    const name = (path.split("/").pop() ?? "").replace("Showcase.tsx", "");
    return { id: name.toLowerCase(), name, Component: mod[`${name}Showcase`] };
  })
  .filter((s): s is { id: string; name: string; Component: ComponentType } => !!s.Component)
  .sort((a, b) => a.name.localeCompare(b.name));

export function DesignSystemPage() {
  const [active, setActive] = useState(showcases[0]?.id);

  const go = (id: string) => {
    setActive(id);
    document.getElementById(`showcase-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <div className="fixed inset-0 flex overflow-hidden bg-ink">
      <nav aria-label="Components" className="hidden w-56 flex-none overflow-auto border-r border-line p-4 desk:block">
        <Link to="/" className="mb-4 block text-[13px] text-muted hover:text-text">
          ← Back to the network
        </Link>
        <p className="mb-2 text-lg font-semibold tracking-tight">Design system</p>
        <ul className="flex flex-col gap-0.5">
          {showcases.map((s) => (
            <li key={s.id}>
              <button
                type="button"
                onClick={() => go(s.id)}
                className={cn(
                  "w-full rounded px-2 py-1.5 text-left text-sm hover:text-text",
                  active === s.id ? "bg-raise text-text" : "text-muted",
                )}
              >
                {s.name}
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <main className="flex-1 overflow-auto p-6 desk:p-10">
        <Link to="/" className="mb-4 block text-[13px] text-muted hover:text-text desk:hidden">
          ← Back to the network
        </Link>
        {showcases.map((s) => (
          <s.Component key={s.id} />
        ))}
      </main>
    </div>
  );
}
