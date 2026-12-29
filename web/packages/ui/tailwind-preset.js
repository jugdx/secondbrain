/**
 * Tailwind preset of the design system. Every colour comes from the CSS variables of src/theme.css:
 * to change the mood, touch that file only.
 */
const rgb = (name) => `rgb(var(--color-${name}) / <alpha-value>)`;

/** @type {import('tailwindcss').Config} */
export default {
  theme: {
    screens: { desk: "721px" }, // below: mobile (panel at the bottom, legend hidden)
    extend: {
      colors: {
        ink: rgb("ink"),
        deep: rgb("deep"),
        raise: rgb("raise"),
        line: rgb("line"),
        text: rgb("text"),
        muted: rgb("muted"),
        faint: rgb("faint"),
        danger: rgb("danger"),
        ok: rgb("ok"),
        warn: rgb("warn"),
        fam: {
          kids: rgb("fam-kids"),
          health: rgb("fam-health"),
          leisure: rgb("fam-leisure"),
          travel: rgb("fam-travel"),
          home: rgb("fam-home"),
          tech: rgb("fam-tech"),
          work: rgb("fam-work"),
          money: rgb("fam-money"),
          clothing: rgb("fam-clothing"),
          other: rgb("fam-other"),
        },
      },
      fontFamily: {
        ui: ["var(--font-ui)"],
      },
      borderRadius: { DEFAULT: "var(--radius)" },
    },
  },
  plugins: [],
};
