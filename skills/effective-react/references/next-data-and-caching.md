# Chapter 7: Data Fetching and Caching (Items 42–50)

## Table of Contents
- Prerequisite: Which Caching Model?
- Item 42: Fetch on the server and parallelize
- Item 43: Place Suspense close to slow data
- Item 44: Deduplicate per-request work with `React.cache`
- Item 45: Always pair `use cache` with `cacheLife`
- Item 46: Read runtime APIs outside `use cache` and pass values as arguments
- Item 47: Never mix per-user data in public caches
- Item 48: Call `updateTag` or `revalidateTag(tag, profile)` after mutations
- Item 49: Migrate legacy route segment configs
- Item 50: Add a client data cache only when needed

Sources: https://nextjs.org/docs/app/getting-started/fetching-data, https://nextjs.org/docs/app/getting-started/caching, https://nextjs.org/docs/app/getting-started/revalidating, https://nextjs.org/docs/app/api-reference/directives/use-cache, https://nextjs.org/docs/app/guides/migrating-to-cache-components, https://nextjs.org/blog/next-16-4, https://tanstack.com/query/latest/docs/framework/react/guides/advanced-ssr

## Prerequisite: Which Caching Model?
| | Cache Components (`cacheComponents: true`) | Legacy Model |
|---|---|---|
| Versions | Next 16+. Recommended for all apps in 16.4, default ON in `create-next-app`, planned default in Next 17 | Next 15 and earlier, or Next 16 without the flag |
| Caching | Opt-in via `'use cache'` + `cacheLife` + `cacheTag`; everything else runs per request | `fetch` `cache` / `next.revalidate`, `unstable_cache`, route segment configs |
| Static vs. Dynamic | Mixed within a single page (Partial Prerendering); runtime data lives inside `<Suspense>` | Per-route; reading cookies makes the entire route dynamic |

Enabling Cache Components on an existing app is a decision needed (it changes runtime behavior; Item 49). Also set `partialPrefetching` explicitly (omitting it emits a warning; set `false` only while migrating an app that adopted Cache Components earlier).

## Item 42: Fetch on the server and parallelize
```tsx
export default async function Page({ params }: PageProps<'/artist/[id]'>) {
  const { id } = await params
  const artistP = getArtist(id)          // Kick off in parallel
  const albumsP = getAlbums(id)
  const [artist, albums] = await Promise.all([artistP, albumsP])   // Use allSettled if partial failure is acceptable
  return <Artist artist={artist} albums={albums} />
}
```
- Never `await` independent fetches sequentially (waterfalls). Preload pattern: call `export const preload = (id: string) => { void getItem(id) }` early.
- Never `fetch` your own Route Handlers from Server Components (unnecessary HTTP round trip)—call DAL functions directly.
- Identical `fetch` calls within the same render pass are automatically deduplicated.

## Item 43: Place Suspense close to slow data
```tsx
export default function Page() {
  return (
    <>
      <Header />                                         {/* Renders immediately */}
      <Suspense fallback={<PostsSkeleton />}><Posts /></Suspense>
    </>
  )
}
```
- `loading.js` wraps the entire page. If a `layout` reads cookies or uncached data, `loading.js` in the same segment won't show—push `layout` awaits down into child components wrapped in `<Suspense>`.
- Passing a Promise to a Client Component and reading it with `use()` follows the same boundary principle.
- Provide meaningful skeleton fallbacks.

## Item 44: Deduplicate per-request work with `React.cache`
```ts
import { cache } from 'react'
export const getUser = cache(async (id: string) => db.query.users.findFirst({ where: eq(users.id, id) }))
```
- Scoped to a single server render pass (never shared across requests). Does not apply to Server Actions or Route Handlers since they are not renders.
- Inside `'use cache'`, outer `React.cache` values are isolated and not visible.

## Item 45: Always pair `use cache` with `cacheLife`
```ts
import { cacheLife, cacheTag } from 'next/cache'
export async function getProducts() {
  'use cache'
  cacheLife('hours')
  cacheTag('products')
  return db.query.products.findMany()
}
```
| Profile | `stale` | `revalidate` | `expire` |
|---|---|---|---|
| `default` (when omitted) | 5m | 15m | none |
| `seconds` | 30s | 1s | 60s |
| `minutes` | 5m | 1m | 1h |
| `hours` | 5m | 1h | 1d |
| `days` | 5m | 1d | 1w |
| `weeks` | 5m | 1w | 30d |
| `max` | 5m | 30d | 1y |

- `seconds`, `revalidate: 0`, and `expire < 5m` are treated as short-lived and excluded from the static shell. Nesting a short-lived cache inside an outer cache without `cacheLife` fails the build.
- `'use cache'` can be placed at function, component, or file top level and requires `async`. Arguments and closed-over variables become the cache key. Arguments must be serializable (no class or `URL` instances). `children` and Server Actions may be passed through without inspecting them.
- The default in-memory cache often does not persist across serverless requests and never persists across deployments. Use `'use cache: remote'` for shared caching (beneficial when hit rates are high), or `unstable_cache` / `fetch` cache if cross-deploy persistence is required.
- For randomness, current time, or UUIDs: use `await connection()` + `<Suspense>` if per-request, or place inside `'use cache'` if shared.
- Synchronous I/O, module imports, and pure computations are automatically included in the static shell.

