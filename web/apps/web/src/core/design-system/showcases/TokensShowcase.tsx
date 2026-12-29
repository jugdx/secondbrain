import { FAMILIES, familyToken } from "../../../features/graph/families";
import { Showcase } from "../Showcase";

const SURFACES = ["ink", "deep", "raise", "line", "text", "muted", "faint", "danger", "ok", "warn"];

function Swatch({ token, label }: { token: string; label: string }) {
  return (
    <div className="w-24">
      <div className="h-10 rounded border border-line" style={{ background: `rgb(var(--color-${token}))` }} />
      <p className="mt-1 text-[12px] text-muted">{label}</p>
    </div>
  );
}

export function TokensShowcase() {
  return (
    <Showcase
      id="tokens"
      title="Tokens"
      description="Every colour comes from packages/ui/src/theme.css: change a value there and everything follows (interface and network)."
    >
      <div className="flex flex-wrap gap-3">
        {SURFACES.map((t) => (
          <Swatch key={t} token={t} label={t} />
        ))}
      </div>
      <p className="mb-2 mt-6 text-[13px] font-semibold text-muted">
        Theme families (colour of the dots of the network)
      </p>
      <div className="flex flex-wrap gap-3">
        {FAMILIES.map((f) => (
          <Swatch key={f.id} token={familyToken(f)} label={f.label} />
        ))}
      </div>
      <p className="mb-2 mt-6 text-[13px] font-semibold text-muted">Typography</p>
      <p className="text-xl font-semibold tracking-tight">Geist: the titles</p>
      <p className="mt-1 text-[16px] leading-[1.6]">Geist: the text of the notes</p>
      <p className="mt-1 font-ui">Geist: the interface (buttons, labels, details)</p>
    </Showcase>
  );
}
