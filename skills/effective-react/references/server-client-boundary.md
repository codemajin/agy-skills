# Chapter 6: Server and Client Boundaries (Items 36–41)

## Table of Contents
- Item 36: Default to Server Components
- Item 37: Keep `'use client'` at the leaves
- Item 38: Pass minimal serializable props across the boundary
- Item 39: Pass Server Components via `children`
- Item 40: Make Providers Client Components and place them deep
- Item 41: Prevent environment leakage with `server-only`

Sources: https://nextjs.org/docs/app/getting-started/server-and-client-components, https://react.dev/reference/rsc/use-server, https://react.dev/blog/2026/09/09/react-19-3

## Item 36: Default to Server Components
| Needs a Client Component | Keep as a Server Component |
|---|---|
| `useState`, `useReducer`, event handlers | Fetching from DBs or internal APIs |
| `useEffect`, `useLayoutEffect`, custom hooks | Logic using secrets (API keys, tokens) |
| `window`, `localStorage`, `navigator` | Static rendering, Markdown parsing, heavy formatting libraries |

Layouts and pages under `app/` are Server Components by default. Server Components can be `async` and `await` directly.

## Item 37: Keep `'use client'` at the leaves
`'use client'` defines a module graph boundary: everything that file imports or renders directly is pulled into the client bundle.
```tsx
// app/layout.tsx (remains a Server Component)
import Search from './search'   // Only search.tsx has 'use client'
import Logo from './logo'
export default function Layout({ children }: { children: React.ReactNode }) {
  return <><nav><Logo /><Search /></nav><main>{children}</main></>
}
```
- Never mark an entire `layout` or `page` with `'use client'` (forfeits server data fetching and secret isolation, and bloats client JS).
- Files using hooks or event handlers without `'use client'` fail the build. Conversely, do not add `'use client'` to files that don't need it.
- Place `'use client'` at the very top of the file, before any imports.

## Item 38: Pass minimal serializable props across the boundary
- Only React-serializable values can cross into Client Components (primitives, plain objects, arrays, `Date`, `Map`, `Set`, `Promise`, Server Functions, JSX). Functions and class instances cannot.
- Props are serialized into the RSC payload sent to the browser. Passing raw DB rows or session objects exposes unrendered columns (potentially **Critical**; Item 57).
```tsx
// Don't
<Profile user={userRow} />                 // Exposes passwordHash, email, etc. in RSC payload
// Do
<Profile user={{ name: userRow.name, avatarUrl: userRow.avatarUrl }} />
```
- Do not type Client Component props with overly broad types like `User`; type only the fields actually needed.

## Item 39: Pass Server Components via `children`
When a Client Component (modal, tabs, drawer) wraps server-rendered content, pass the Server Component via `children` or a prop slot instead of importing it in the Client file.
```tsx
// page.tsx (Server)
<Modal><Cart /></Modal>         // Cart renders on the server; only its output is passed
```

## Item 40: Make Providers Client Components and place them deep
Context is unavailable in Server Components. Create a `'use client'` Provider and wrap only `{children}` (not the entire `<html>` tree).
```tsx
'use client'
export const ThemeContext = createContext<'light' | 'dark'>('light')
export function ThemeProvider({ children }: { children: React.ReactNode }) {
  return <ThemeContext value="dark">{children}</ThemeContext>
}
```
In React 19.3+, Server Components can render a Context imported from a `'use client'` module directly (`<UserContext value={user}>`).
To share server-fetched data on the client, pass a Promise via Context and read it with `use()` (Item 26).

## Item 41: Prevent environment leakage with `server-only`
```ts
// lib/data.ts
import 'server-only'                 // Triggers a build error if imported from a Client Component
export async function getData() { /* uses process.env.API_KEY */ }
```
- Always import `server-only` in your DAL, session utilities, and modules handling secrets. It can also be used in `'use server'` files.
- Environment variables without `NEXT_PUBLIC_` evaluate to empty/undefined on the client (breaking runtime behavior and signaling misplaced secrets).
- Mark browser-only modules with `client-only`.
- Wrap third-party interactive components that lack `'use client'` by re-exporting them from your own `'use client'` file.
