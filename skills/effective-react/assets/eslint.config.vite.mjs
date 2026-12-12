// eslint.config.mjs — Vite + React 19 SPA (ESLint 9 / 10)
// npm i -D eslint @eslint/js typescript-eslint eslint-plugin-react-hooks globals
// Source: https://react.dev/reference/eslint-plugin-react-hooks, eslint-plugin-react-hooks README
import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist/**', 'coverage/**']),
  js.configs.recommended,
  ...tseslint.configs.recommended,
  reactHooks.configs.flat.recommended, // rules-of-hooks, exhaustive-deps, and compiler-derived rules
  {
    files: ['**/*.{ts,tsx,js,jsx}'],
    languageOptions: { globals: globals.browser },
    rules: {
      'react-hooks/exhaustive-deps': 'error',
    },
  },
])