## Item 46: Read runtime APIs outside `use cache` and pass values as arguments
```tsx
// Don't: may pass build but fail at runtime under next start
async function Profile() { 'use cache'; const s = (await cookies()).get('session') /* ... */ }
// Do
async function ProfileContent() {               // Placed inside <Suspense>
  const sessionId = (await cookies()).get('session')?.value
  return <CachedProfile sessionId={sessionId} />
}
async function CachedProfile({ sessionId }: { sessionId?: string }) { 'use cache'; /* ... */ }
```
- Reading `cookies()`, `headers()`, or `searchParams` inside a helper called from `use cache` triggers the same error. Passing a runtime data Promise into `use cache` causes `next build` to hang until the 50-second timeout.
- Wrap components reading runtime APIs in `<Suspense>` (leaving them outside triggers a `blocking-route` validation error). Pushing `await params` inside `<Suspense>` also expands the static shell.
- For session-bound data that cannot be extracted into arguments, use `'use cache: private'` (stored client-side only; `connection()` is not allowed inside it).

## Item 47: Never mix per-user data in public caches
- If per-user or per-tenant data enters `'use cache'`, pass the distinguishing identifier (`userId`, `tenantId`) as an argument; otherwise the cached result is shared across users.
- Never export a cached function that accepts an arbitrary `id` directly—export only a wrapper that derives the `id` from the verified session (Item 57).
- Never call the same public `use cache` function both directly and from inside `unstable_cache` (2026-11 advisory; avoid by design even on patched versions).
- Data that cannot be stored server-side for compliance reasons must use `'use cache: private'`. Cache keys and tags are stored in plaintext—never put tokens or emails in them (Item 61).

## Item 48: Call `updateTag` or `revalidateTag(tag, profile)` after mutations
| API | Where Allowed | Behavior | When to Use |
|---|---|---|---|
| `updateTag(tag)` | Server Actions only | Immediate expiration; re-renders in the same response | Read-your-writes (forms, settings) |
| `revalidateTag(tag, 'max')` | Server Actions, Route Handlers | Stale-while-revalidate; no immediate re-render | CMS webhooks, eventually consistent content |
| `revalidatePath(path)` | Server Actions, Route Handlers | Path-level invalidation | When tagging is excessive (prefer tags) |
| `refresh()` | Server Actions | Refetches current route without touching caches | Uncached live data (e.g., notification counts) |

Single-argument `revalidateTag(tag)` is deprecated in Next 16 (TS error). For CMS content that changes only on edits, pair `cacheLife('max')` + `cacheTag` + webhook calling `revalidateTag`.

## Item 49: Migrate legacy route segment configs
With Cache Components enabled, the following exports error or are unsupported:

| Legacy | Replacement |
|---|---|
| `dynamic = 'force-dynamic'` / `revalidate = 0` / `noStore()` | Remove (per-request is the default) |
| `dynamic = 'force-static'` | `'use cache'` + `cacheLife('max')`; optionally `export const ensureStatic = 'navigation'` (16.4) |
| `dynamic = 'error'` | Remove; if relying on implicit `fetch` caching, make it explicit with `'use cache'` |
| `revalidate = N` | `cacheLife` profile |
| `fetchCache` | `'use cache'` on the data layer |
| `fetch` `cache: 'force-cache'` / `next: { revalidate, tags }` | `'use cache'` function + `cacheLife` + `cacheTag` |
| `unstable_cache` | Still works as-is (migration is optional) |
| `dynamicParams` | Remove and call `notFound()` in the page for unknown values |
| `runtime` (`'edge'` / `'nodejs'`) | Remove (Node is required); use `proxy` if edge behavior is needed |
| `generateStaticParams` returning `[]` | Return at least 1 entry |
| `experimental_ppr` | Remove (codemod available) |

Incremental adoption: add `export const instant = false` to unmigrated routes (codemod: `npx @next/codemod@canary cache-components-instant-false ./app`) to get the app building, then remove and fix one route at a time.
Synchronous I/O build errors (e.g., `new Date()`) cannot be deferred. `usePathname`/`useParams` require `<Suspense>` on dynamic-param routes, and `useSearchParams` always requires `<Suspense>`.
**UI state retention**: navigated-away routes stay mounted in `<Activity mode="hidden">`, preserving `useState`, input values, and scroll position. Reset open dropdowns or post-submit banners in cleanup or event handlers.
The official `next-cache-components-adoption` skill can also assist with migration (Item 68).

## Item 50: Add a client data cache only when needed
- Start new App Router apps with server fetching and Server Actions. Add TanStack Query or SWR only when you need polling, infinite scroll, offline support, or fine-grained client refetching.
- TanStack Query setup for App Router:
```ts
import { QueryClient, environmentManager } from '@tanstack/react-query'
function makeQueryClient() { return new QueryClient({ defaultOptions: { queries: { staleTime: 60_000 } } }) }
let browserQueryClient: QueryClient | undefined
export function getQueryClient() {
  if (environmentManager.isServer()) return makeQueryClient()    // New instance per request on server
  return (browserQueryClient ??= makeQueryClient())              // Singleton in the browser
}
```
  Prefetch in a Server Component with `prefetchQuery` → `<HydrationBoundary state={dehydrate(qc)}>` → `useQuery` / `useSuspenseQuery` on the client. Never use Server Actions as `queryFn` (they execute sequentially).
- Create client stores (e.g., Zustand) per request on the server—never as module-level globals (leaks across requests). Never read or write client stores from Server Components.
