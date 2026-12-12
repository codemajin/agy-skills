# Chapter 9: Security (Items 56–62)

## Table of Contents
- Item 56: Authenticate and authorize in every Server Action and Route Handler
- Item 57: Restrict data with a DAL and DTOs
- Item 58: Never rely on `proxy` or `layout` as the sole authorization gate
- Item 59: Keep secrets out of `NEXT_PUBLIC_` and Client Components
- Item 60: Sanitize HTML and validate URLs before rendering
- Item 61: Never put secrets in cache keys or tags
- Item 62: Tighten CSP and image optimization settings
- Audit Focus Areas

Pair with the `secure-coding` skill for general vulnerabilities (SQL injection, SSRF, password hashing, etc.).
Sources: https://nextjs.org/docs/app/guides/data-security, https://nextjs.org/docs/app/guides/authentication, https://nextjs.org/docs/app/guides/authentication-with-cache-components, https://nextjs.org/docs/app/guides/server-actions, https://nextjs.org/docs/app/getting-started/proxy, https://nextjs.org/docs/app/guides/environment-variables, https://nextjs.org/docs/app/guides/content-security-policy, https://react.dev/reference/react-dom/components/common

## Item 56: Authenticate and authorize in every Server Action and Route Handler
Every exported Server Action is a public endpoint reachable via direct `POST` bypassing the UI. Page-level auth checks do not protect the action.
```ts
'use server'
export async function completeItem(itemId: string) {
  const session = await verifySession()                                                      // AuthN
  const item = await db.item.findFirst({ where: { id: itemId, ownerId: session.userId } })   // AuthZ (scoped by owner)
  if (!item) return { error: 'Not found' }
  await db.item.update({ where: { id: item.id }, data: { completed: true } })
  return { ok: true }
}
```
- Accept only "which resource" (ID) and "what change" from the client. Always re-derive ownership, roles, and pricing from the session and database (schema validation only checks shape).
- Consider step-up verification (re-authentication) for destructive operations like deletion, and rate-limit expensive actions such as sending emails.
- Apply the same rules to Route Handlers: return `401` when unauthenticated and `403` when unauthorized.
- Never trigger side effects (cookie deletion, logout, revalidation) during render. Implement logout as a Server Action form, never a `GET` request or link.

## Item 57: Restrict data with a DAL and DTOs
```ts
// lib/dal.ts
import 'server-only'
import { cache } from 'react'
import { cookies } from 'next/headers'
import { redirect } from 'next/navigation'
import { decrypt } from '@/lib/session'      // Implemented with jose / iron-session, etc.
export const verifySession = cache(async () => {
  const session = await decrypt((await cookies()).get('session')?.value)
  if (!session?.userId) redirect('/login')
  return { userId: session.userId as string, role: session.role as 'admin' | 'user' }
})
export async function getProfileDTO(slug: string) {
  const viewer = await verifySession()
  const row = await db.query.users.findFirst({ where: eq(users.slug, slug) })
  if (!row) return null
  return { name: row.name, phone: viewer.role === 'admin' ? row.phone : null }   // Minimal fields only
}
```
- The DAL must import `server-only`, enforce authorization, and return minimal DTOs. Restrict DB client and `process.env` access to the DAL.
- Do not mix data-access styles (external HTTP API vs. DAL vs. direct DB queries in components). Use a DAL for new code.
- Narrow Server Action return values just like DTOs. `experimental.taint` is defense-in-depth, not a replacement for DTOs.

## Item 58: Never rely on `proxy` or `layout` as the sole authorization gate
- `proxy` (formerly `middleware`) runs on every route (including prefetches); keep it limited to optimistic cookie checks and redirects—never query the DB there. Real enforcement lives in the DAL and each action (CVE-2025-29927 showed middleware-only checks can be bypassed).
- Layouts do not re-render on client navigation, and child segments/slots render independently and ship in the RSC payload. Never use a layout for authorization or hide sensitive data by returning `null` in a layout—enforce authorization close to the data (DAL, page, leaf component).
- Under Cache Components, wrap session-reading components in `<Suspense>`, and use `'use cache: private'` for helpers like `getCurrentUser`. Never `await` the session at the top level of a layout.
- `use cache` and `use server` do not work in `proxy`. Use `next.config` `redirects` for simple static redirects.
- Prefer established auth libraries (Auth.js, Better Auth, Clerk, etc.). If rolling custom sessions, set cookies server-side with `HttpOnly`, `Secure`, `SameSite=Lax`, `Expires`, and `Path`, and keep PII out of the cookie payload.

## Item 59: Keep secrets out of `NEXT_PUBLIC_` and Client Components
- `NEXT_PUBLIC_*` values are inlined into client JS at build time and readable by anyone. Never prefix API keys, DB URLs, or tokens with `NEXT_PUBLIC_`. `NEXT_PUBLIC_*_SECRET` or `*_KEY` (excluding intentionally public keys) is **Critical** in review.
- Reading `process.env.X` (without `NEXT_PUBLIC_`) inside a `'use client'` file is a bug (evaluates to empty/undefined and signals misplaced secret usage).
- `NEXT_PUBLIC_` values cannot change after build. To deploy one image across environments, read runtime env vars on the server after `await connection()` and pass only the needed non-secret values as props.
- Keep `.env*` in `.gitignore` (except `.env.test`). `runtimeConfig` was removed in Next 16.

## Item 60: Sanitize HTML and validate URLs before rendering
- Only pass trusted static HTML or allowlist-sanitized HTML (e.g., DOMPurify) to `dangerouslySetInnerHTML`. User-controlled unsanitized HTML is **Critical**; unknown provenance is **High**. When enforcing Trusted Types, pass `TrustedHTML` directly (React 19.3 preserves it without stringifying).
- React 19 throws on `javascript:` URLs in `href`/`src`, but does not block `data:` or other schemes. Parse user-controlled URLs with `new URL()` and allowlist schemes (`https:`, and `mailto:` if needed).
- Add `rel="noopener noreferrer"` to external `target="_blank"` links.
- JSX `{value}` auto-escapes; never concatenate HTML strings to inject into the DOM.

## Item 61: Never put secrets in cache keys or tags
Arguments and closed-over variables of `'use cache'`, as well as `cacheTag` strings, are stored in plaintext (and sent to remote caches). Use stable opaque IDs (`userId`), never tokens, passwords, or raw email addresses.

## Item 62: Tighten CSP and image optimization settings
- Nonce-based CSP generates a per-request nonce in `proxy`, forcing every page to render dynamically and breaking Cache Components' static shell (PPR). To keep static shells while strengthening CSP, configure CSP headers in `next.config` with experimental SRI (hash-based). Allow `'unsafe-eval'` in development only.
- Images: configure `images.remotePatterns` with explicit `protocol`, `hostname`, and `pathname` (`domains` is deprecated). Only enable `dangerouslyAllowLocalIP` on private networks with full awareness of SSRF risks. Avoid `dangerouslyAllowSVG`. Ensure `sharp >= 0.35.5` (covered by upgrading to a patched Next.js release).
- Set additional security headers (`X-Content-Type-Options`, `Referrer-Policy`, `frame-ancestors`) in `next.config` `headers`. See `secure-coding` and `effective-html` for details.

## Audit Focus Areas (Official Recommendations)
- Are DB packages or environment variables imported outside the DAL?
- Do `'use client'` props expect private data or use overly broad types?
- Do `'use server'` functions validate arguments, re-authorize inside the action, verify ownership, and narrow return values?
- Are `[param]` route segments (user input) validated?
- Review `proxy.ts` and `route.ts` carefully—they hold elevated privileges.
