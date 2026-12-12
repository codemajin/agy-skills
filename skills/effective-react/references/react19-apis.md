# Chapter 4: React 19 APIs (Items 24–30)

## Table of Contents
- Item 24: Build forms with `action` and `useActionState`
- Item 25: Use `isPending` / `useFormStatus` for pending state and `useOptimistic` for optimistic updates
- Item 26: Read Promises and Context with `use`
- Item 27: Choose between Transitions and `useDeferredValue`
- Item 28: Hide UI while preserving state with `Activity`
- Item 29: Apply `ViewTransition` to Transition updates
- Item 30: Isolate browser-only code with `browser()` or Effects

Sources: https://react.dev/blog/2024/12/05/react-19, https://react.dev/blog/2025/10/01/react-19-2, https://react.dev/blog/2026/09/09/react-19-3, https://react.dev/reference/react/useTransition

Version requirements: Items 24–27 are stable in 19.0; Item 28 and `useEffectEvent` in 19.2; Item 29 and `browser()` in 19.3. Verify the React version before using them.

## Item 24: Build forms with `action` and `useActionState`
```tsx
'use client'
import { useActionState } from 'react'
import { updateName } from './actions'           // (prevState, formData) => Promise<State>

type State = { error?: string; ok?: boolean }
export function NameForm() {
  const [state, formAction, isPending] = useActionState<State, FormData>(updateName, {})
  return (
    <form action={formAction}>
      <input name="name" required />
      <button disabled={isPending}>Save</button>
      {state.error && <p role="alert">{state.error}</p>}
    </form>
  )
}
```
- The action receives `(prevState, formData)` and returns the next state. Return validation errors as values rather than throwing (Item 52).
- On success, React automatically resets the form. To preserve input values, pass them back from state via `defaultValue` or account for `requestFormReset` behavior.
- In SPAs (without Server Actions), any `async` function can be passed to `action`.

## Item 25: Use `isPending` / `useFormStatus` for pending state and `useOptimistic` for optimistic updates
- `useFormStatus()` (`react-dom`) reads the status of the enclosing `<form>`, so extract the submit button into a child component.
- Optimistic updates:
```tsx
const [optimisticTodos, addOptimistic] = useOptimistic(todos, (state, t: Todo) => [...state, t])
async function action(formData: FormData) {
  addOptimistic({ id: crypto.randomUUID(), title: String(formData.get('title')), pending: true })
  await createTodo(formData)            // Automatically reverts to real state on failure
}
```

## Item 26: Read Promises and Context with `use`
- Create a Promise on the server without `await`ing it, pass it to a Client Component, read it with `use(promise)`, and wrap in `<Suspense>` (Item 43).
- Do not create Promises during render (a new Promise is created on every render). Only pass Promises created on the server or by a caching library.
- `use(Context)` can be called conditionally or after early returns.

## Item 27: Choose between Transitions and `useDeferredValue`
| Situation | API to Use |
|---|---|
| You own the state setter (tab switch, filter toggle) | `const [isPending, startTransition] = useTransition()` |
| You receive a value via props or hooks (rendering a heavy list from a search query) | `const deferred = useDeferredValue(query)` |

- Never update controlled text input state inside a Transition (split into synchronous input state and Transition-updated state).
- Wrap state updates after an `await` inside another `startTransition`. Async actions do not guarantee completion order; use `useActionState` or a form `action` when ordering matters.
- Do not disable the input while pending—reflect pending state visually via `isPending`, or via `query !== deferred` for `useDeferredValue`.
- For the complete input-driven data-fetching pattern, see Item 20.

## Item 28: Hide UI while preserving state with `Activity`
```tsx
<Activity mode={tab === 'posts' ? 'visible' : 'hidden'}><Posts /></Activity>
```
While `hidden`, React unmounts Effects, defers updates, and preserves component state and DOM. Use for pre-rendering upcoming screens or preserving in-progress form state across tabs.
With Next.js Cache Components, navigated-away routes are preserved via `Activity` (see "UI state retention" in Item 49).

## Item 29: Apply `ViewTransition` to Transition updates
```tsx
<ViewTransition update="auto" default="none">
  <Suspense fallback={<Skeleton />}><Content /></Suspense>
</ViewTransition>
```
Only updates triggered by `startTransition`, `Suspense` reveals, or `useDeferredValue` animate (ordinary `setState` does not).
Use `addTransitionType('next')` to customize animations by transition reason. DOM only. In Next 16.3+, App Router supports `ViewTransition` out of the box (`experimental.viewTransition` was removed).

## Item 30: Isolate browser-only code with `browser()` or Effects
Reading values that differ between server and client (`localStorage`, timezone, window dimensions) during render causes hydration mismatches (Item 64).
```tsx
import { use } from 'react'
import { browser } from 'react-dom'       // React 19.3+
function LocalTime() {
  use(browser())                            // Renders nearest Suspense fallback on the server
  return <p>{Intl.DateTimeFormat().resolvedOptions().timeZone}</p>
}
// <Suspense fallback={<p>…</p>}><LocalTime /></Suspense>
```
Below React 19.3, provide a server snapshot to `useSyncExternalStore`, render after an Effect, or (in Next.js Client Components) use `dynamic(() => import(...), { ssr: false })`.
