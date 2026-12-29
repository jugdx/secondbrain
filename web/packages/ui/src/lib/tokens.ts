/** Lecture des tokens de src/theme.css depuis du code qui ne passe pas par Tailwind (canvas, WebGL). */

export type Rgb = readonly [number, number, number];

const cache = new Map<string, Rgb>();

/** RGB triplet of a colour token, e.g. tokenRgb("fam-kids"). Cached after the first read. */
export function tokenRgb(name: string): Rgb {
  const hit = cache.get(name);
  if (hit) return hit;
  const raw = getComputedStyle(document.documentElement).getPropertyValue(`--color-${name}`).trim();
  const parts = raw.split(/\s+/).map(Number);
  const rgb: Rgb =
    parts.length === 3 && parts.every(Number.isFinite) ? [parts[0]!, parts[1]!, parts[2]!] : [255, 0, 255];
  cache.set(name, rgb);
  return rgb;
}

export function tokenColor(name: string, alpha = 1): string {
  const [r, g, b] = tokenRgb(name);
  return alpha >= 1 ? `rgb(${r},${g},${b})` : `rgba(${r},${g},${b},${alpha})`;
}

/** Mixes two tokens (t = 0 → a, t = 1 → b), to fade a dot without transparency. */
export function tokenMix(a: string, b: string, t: number): string {
  const [ar, ag, ab] = tokenRgb(a);
  const [br, bg, bb] = tokenRgb(b);
  const m = (x: number, y: number) => Math.round(x * (1 - t) + y * t);
  return `rgb(${m(ar, br)},${m(ag, bg)},${m(ab, bb)})`;
}

/** Call this if the theme changes at runtime. */
export function resetTokenCache() {
  cache.clear();
}
