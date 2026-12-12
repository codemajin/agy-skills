# Chapter 8: Mutations and Error Handling (Items 51–55)

## Table of Contents
- Item 51: Use Server Actions for mutations only and expect sequential execution
- Item 52: Validate inputs and return expected errors as values
- Item 53: Revalidate before calling `redirect`
- Item 54: Use `retry` in `error.js` and provide `global-error`
- Item 55: Prepare for action ID mismatches across deployments

Sources: https://nextjs.org/docs/app/guides/server-actions, https://nextjs.org/docs/app/guides/forms, https://nextjs.org/docs/app/getting-started/error-handling, https://nextjs.org/docs/app/api-reference/file-conventions/error, https://react.dev/reference/rsc/use-server

## Item 51: Use Server Actions for mutations only and expect sequential execution
- Place `'use server'` at the top of a function or file; use file-level `'use server'` when importing into Client Components. Only `async` functions are valid.
- Do not use Server Actions for data fetching. The client queues Server Actions sequentially, so `Promise.all` will not parallelize them. Parallelize inside a single action or in Server Component data fetching.
- Calling `updateTag`, `revalidatePath`, `refresh`, modifying cookies, or calling `redirect` returns the updated RSC payload for the current route in the same response (no extra fetch needed). `revalidateTag(tag, 'max')` does not include an immediate re-render.
- Pass extra arguments via `action.bind(null, id)`. Hidden inputs appear verbatim in HTML—never store secrets or authorization decisions in them.
- Default body limit is 1MB (`serverActions.bodySizeLimit`). CSRF is mitigated by comparing `Origin` and `Host`; configure `serverActions.allowedOrigins` behind reverse proxies.
- Always authenticate and authorize inside the action (Chapter 9, Item 56).

## Item 52: Validate inputs and return expected errors as values
```ts
'use server'
import 'server-only'
import * as z from 'zod'
import { updateTag } from 'next/cache'
import { verifySession } from '@/lib/dal'

const Schema = z.object({ title: z.string().trim().min(1, { error: 'Required' }).max(100) })
export type State = { errors?: { title?: string[] }; message?: string }

export async function createPost(_prev: State, formData: FormData): Promise<State> {
  const session = await verifySession()                       // AuthN (Item 56)
  const parsed = Schema.safeParse({ title: formData.get('title') })
  if (!parsed.success) return { errors: z.flattenError(parsed.error).fieldErrors }
  await db.post.create({ data: { title: parsed.data.title, authorId: session.userId } })
  updateTag(`posts:${session.userId}`)
  return { message: 'Created' }                               // Do not return raw DB records
}
```
- Return expected errors (validation failures, duplicates, upstream API rejections) as structured state and display them with `useActionState`. Do not catch and re-throw them.
- Throw only on unexpected failures so error boundaries handle them. Never expose internal error details in user-facing messages.
- `Object.fromEntries(formData)` includes `$ACTION_*` metadata keys—extract only schema-defined fields.
- In Zod 4, official guidance uses `z.flattenError(err)` for flat schemas (and `z.treeifyError` for nested ones); `error.flatten()` from Next.js docs also works. Match the project's Zod version.

## Item 53: Revalidate before calling `redirect`
`redirect()` throws an internal control-flow exception, so code after it never executes. Call `updateTag` / `revalidatePath` before `redirect()`, and never call `redirect()` inside a `try/catch` block (the `catch` would swallow it).

## Item 54: Use `retry` in `error.js` and provide `global-error`
```tsx
'use client'
export default function Error({ error, retry }: { error: unknown; retry: () => void }) {
  return <div role="alert"><p>Something went wrong.</p><button onClick={() => retry()}>Try again</button></div>
}
```
- `error.js` must be a Client Component. `retry` became stable in Next 16.3 (`unstable_retry` in 16.2; `reset` in earlier versions). `reset` re-renders without refetching. Match the project's Next.js version.
- Treat `error` as `unknown` and narrow with `instanceof Error`. In production, server error messages are redacted; match logs using `error.digest`.
- `app/global-error.tsx` must render its own `<html>` and `<body>` tags (no `metadata` export). Also provide `app/global-not-found.tsx`.
- For component-level boundaries, use `catchError` (`next/error`). Use `notFound()` with `not-found.tsx` for missing resources.
- Errors in event handlers and async callbacks do not reach error boundaries—catch them and store in state (exceptions inside `startTransition` do reach error boundaries).

## Item 55: Prepare for action ID mismatches across deployments
Action IDs rotate across deployments (at least every 14 days), causing stale tabs to fail with `"Failed to find Server Action"`.
- Handle this failure in the UI by prompting a page reload, and use rolling deployments where possible.
- For multi-instance or self-hosted deployments, set the same `NEXT_SERVER_ACTIONS_ENCRYPTION_KEY` (base64, 16/24/32 bytes) across all instances, and consider configuring `deploymentId`.
