// Vitest config template for Nuxt 4 + @nuxt/test-utils 4 (effective-vuejs Item 67)
// npm i -D @nuxt/test-utils vitest @vue/test-utils happy-dom playwright-core
// Split tests into test/unit (no Nuxt runtime), test/nuxt (mountSuspended, etc.), and test/e2e (setup/$fetch/createPage)
import { defineConfig } from 'vitest/config'
import { defineVitestProject } from '@nuxt/test-utils/config'

export default defineConfig({
  test: {
    projects: [
      { test: { name: 'unit', include: ['test/unit/**/*.{test,spec}.ts'], environment: 'node' } },
      { test: { name: 'e2e', include: ['test/e2e/**/*.{test,spec}.ts'], environment: 'node' } },
      await defineVitestProject({
        test: { name: 'nuxt', include: ['test/nuxt/**/*.{test,spec}.ts'] },   // defineVitestProject sets the nuxt environment
      }),
    ],
  },
})
