import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  // Override default ignores of eslint-config-next.
  { rules: { "@next/next/no-img-element": "off" }, linterOptions: { reportUnusedDisableDirectives: "off" } },
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**", ".next-e2e/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    "e2e/screens/**",
    "playwright-report/**",
    "test-results/**",
  ]),
]);

export default eslintConfig;
