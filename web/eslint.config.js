import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import reactRefresh from "eslint-plugin-react-refresh";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "dist-api", "playwright-report", "test-results", "captures", "coverage"] },
  {
    extends: [js.configs.recommended, ...tseslint.configs.strictTypeChecked],
    files: ["**/*.{ts,tsx}"],
    languageOptions: {
      ecmaVersion: 2023,
      globals: globals.browser,
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      "react-hooks": reactHooks,
      "react-refresh": reactRefresh,
    },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "react-refresh/only-export-components": ["warn", { allowConstantExport: true }],
      "@typescript-eslint/restrict-template-expressions": ["error", { allowNumber: true }],
      // Typographie française : espaces insécables avant « : ; ? ! » dans le texte affiché seulement.
      "no-irregular-whitespace": [
        "error",
        { skipStrings: true, skipTemplates: true, skipJSXText: true, skipComments: false },
      ],
    },
  },
  {
    files: ["src/composants/ui/**/*.tsx", "src/routeur.tsx", "src/test/**"],
    rules: { "react-refresh/only-export-components": "off" },
  },
  {
    // Fournisseurs de contexte : le composant et son crochet vont ensemble.
    files: ["src/lib/theme.tsx", "src/lib/projet-courant.tsx", "src/coquille/raccourcis.tsx"],
    rules: { "react-refresh/only-export-components": "off" },
  },
  {
    files: ["**/*.test.{ts,tsx}", "e2e/**", "e2e-api/**", "e2e-bout-en-bout/**"],
    rules: { "@typescript-eslint/no-non-null-assertion": "off" },
  },
);
