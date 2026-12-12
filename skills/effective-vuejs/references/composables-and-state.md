# Chapter 4: Composables (Items 25-29) & Chapter 5: State Management (Items 30-35)

## Table of Contents
- Item 25: Only extract stateful logic into `useXxx`
- Item 26: Accept `MaybeRefOrGetter` arguments and read them with `toValue`
- Item 27: Return a plain object of `ref`s
- Item 28: Run DOM side effects in `onMounted` and clean them up
- Item 29: Call composables synchronously in `setup`; never use mixins
- Item 30: Place state as close to where it is used as possible
- Item 31: Never put state in module scope under SSR
- Item 32: Use `useState(key)` with serializable values for shared Nuxt state
- Item 33: Use `callOnce` for async initialization
- Item 34: Return all state from Pinia setup stores
- Item 35: Destructure stores with `storeToRefs`; do not use Vuex for new code

## Item 25: Only extract stateful logic into `useXxx`
Name composables with a `use` prefix (`camelCase`). Stateless functions (formatting, pure calculations) belong in regular `utils/`. In Nuxt, top-level files in `app/composables/` are auto-imported.

## Item 26: Accept `MaybeRefOrGetter` arguments and read them with `toValue`
```ts
import { ref, shallowRef, toValue, watch, type MaybeRefOrGetter } from 'vue'
export function useSearch(query: MaybeRefOrGetter<string>, { delay = 300 }: { delay?: number } = {}) {
  const results = shallowRef<Item[]>([])
  const error = shallowRef<unknown>()
  const isLoading = ref(false)
  watch(() => toValue(query), (q, _old, onCleanup) => {
    const ctrl = new AbortController()
    isLoading.value = true
    const timer = setTimeout(async () => {
      try {
        const data = await searchApi(q, { signal: ctrl.signal })
        if (ctrl.signal.aborted) return          // Discard stale results even if an API ignores signal
        results.value = data
        error.value = undefined
      } catch (e) {
        if (ctrl.signal.aborted) return          // Do not treat AbortError from cancellation as an error
        results.value = []
        error.value = e
      } finally {
        if (!ctrl.signal.aborted) isLoading.value = false
      }
    }, delay)
    onCleanup(() => { clearTimeout(timer); ctrl.abort() })   // On next input or unmount
  }, { immediate: true })
  return { results, error, isLoading }
}
// Callers: useSearch('vue') / useSearch(qRef) / useSearch(() => props.q, { delay: 500 })
```
- To prevent stale results from overwriting newer ones: (1) cancel timers and in-flight requests in cleanup, and (2) check `signal.aborted` after `await`. Omitting (2) lets stale results win when an implementation or mock ignores `signal`.
- Take the primary reactive input (ref or getter) as the first argument, and configuration as an options object (so adding options does not break callers).
Track dependencies with `watch(() => toValue(x))` or by calling `toValue(x)` inside `watchEffect`. Calling `toValue` once during `setup` will not track future updates.

## Item 27: Return a plain object of `ref`s
Return `{ x, y }`. Returning `reactive({...})` breaks reactivity when callers destructure the result. Callers who want property-style access can wrap it with `reactive(useMouse())`. Wrap values that callers should not mutate with `readonly(x)`.

## Item 28: Run DOM side effects in `onMounted` and clean them up
```ts
export function useEventListener(target: EventTarget, type: string, fn: EventListener) {
  onMounted(() => target.addEventListener(type, fn))
  onUnmounted(() => target.removeEventListener(type, fn))
}
```
Mount hooks do not run during SSR, so keep `window` and `document` access inside `onMounted` (Item 49). If VueUse (`@vueuse/core` 15) already provides the composable, use it instead of reimplementing.

## Item 29: Call composables synchronously in `setup`; never use mixins
Call composables synchronously inside `<script setup>` / `setup()` so they bind to the active component instance and clean up automatically. In `<script setup>` specifically, calls after `await` still work, but never call composables inside event handlers or `setTimeout`. Do not use mixins in Vue 3 (unclear property provenance, name collisions, implicit coupling).

## Item 30: Place state as close to where it is used as possible
| Situation | Where to Put State |
|---|---|
| Used within a single component | Local `ref` |
| Shared between parent and child | `props` + `emit` / `defineModel` |
| Shared across a subtree | `provide` / `inject` (`InjectionKey`) |
| Small shared state carried from SSR to client in Nuxt | `useState(key)` |
| App-wide state needing DevTools, HMR, or plugins | Pinia |
| Server data cache | `useFetch` / `useAsyncData` (Nuxt) or Pinia Colada (Item 48); do not manually duplicate into Pinia |

## Item 31: Never put state in module scope under SSR
```ts
// Don't (Nuxt / SSR): shared across all server requests, leaking data between users
const user = ref<User | null>(null)
export const useUser = () => user
// Do
export const useUser = () => useState<User | null>('user', () => null)
```
Severity is `Critical` (cross-user data leak). Acceptable only in pure client-side SPAs, never in Nuxt. For custom Vue SSR setups, create a fresh app, router, and store per request.

## Item 32: Use `useState(key)` with serializable values for shared Nuxt state
Values are serialized into the payload as JSON, so do not store class instances, functions, Symbols, or `Map`s. Keys must be unique across the app. Never store secrets in `useState` (it is sent to the client).

## Item 33: Use `callOnce` for async initialization
```vue
<script setup lang="ts">
const config = useState<SiteConfig>('config')
await callOnce(async () => { config.value = await $fetch('/api/config') })
</script>
```
Invoke Pinia initialization actions from `callOnce` as well, never inside a `useAsyncData` handler (Item 47).

## Item 34: Return all state from Pinia setup stores
```ts
export const useCartStore = defineStore('cart', () => {
  const items = ref<CartItem[]>([])
  const total = computed(() => items.value.reduce((s, i) => s + i.price * i.qty, 0))
  function add(item: CartItem) { items.value.push(item) }
  return { items, total, add }    // Do not keep state private or wrap it in readonly
})
```
- Use unique store IDs, name functions `useXxxStore`, and keep one store per file. You may use router or injected values inside a store, but do not return them.
- Pinia 4 is ESM only and requires `@vue/devtools-api` v8 alongside it. In Nuxt, run `npx nuxt module add pinia` (`@pinia/nuxt` 1.x requires `pinia ^4.1.0`).

## Item 35: Destructure stores with `storeToRefs`; do not use Vuex for new code
```ts
const cart = useCartStore()
const { items, total } = storeToRefs(cart)   // state and getters
const { add } = cart                           // actions can be destructured directly
const { items: broken } = cart                 // Don't: loses reactivity
```
Vuex is in maintenance mode. Use Pinia for new code; for existing Vuex stores, only propose migration.
- Sources: https://vuejs.org/guide/reusability/composables.html , https://vuejs.org/guide/scaling-up/state-management.html , https://vuejs.org/guide/scaling-up/ssr.html , https://pinia.vuejs.org/core-concepts/ , https://nuxt.com/docs/4.x/getting-started/state-management
