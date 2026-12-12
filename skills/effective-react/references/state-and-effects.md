# Chapter 3: State and Effects (Items 15–23)

## Table of Contents
- Item 15: Keep minimal state and compute derived values
- Item 16: Avoid contradictory state pairs
- Item 17: Don't copy props into state
- Item 18: Use Effects only for external synchronization
- Item 19: Handle events in event handlers
- Item 20: Prevent fetch races in Effects with cleanup
- Item 21: Extract non-reactive logic with `useEffectEvent`
- Item 22: Name custom hooks by purpose, not lifecycle
- Item 23: Read external stores with `useSyncExternalStore`
- Quick Reference: Do You Need That Effect?

Sources: https://react.dev/learn/choosing-the-state-structure, https://react.dev/learn/you-might-not-need-an-effect, https://react.dev/learn/reusing-logic-with-custom-hooks, https://react.dev/blog/2025/10/01/react-19-2, https://react.dev/reference/eslint-plugin-react-hooks/lints/set-state-in-effect

## Item 15: Keep minimal state and compute derived values
```tsx
// Don't: sync redundant state in an Effect (extra render, drift risk)
const [visible, setVisible] = useState<Todo[]>([])
useEffect(() => { setVisible(todos.filter(t => !t.done)) }, [todos])
// Do: compute during render; use useMemo only if expensive and no compiler
const visible = todos.filter(t => !t.done)
```
Store the selected item's ID rather than the object (`items.find` from `selectedId`). Flatten deeply nested state by ID.
The `set-state-in-effect` lint rule catches this pattern. Layout measurements reading from a ref (`useLayoutEffect` with `getBoundingClientRect` → `setState`) are an exception.

## Item 16: Avoid contradictory state pairs
```tsx
// Don't: isSending and isSent could both be true
// Do
type Status = 'typing' | 'sending' | 'sent'
const [status, setStatus] = useState<Status>('typing')
```

## Item 17: Don't copy props into state
`useState(props.color)` only reads the prop on initial mount. Use `props.color` directly. If you intentionally want an initial seed only, name the prop `initialColor` to make the intent explicit.

## Item 18: Use Effects only for external synchronization
Effects are for synchronizing with external systems (network, DOM APIs, subscriptions, timers, third-party widgets) while a component is mounted.
Always clean up connections, subscriptions, and timers in the returned cleanup function. Strict Mode runs mount → unmount → mount in development to verify cleanup correctness.
Run one-time app-wide initialization at module top level or guarded by a module-level flag, not inside an Effect.

## Item 19: Handle events in event handlers
Actions triggered because the user interacted (POST requests, notifications, navigation, notifying a parent) belong in event handlers. Putting them in Effects causes them to re-fire on reload or re-render.
```tsx
// Don't
useEffect(() => { if (submitted) post('/api/register', form) }, [submitted])
useEffect(() => { onChange(isOn) }, [isOn, onChange])
// Do
function handleSubmit(e: React.FormEvent) { e.preventDefault(); post('/api/register', form) }
function toggle(next: boolean) { setIsOn(next); onChange(next) }
```
For chained state updates (A changes → set B → set C), compute all next values together in the event handler.

## Item 20: Prevent fetch races in Effects with cleanup
Without cleanup, a slower older response can overwrite a newer result.
```tsx
useEffect(() => {
  const controller = new AbortController()
  fetchResults(query, { signal: controller.signal }).then(
    (r) => { if (!controller.signal.aborted) setResults({ query, items: r }) },   // Drops stale responses even if fetch/mock ignores signal
    (e) => { if (!controller.signal.aborted) setError(e) },
  )
  return () => controller.abort()
}, [query])
```
- Also check `aborted` inside `.then` (the fetch helper or mock might not honor `signal`).
- Store the result paired with the input it corresponds to so loading can be derived from `result?.query !== query`, avoiding synchronous `setLoading(true)` at the start of the Effect.
- Recommended pattern for input-driven search: synchronous state for the input, `useDeferredValue` for the search term (Item 27), and either an Effect with cleanup or TanStack Query for fetching. Add debouncing only if you need to reduce requests per keystroke (abort + deferred already prevent UI freezes and race conditions).
- Prefer framework data fetching (Next.js Server Components, loaders) or libraries (TanStack Query, SWR). If fetching in an Effect, wrap it in a custom hook like `useData(url)`.
- Calling `setLoading(true)` synchronously at the top of an Effect triggers lint errors; derive loading from missing results or set it in the event handler.

## Item 21: Extract non-reactive logic with `useEffectEvent`
Extract logic inside an Effect that needs the latest values without re-running the Effect when those values change (React 19.2+).
```tsx
const onConnected = useEffectEvent(() => showNotification('Connected', theme))
useEffect(() => {
  const conn = createConnection(roomId)
  conn.on('connected', () => onConnected())
  conn.connect()
  return () => conn.disconnect()
}, [roomId])          // Do not include Effect Events in the dependency array
```
Never wrap logic in `useEffectEvent` just to silence the linter. Declare it inside the same component or custom hook. Check the React version first—unavailable below 19.2.

## Item 22: Name custom hooks by purpose, not lifecycle
- Wrap Effects that synchronize with external systems in purpose-named hooks like `useOnlineStatus` or `useChatRoom`. Don't create hooks that just wrap a single `useState`.
- Never prefix a function with `use` if it doesn't call hooks. Custom hooks share logic, not state—each call gets isolated state (lift state up to share it).
- Wrap callback props passed into custom hooks with `useEffectEvent` so callers don't trigger Effect re-runs.
- Never build `useMount`, `useEffectOnce`, or `useUpdateEffect`—they hide missing dependencies from the linter.

## Item 23: Read external stores with `useSyncExternalStore`
```tsx
function subscribe(cb: () => void) {
  window.addEventListener('online', cb); window.addEventListener('offline', cb)
  return () => { window.removeEventListener('online', cb); window.removeEventListener('offline', cb) }
}
export function useOnlineStatus() {
  return useSyncExternalStore(subscribe, () => navigator.onLine, () => true)   // 3rd arg: server snapshot
}
```
Define `subscribe` as a stable module-level function.

## Quick Reference: Do You Need That Effect?
| What the Effect Does | Replacement |
|---|---|
| Compute from props/state and call `setState` | Compute during render (Item 15) |
| Clear state when a prop changes | `key` (Item 12) |
| Handle click or form submit | Event handler (Item 19) |
| Call a parent callback on state change | Call in the same handler, or lift state (Item 19) |
| Subscribe to an external store | `useSyncExternalStore` (Item 23) |
| Fetch data | Framework / data library; if Effect, add cleanup (Item 20) |
| Connections, subscriptions, timers, DOM widgets | Effect is appropriate (with cleanup, Item 18) |
