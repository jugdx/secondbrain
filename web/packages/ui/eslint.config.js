import react from "@repo/eslint-config/react";

export default [
  ...react,
  {
    // A library readily exports hooks and variants next to its components.
    rules: { "react-refresh/only-export-components": "off" },
  },
];
