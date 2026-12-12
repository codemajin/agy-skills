# Chapter 2: Reactivity (Items 7-14)

## Table of Contents
- Item 7: Prefer `ref` by default
- Item 8: Know the limits of `reactive`
- Item 9: Know ref unwrapping rules
- Item 10: Use `shallowRef` for large immutable data
- Item 11: Keep `computed` pure and stable
- Item 12: Use a getter as `watch` source and `onWatcherCleanup` for cleanup
- Item 13: Read updated DOM after `nextTick`
- Item 14: Do not mix reactive Proxies with raw objects

## Item 7: Prefer `ref` by default
Vue officially recommends `ref()` as the primary API: it handles primitives, allows replacing the entire value, and preserves reactivity when destructured or passed around.
```ts
const count = ref(0)
const user = ref<User | undefined>()   // Provide a type argument when there is no initial value: Ref<User | undefined>
```

## Item 8: Know the limits of `reactive`
```ts
// Don't
const state = reactive({ count: 0 })
let { count } = state           // Becomes a plain number; reactivity is lost
let s = reactive({ a: 1 }); s = reactive({ a: 2 })   // Tracking on the original reference is lost
callSomething(state.count)      // Passes a plain value
// Do
const count = ref(0)
const { a, b } = toRefs(state)   // Use toRefs to destructure reactive into refs
callSomething(() => state.count) // Pass a getter
```
- Limit `reactive` to cohesive state objects (such as form state) that are always accessed via `state.x`.

## Item 9: Know ref unwrapping rules
- A `ref` assigned as a property of a `reactive` object is automatically unwrapped. Refs inside arrays or `Map`s are **not** unwrapped (`.value` is required).
- In templates, only top-level ref properties are unwrapped. `{{ obj.id + 1 }}` (where `obj.id` is a `ref`) evaluates to `"[object Object]1"`. Destructure into a top-level binding first.

## Item 10: Use `shallowRef` for large immutable data
Use `shallowRef` when rendering touches tens of thousands of properties or when an external library manages the state.
```ts
const rows = shallowRef<Row[]>([])
rows.value.push(r)              // Don't: does not trigger updates
rows.value = [...rows.value, r] // Do: replace the root reference
triggerRef(rows)                // Alternatively, mutate in place and trigger manually
```
In Nuxt 4, `data` returned by `useFetch` / `useAsyncData` is also a `shallowRef` (Item 43).

## Item 11: Keep `computed` pure and stable
- Never cause side effects (mutating state, fetching data, manipulating the DOM) inside `computed`, and never mutate the returned value.
- Since Vue 3.4, `computed` only notifies dependents when the computed value actually changes. Returning a fresh object every time always triggers notifications; return the previous value when the content is equal (still compute all inputs each time so dependencies are tracked).
```ts
const view = computed((old) => {
  const next = { isEven: count.value % 2 === 0 }
  return old && old.isEven === next.isEven ? old : next
})
```

## Item 12: Use a getter as `watch` source and `onWatcherCleanup` for cleanup
```ts
const { id } = defineProps<{ id: string }>()
watch(id, load)          // Don't: passes a plain value (compiler warns)
watch(() => id, load)    // Do

watch(() => id, async (v) => {
  const ctrl = new AbortController()
  onWatcherCleanup(() => ctrl.abort())     // Vue 3.5+: aborts stale requests
  result.value = await fetchItem(v, { signal: ctrl.signal })
}, { immediate: true })
```
- Use `watchEffect` when dependencies are obvious; use `watch` when you need the previous value or lazy execution.
- `onWatcherCleanup` must be called synchronously inside the watcher callback (cannot be called after an `await`). To register cleanup after an `await`, use the callback's third argument `onCleanup`.
- `watchEffect` only tracks dependencies accessed synchronously (before the first `await` in an `async` callback).
- `watch` is shallow by default. Add `deep` (in Vue 3.5+, a number can limit depth) to watch nested mutations, keeping in mind it is expensive on large structures. Use `flush: 'post'` when reading updated DOM.
- Watchers created asynchronously (e.g., inside `setTimeout`) are not bound to the component lifecycle and must be stopped manually using the returned stop handle. As a rule, create watchers synchronously in `setup`.
- Source: https://vuejs.org/guide/essentials/watchers.html

## Item 13: Read updated DOM after `nextTick`
DOM updates are batched asynchronously. If you need to read the DOM right after `count.value++`, `await nextTick()` first.

## Item 14: Do not mix reactive Proxies with raw objects
`reactive(raw) !== raw`. Mutating the raw object does not trigger reactivity; always work through the Proxy. Wrap external class instances (maps, editors, etc.) with `markRaw` or store them in `shallowRef` to avoid deep proxying.
- Sources: https://vuejs.org/guide/essentials/reactivity-fundamentals.html , https://vuejs.org/guide/best-practices/performance.html , https://blog.vuejs.org/posts/vue-3-5
