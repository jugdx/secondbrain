import js from "@eslint/js";
import tseslint from "typescript-eslint";

/** Rules shared by every package. */
export default tseslint.config(
  { ignores: ["dist", "dev-dist", "node_modules", ".turbo"] },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  {
    rules: {
      "@typescript-eslint/consistent-type-imports": "error",
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_" }],
    },
  },
);
