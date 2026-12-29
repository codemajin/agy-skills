# Chapter 9: Nuxt Server, Configuration & Security (Items 55-62)

## Table of Contents
- Item 55: Use HTTP-method suffixes for server routes and validate input
- Item 56: Import new handlers from `nuxt/server` (4.6+)
- Item 57: Put secrets in private `runtimeConfig` and override via `NUXT_` env vars
- Item 58: Set `appSecret` per environment
- Item 59: Never put untrusted values into `v-html`, URLs, styles, or templates
- Item 60: Configure CSP and security headers
- Item 61: Throw with `createError` without leaking internal details
- Item 62: Respect `app`, `server`, and `shared` boundaries

## Item 55: Use HTTP-method suffixes for server routes and validate input
```ts
// server/api/posts/[id].patch.ts -> accepts only PATCH /api/posts/:id (other methods return 405)
import { z } from 'zod'
export default defineEventHandler(async (event) => {
  const { id } = await getValidatedRouterParams(event, z.object({ id: z.string().uuid() }).parse)
  const body = await readValidatedBody(event, z.object({ title: z.string().min(1).max(200) }).parse)
  const user = await requireUser(event)                 // Keep auth helpers in server/utils
  const post = await db.post.findUnique({ where: { id } })
  if (!post) throw createError({ status: 404, statusText: 'Not Found' })
  if (post.authorId !== user.id) throw createError({ status: 403, statusText: 'Forbidden' })   // Verify ownership (IDOR defense)
  return db.post.update({ where: { id }, data: body })
})
```
- Validate every body, query, and route param with a schema (never cast `readBody` results with `as T`).
- Server middleware must not return a response body (only augment `event.context` or `throw`).
- Enforce authorization on every server API route; route middleware alone (Item 40) does not protect data.
- Follow `web-api-design` for endpoint/error shapes and `secure-coding` for general vulnerability mitigation.

## Item 56: Import new handlers from `nuxt/server` (4.6+)
```ts
import { defineEventHandler, readValidatedBody, createError } from 'nuxt/server'
throw createError({ status: 404, statusText: 'Not Found' })
return sendRedirect(event, '/login')                            // return is required
```
- Compatible with both Nitro v2 and v3 (Nuxt 5). Mixing `nuxt/server` with h3 auto-imports in the same file triggers `NUXT_E8012`. For helpers absent from `nuxt/server` (`readMultipartFormData`, `proxyRequest`, `useStorage`), import them from `h3` / `nitropack` inside that handler.
- Existing h3 handlers continue to work (migration is optional).
- In Nuxt 4 docs, the canonical `createError` properties are `status` / `statusText` (both on `app` and `server`). Avoid legacy h3 v1 `statusCode` / `statusMessage` in new code; `nuxt/server`'s `createError` accepts only `status` / `statusText`.

## Item 57: Put secrets in private `runtimeConfig` and override via `NUXT_` env vars
```ts
export default defineNuxtConfig({
  runtimeConfig: {
    stripeSecretKey: '',                 // Server-only. Override via NUXT_STRIPE_SECRET_KEY
    public: { apiBase: '/api' },         // Sent to client. Public values only
  },
})
// server: const { stripeSecretKey } = useRuntimeConfig(event)
```
- Don't: place API keys or tokens in `public` or `app.config.ts`; read `process.env.X` directly in client code or as `nuxt.config` defaults (gets baked in at build time); put secrets in `useState` or rendered markup.
- Built server bundles do not read `.env`, so set real environment variables in production. Keys must be declared in `nuxt.config` (only declared keys can be overridden).
- Env var values are auto-coerced (e.g., `4848e0` becomes a number). Declare a schema (e.g., Zod) if you need strict strings. Keys starting with `app` are reserved by Nuxt.

## Item 58: Set `appSecret` per environment
From Nuxt 4.6+, `runtimeConfig.appSecret` (`NUXT_APP_SECRET`) serves as the base secret for modules and sessions (`useSession`).
```bash
openssl rand -base64 32
```
Use a distinct value per environment and keep it stable across deploys (rotating it invalidates existing sessions). Never commit it to the repository. Avoid purely numeric strings, as Nitro v2 coerces them to numbers.

## Item 59: Never put untrusted values into `v-html`, URLs, styles, or templates
| Entry Point | Mitigation |
|---|---|
| Template strings (concatenating user input into `template:`, runtime compilation) | Never do this (arbitrary JS execution; server compromise under SSR) |
| `v-html` / `innerHTML` | Avoid by default. If required, sanitize with DOMPurify first; use a safe Markdown renderer |
| User-supplied URLs in `:href` / `:src` | Allow only `https:`, `http:`, and `mailto:` (reject `javascript:`); also validate on the backend before saving |
| `:style` | Use object syntax with allowlisted properties only; never interpolate user input into `<style>` |
| String event attributes (`onclick`, etc.) | Never use |
| Server-rendered DOM containing user input | Never mount Vue directly onto it |

`{{ }}` and standard attribute bindings are auto-escaped, so regular rendering is safe by default.

## Item 60: Configure CSP and security headers
- Adding `nuxt-security` (2.7, Nuxt 4 compatible) provides OWASP-aligned headers, rate limiting, and CORS out of the box. Under SSR, enable `security: { nonce: true }` and set `script-src` to `'nonce-{{nonce}}' 'strict-dynamic'`. Under SSG, CSP can only be emitted via meta tags, which is weaker.
- Because enabling CSP can break existing scripts or iframes, recommend starting in Report-Only mode.
- Follow `secure-coding` for CSRF, CORS, and cookie attributes.

## Item 61: Throw with `createError` without leaking internal details
```vue
<script setup lang="ts">
const { data } = await useFetch(`/api/posts/${route.params.id}`)
if (!data.value) throw createError({ status: 404, statusText: 'Post Not Found', fatal: true })
</script>
```
- Use `throw createError(...)` rather than `showError`. Keep `statusText` short ASCII and put details in `message`. Note that `message` thrown from API routes is not sent to the client, so place concise client-facing reasons in `statusText`.
- Provide recovery in `error.vue` (`clearError({ redirect: '/' })`). Catch partial failures with `<NuxtErrorBoundary>`. Report errors via `vue:error` / `app:error` hooks.
- Never put stack traces, SQL, internal IDs, or secrets into error messages (`cause` is stripped in production, but `message` is returned).

## Item 62: Respect `app`, `server`, and `shared` boundaries
- Do not import `app/` code (components, composables) from `server/`, or vice versa. Put shared types and pure functions in `shared/` (`shared/types`, `shared/utils`).
- Keep server-only logic (DB access, secret handling) strictly in `server/` so it never enters the client bundle.
- Sources: https://nuxt.com/docs/4.x/directory-structure/server , https://nuxt.com/blog/v4-6 , https://nuxt.com/docs/4.x/getting-started/upgrade , https://nuxt.com/docs/4.x/guide/going-further/runtime-config , https://vuejs.org/guide/best-practices/security.html , https://nuxt.com/modules/security , https://nuxt.com/docs/4.x/getting-started/error-handling , https://nuxt.com/docs/4.x/api/utils/create-error , https://nuxt.com/docs/4.x/directory-structure
