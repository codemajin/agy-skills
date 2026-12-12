// effective-typescript: typescript-eslint flat config template (typescript-eslint v8.x)
// When using TS 7, typescript-eslint still requires the TS 6 API. Alias it in package.json:
//   "typescript": "npm:@typescript/typescript6@^6.0.2" (references/versions-and-toolchain.md, Item 2)
import js from "@eslint/js";
import { defineConfig } from "eslint/config";
import tseslint from "typescript-eslint";

export default defineConfig(
  { ignores: ["dist/**", "coverage/**"] },
  {
    files: ["**/*.{ts,tsx,mts,cts}"],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommendedTypeChecked, // Experienced TS teams may use strictTypeChecked (not semver-stable)
      tseslint.configs.stylisticTypeChecked,
    ],
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      "@typescript-eslint/switch-exhaustiveness-check": "error",
      "@typescript-eslint/consistent-type-imports": "error",
    },
  },
);
