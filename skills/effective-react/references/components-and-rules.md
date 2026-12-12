# Chapter 2: Components and Rules of React (Items 7–14)

## Table of Contents
- Item 7: Keep rendering pure
- Item 8: Never mutate props, state, or hook values
- Item 9: Call hooks at the top level
- Item 10: Never call components directly or define them inside other components
- Item 11: Use stable IDs for list keys
- Item 12: Reset state with `key`
- Item 13: Accept `ref` as a prop and render `<Context value>`
- Item 14: Use destructuring for default values

Sources: https://react.dev/reference/rules, https://react.dev/learn/preserving-and-resetting-state, https://react.dev/blog/2024/12/05/react-19

## Item 7: Keep rendering pure
Given the same props, state, and context, a component must return the same JSX. React may invoke render multiple times (twice in Strict Mode), and React Compiler relies on purity.
```tsx
// Don't: side effects and mutating module variables during render
let count = 0
function Cup() { count++; document.title = 'x'; return <p>#{count}</p> }
// Do: render purely from inputs; move side effects to event handlers or Effects
function Cup({ guest }: { guest: number }) { return <p>#{guest}</p> }
```
Calling `Math.random()` or `Date.now()` directly during render is also impure. ESLint's `purity` and `globals` rules catch these.

## Item 8: Never mutate props, state, or hook values
```tsx
// Don't
items.push(newItem); setItems(items)
props.user.name = 'x'
// Do
setItems([...items, newItem])
setUser({ ...user, name: 'x' })
```
Never mutate values passed to hooks, returned by hooks, or passed into JSX afterward (caught by the `immutability` lint rule).

## Item 9: Call hooks at the top level
Never call hooks inside conditions, loops, nested functions, or after early returns. Only call hooks from React components or custom hooks starting with `use`. `use()` is the exception and may be called conditionally (Item 26).
```tsx
// Don't
if (!user) return <Login />
const [name, setName] = useState('')
// Do
const [name, setName] = useState('')
if (!user) return <Login />
```

## Item 10: Never call components directly or define them inside other components
```tsx
// Don't
function Page() {
  function Row() { const [open, setOpen] = useState(false); /* ... */ }  // New identity each render → resets state
  return <div>{Header()}<Row /></div>                                   // Direct call shifts hook ownership
}
// Do: define at module top level and render as JSX
function Row() { /* ... */ }
function Page() { return <div><Header /><Row /></div> }
```
ESLint's `static-components` and `component-hook-factories` rules catch these.

## Item 11: Use stable IDs for list keys
Using array indices as keys in lists that reorder, insert, or delete items causes state and input values to shift to the wrong rows. Use stable data IDs. Never generate random keys during render (`Math.random()`, `crypto.randomUUID()`).
```tsx
{todos.map(todo => <TodoItem key={todo.id} todo={todo} />)}
```
For purely static lists that never change, index keys work, but still prefer an ID whenever one exists.

## Item 12: Reset state with `key`
State is tied to a component's position in the tree. When switching to a different entity should reset state, change `key` instead of clearing state in an Effect.
```tsx
// Don't
useEffect(() => { setComment('') }, [userId])
// Do
<Profile key={userId} userId={userId} />
```

## Item 13: Accept `ref` as a prop and render `<Context value>`
```tsx
function TextInput({ ref, ...props }: React.ComponentProps<'input'>) {
  return <input ref={ref} {...props} />
}
const ThemeContext = createContext<'light' | 'dark'>('light')
<ThemeContext value="dark">{children}</ThemeContext>
```
- Ref callbacks can return a cleanup function (`ref={el => { /* attach */ return () => { /* detach */ } }}`).
- Existing `forwardRef` and `<Context.Provider>` still work; do not bulk-rewrite them unless requested (report as Low). Libraries supporting React 18 must keep `forwardRef`.

## Item 14: Use destructuring for default values
In React 19, `defaultProps` and `propTypes` are ignored on function components.
```tsx
function Heading({ text = 'Hello', level = 2 }: { text?: string; level?: 2 | 3 }) { /* ... */ }
```
