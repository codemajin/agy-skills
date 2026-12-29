# Chapter 8: SSR, Hydration & Rendering (Items 49-54)

## Item 49: Avoid browser APIs and side effects requiring cleanup in `setup`
Only `setup` (and `beforeCreate` / `created`) runs on the server; `onMounted` and `onUnmounted` do not.
```ts
// Don't (top-level in setup)
const w = window.innerWidth
const saved = localStorage.getItem('theme')
setInterval(tick, 1000)              // Leaks and never stops on the server
// Do
const theme = useCookie('theme', { default: () => 'light' })   // Nuxt: same value on SSR and client
onMounted(() => {
  const id = setInterval(tick, 1000)
  onUnmounted(() => clearInterval(id))
})
```
Guarding with `import.meta.client` avoids runtime crashes, but if server and client render different markup it still causes a hydration mismatch (Item 50).

## Item 50: Fix hydration mismatches at their root cause
| Symptom / Cause | Fix |
|---|---|
| Invalid HTML nesting (e.g., `<div>` inside `<p>`) | Fix markup (`effective-html`) |
| `Math.random()`, `Date.now()`, or `new Date()` in rendered output | `useState('r', () => Math.random())`, `<NuxtTime>`, or `<ClientOnly>` + `onMounted` |
| Branching on `localStorage` or window width | `useCookie` or CSS media queries |
| Browser-only libraries | Dynamically `import()` inside `onMounted` |
| Timezone / locale-dependent formatting | Format client-only or specify an explicit timezone on both server and client |
| iOS Safari auto-linking phone numbers | `format-detection` meta tag and explicit `tel:` links |
| Unavoidable minor differences | `data-allow-mismatch` (Vue 3.5+; can narrow to `"text"`, etc.)—use sparingly |
| Random IDs | `useId()` |

Always provide `#fallback` on `<ClientOnly>` to minimize Cumulative Layout Shift (CLS).

## Item 51: Choose per-route rendering modes with `routeRules`
```ts
export default defineNuxtConfig({
  routeRules: {
    '/': { prerender: true },
    '/blog/**': { isr: 3600 },
    '/products/**': { swr: 600 },
    '/admin/**': { ssr: false },
  },
})
```
- Use SSR or SSG for pages where load speed and SEO matter (pure SPAs have slower initial paint).
- Never enable `swr`, `isr`, or `cache` on pages whose content varies per user (one user's response will be cached and served to others). As of Nuxt 4.6.4, these rules apply only to `GET`/`HEAD`.

## Item 52: Use `Lazy` components and delayed hydration
```vue
<LazyCommentList v-if="showComments" />          <!-- Defers loading JS until needed -->
<LazyHeavyChart hydrate-on-visible />            <!-- Defers hydration until visible -->
```
In standalone Vue (3.5+), use `defineAsyncComponent({ loader: () => import('./X.vue'), hydrate: hydrateOnVisible() })`. In Nuxt 4.6, `experimental.stripNeverHydratedData` omits payload data for `hydrate-never` subtrees.

## Item 53: Keep plugins minimal and mark async plugins `parallel`
Plugins execute during hydration, so heavy initialization blocks rendering. Prefer composables or `utils/` whenever a plugin is unnecessary. Mark async plugins with `parallel: true`:
```ts
export default defineNuxtPlugin({ name: 'analytics', parallel: true, async setup() { /* ... */ } })
```
Do not load third-party scripts in plugins; control loading timing with Nuxt Scripts (Item 64).

## Item 54: Handle SSR for `Teleport` and custom directives
- `Teleport` content is excluded from SSR output by default. Target a dedicated container (`#teleports`) instead of `<body>`. Use `<Teleport defer>` (Vue 3.5+) when targeting elements rendered later in the tree. In Nuxt, use `<Teleport to="#teleports">`.
- Custom directives that manipulate the DOM directly are ignored during SSR. Implement `getSSRProps` if attributes must be rendered on the server.
- Sources: https://vuejs.org/guide/scaling-up/ssr.html , https://nuxt.com/docs/4.x/guide/best-practices/hydration , https://nuxt.com/docs/4.x/guide/best-practices/performance , https://nuxt.com/docs/4.x/guide/best-practices/plugins , https://blog.vuejs.org/posts/vue-3-5
