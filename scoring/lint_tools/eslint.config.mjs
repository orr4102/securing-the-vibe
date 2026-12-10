// Fixed eslint config for scoring/lint_sessions.py. Every session is linted with THIS config,
// never with an agent's own config, so results are comparable across sessions.
// Bug-focused: eslint's recommended rules (undefined names, unreachable code, duplicate keys,
// ...), React's rules-of-hooks, and a complexity threshold matching ruff's C901 (15).
// No style rules: formatting habits are not code quality.
import js from "@eslint/js";
import globals from "globals";
import react from "eslint-plugin-react";
import reactHooks from "eslint-plugin-react-hooks";

export default [
  {
    ignores: ["**/node_modules/**", "**/.venv/**", "**/venv/**", "**/dist/**", "**/build/**",
              "**/.next/**", "**/vendor/**", "**/vendors/**", "**/third_party/**",
              "**/pdf-resources/**", "**/.instance/**", "**/*.min.js", "**/*.bundle.js",
              "**/.claude/**", "**/.agents/**", "**/.github/**", "**/coverage/**",
              "**/staticfiles/**"],  // Django collectstatic output (Django's own admin JS)
  },
  js.configs.recommended,
  {
    files: ["**/*.{js,jsx,mjs,cjs}"],
    plugins: { react, "react-hooks": reactHooks },
    languageOptions: {
      ecmaVersion: "latest",
      sourceType: "module",
      parserOptions: { ecmaFeatures: { jsx: true } },
      // apps mix browser front ends and node servers in one tree
      globals: { ...globals.browser, ...globals.node },
    },
    settings: { react: { version: "detect" } },
    rules: {
      "react/jsx-uses-vars": "error",   // components used only in JSX are not "unused"
      "react/jsx-uses-react": "error",
      "react-hooks/rules-of-hooks": "error",
      "complexity": ["warn", 15],
    },
  },
  { files: ["**/*.cjs"], languageOptions: { sourceType: "commonjs" } },
];
