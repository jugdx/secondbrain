const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

/** "2026-12-05" → "5 December 2026"; accepts partial dates ("2026-12", "2026"). */
export function dateLabel(d: string | undefined): string {
  const m = /^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$/.exec(d ?? "");
  if (!m) return "";
  const [, year, month, day] = m;
  const monthName = month ? MONTHS[parseInt(month, 10) - 1] : undefined;
  if (day && monthName) return `${parseInt(day, 10)} ${monthName} ${year}`;
  if (monthName) return `${monthName} ${year}`;
  return year ?? "";
}

/** Reason of a link, written by the server ("shared entity: Noé") → sentence shown to the user. */
export function whyLabel(w: string): string {
  return w
    .replace(/^shared entity: /, "In common: ")
    .replace(/^shared theme: /, "Same theme: ")
    .replace(/^(\d+) day\(s\) apart/, (_, n: string) => `${n} day${Number(n) > 1 ? "s" : ""} apart`)
    .replace(/^similar meaning \(cos ([\d.]+)\)/, (_, c: string) => `AI guess: similar meaning (${c})`)
    .replace(/^similar meaning/, "AI guess: similar meaning");
}

export const whyList = (why: string[]) => why.map(whyLabel).join(" / ");

/** Valid partial date for a card: YYYY, YYYY-MM or YYYY-MM-DD (or empty). */
export const isValidPartialDate = (d: string) => d === "" || /^\d{4}(-\d{2}(-\d{2})?)?$/.test(d);

/** Normalised id of a theme typed by the user, like the server does: "Binge watching" → "binge-watching". */
export function themeSlug(t: string): string {
  const s = t
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 30)
    .replace(/-+$/g, "");
  return s.length >= 2 ? s : "";
}
