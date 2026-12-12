# Chapter 10 (Part 2): Testing & Tooling (Items 66-68)

## Item 66: Test behavior (Vitest + Vue Test Utils)
- Use Vitest and `@vue/test-utils` for unit and component tests (recommended; `@testing-library/vue` has issues with async components using `Suspense`), and Playwright for E2E tests.
- Test through the public interface (`props`, `emits`, `slots`, rendered output) using real user interactions (clicks, typing). Do not assert private state or internal methods, and do not rely solely on snapshots.
```ts
// Component unit test: SearchBox handles only input and v-model
import { mount, flushPromises } from '@vue/test-utils'
import { vi } from 'vitest'
test('emits update:modelValue on input', async () => {
  const wrapper = mount(SearchBox, { props: { modelValue: '' } })
  await wrapper.find('input').setValue('vue')
  expect(wrapper.emitted('update:modelValue')?.at(-1)).toEqual(['vue'])
})
// Integration test: mock search API in App and verify results render with fake timers
vi.mock('../api', () => ({ searchProducts: vi.fn(async () => [{ id: '1', name: 'Vue', price: 1 }]) }))
test('renders results 300ms after input', async () => {
  vi.useFakeTimers()
  const wrapper = mount(App)
  await wrapper.find('input').setValue('vue')
  await vi.advanceTimersByTimeAsync(300); await flushPromises()
  expect(wrapper.findAll('[data-testid="result"]')).toHaveLength(1)
  vi.useRealTimers()
})
```
- Mock external network calls such as `fetch` (`vi.stubGlobal('fetch', ...)` or MSW). Never call live external APIs.
- Composables: call reactivity-only composables directly in tests. Wrap composables that use lifecycle hooks or `inject` with `withSetup`:
```ts
export function withSetup<T>(composable: () => T) {
  let result!: T
  const app = createApp({ setup() { result = composable(); return () => {} } })
  app.mount(document.createElement('div'))
  return [result, app] as const      // Call app.unmount() at the end of the test
}
```
- Template: for a Vue SPA, add `test: { environment: 'happy-dom' }` to `vite.config.ts` or create a `vitest.config.ts`.

## Item 67: Configure Nuxt tests with `@nuxt/test-utils` `projects`
```bash
npm i -D @nuxt/test-utils vitest @vue/test-utils happy-dom playwright-core
```
Copy `assets/vitest.config.nuxt.ts` to `vitest.config.ts` (3-project layout: `unit`, `nuxt`, `e2e`).
```ts
// test/nuxt/PostCard.test.ts
import { mountSuspended, mockNuxtImport, registerEndpoint } from '@nuxt/test-utils/runtime'
registerEndpoint('/api/posts/1', () => ({ id: '1', title: 'Hello' }))
const { useUserMock } = vi.hoisted(() => ({ useUserMock: vi.fn(() => ref({ name: 'a' })) }))
mockNuxtImport('useUser', () => useUserMock)
it('displays the title', async () => {
  const wrapper = await mountSuspended(PostPage, { route: '/posts/1' })
  expect(wrapper.text()).toContain('Hello')
})
```
- Organize tests into `test/unit`, `test/nuxt`, and `test/e2e` and select environments via `include` (do not rely on `// @vitest-environment` comments). Never mix runtime helpers and E2E helpers in the same file.
- `mockNuxtImport` can only be called once per import per file. Use `vi.hoisted` to swap implementations per test. Restore mocks after each test, and reset global state since the Nuxt app instance is shared across tests.
- In E2E tests, use `setup`, `$fetch`, and `createPage` from `@nuxt/test-utils/e2e` and wait for hydration before interacting (`waitUntil: 'hydration'`).

## Item 68: Run lint and type checking in CI
| Target | Command | Configuration |
|---|---|---|
| Vue SPA types | `vue-tsc --noEmit` (`vue-tsc -b` with project references) | TS 6.x (Item 3) |
| Nuxt types | `npx nuxi typecheck` (Nuxt 4 splits via project references) | Include `vue-tsc` and `typescript@~6` in `devDependencies` |
| Vue SPA lint | `npx eslint .` | `assets/eslint.config.vue.mjs` (`eslint-plugin-vue` `flat/recommended` + `@vue/eslint-config-typescript`) |
| Nuxt lint | `npx eslint .` | `npx nuxt module add eslint` (`@nuxt/eslint`) generates `.nuxt/eslint.config.mjs`; wrap with `withNuxt()` in `assets/eslint.config.nuxt.mjs` |
| Static check | `python3 <this-skill-dir>/scripts/check_vue.py .` | Bundled with this skill |
| Tests | `npx vitest run` | Items 66, 67 |
- If the project already uses another linter config (Biome, oxlint, antfu config, etc.), follow it rather than replacing it.
- `eslint-plugin-vue` 10 supports ESLint 8.57 / 9 / 10 flat config. Do not use legacy `.eslintrc` for new setups.
- Sources: https://vuejs.org/guide/scaling-up/testing.html , https://nuxt.com/docs/4.x/getting-started/testing , https://eslint.nuxt.com/packages/config , npm (`eslint-plugin-vue` 10.12.1 `peerDependencies`)
