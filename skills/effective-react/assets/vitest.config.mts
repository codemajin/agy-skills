// vitest.config.mts — Shared Next.js / Vite config (Vitest + React Testing Library + jsdom)
// Source: https://nextjs.org/docs/app/guides/testing/vitest
// npm i -D vitest @vitejs/plugin-react jsdom @testing-library/react @testing-library/dom
//   If using tsconfig paths (such as @/), also install vite-tsconfig-paths and add it to plugins.
// Vitest does not support async Server Components; verify those with Playwright E2E tests (Item 66).
import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
// import tsconfigPaths from 'vite-tsconfig-paths'

export default defineConfig({
  plugins: [/* tsconfigPaths(), */ react()],
  test: {
    environment: 'jsdom',
    globals: true, // Enables automatic RTL cleanup (afterEach)
    restoreMocks: true,
    // setupFiles: ['./vitest.setup.ts'], // For jest-dom matchers: import '@testing-library/jest-dom/vitest'
  },
})
