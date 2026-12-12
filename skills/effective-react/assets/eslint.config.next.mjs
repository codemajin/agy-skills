// eslint.config.mjs — Next.js 16 (eslint-config-next 16.4, ESLint 9 / 10)
// Source: https://nextjs.org/docs/app/api-reference/config/eslint
// npm i -D eslint eslint-config-next
// eslint-config-next includes react, react-hooks (recommended, including compiler rules), jsx-a11y, and @next/next.
// On TypeScript 7, typescript-eslint (peer: typescript <6.1) does not work; follow the alias setup in effective-typescript.
import { defineConfig, globalIgnores } from 'eslint/config'
import nextVitals from 'eslint-config-next/core-web-vitals'
import nextTs from 'eslint-config-next/typescript'

export default defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    rules: {
      // Do not silence dependency array warnings (Items 21, 67)
      'react-hooks/exhaustive-deps': 'error',
    },
  },
  globalIgnores(['.next/**', 'out/**', 'build/**', 'next-env.d.ts']),
])
