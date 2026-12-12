# Chapter 7: Nuxt Data Fetching (Items 41-48)

## Table of Contents
- Item 41: Choose properly among `$fetch`, `useFetch`, and `useAsyncData`
- Item 42: Make `key` unique and keep options consistent for the same key
- Item 43: `data` is a `shallowRef` defaulting to `undefined`; branch on `status`
- Item 44: Control blocking with `lazy` and `server: false`
- Item 45: Minimize payload size
- Item 46: Forward headers and cookies intentionally
- Item 47: Keep handlers free of side effects
- Item 48: Build API clients with `createUseFetch`; use Pinia Colada for rich caching needs

## Item 41: Choose properly among `$fetch`, `useFetch`, and `useAsyncData`
| Use Case | What to Use |
|---|---|
| Initial page data (fetched on SSR and transferred via payload) | `useFetch(url)` |
| Custom SDKs, combining multiple fetches, non-`$fetch` clients | `useAsyncData(key, handler)` |
| Event-triggered requests (clicks, form submissions) | `$fetch` |
```ts
// Don't: fetches once on SSR and again during hydration; not serialized into payload
const posts = await $fetch('/api/posts')
// Do
const { data: posts, status, error, refresh } = await useFetch('/api/posts')
async function submit() { await $fetch('/api/posts', { method: 'POST', body: form.value }); await refresh() }
```

## Item 42: Make `key` unique and keep options consistent for the same key
- `useFetch` auto-generates a key from URL, options, and call site. Pass an explicit shared key when multiple components need to share the same data.
- Calls sharing a key must match on `handler`, `deep`, `transform`, `pick`, `getCachedData`, and `default` (because Nuxt 4 shares `data` across matching keys). If options cannot match, use separate keys.
- A static key (such as `'post'`) points to the same cache entry across different articles, causing stale or cross-page data to be returned or shared (the official docs require page-specific data to have a key uniquely tied to that data; prerendering also assumes the same key always resolves to the same data).
- Include route params in keys for page-specific data (`useAsyncData(() => \`post-${route.params.slug}\`, ...)`).
- Wrap reused fetches in a composable so options are defined in one place and cannot drift.
```ts
// Encapsulate shared fetches in a composable to define options in a single place
export const usePost = (slug: MaybeRefOrGetter<string>) =>
  useFetch(() => `/api/posts/${toValue(slug)}`, { pick: ['title', 'body'] })
```
Passing the URL as a getter re-fetches automatically whenever `slug` changes. If specifying an explicit `key`, include the params to keep it unique.

## Item 43: `data` is a `shallowRef` defaulting to `undefined`; branch on `status`
```vue
<script setup lang="ts">
const { data, status, error } = await useFetch('/api/me')
// Don't (Nuxt 3 style): if (data.value === null) / if (pending.value)
</script>
<template>
  <p v-if="status === 'pending'">Loading…</p>
  <p v-else-if="error">Failed to load</p>
  <UserCard v-else-if="data" :user="data" />
</template>
```
`error` is a `NuxtError`; read HTTP status via `error.value?.status` (and `statusText`). Handle 404s like: `if (error.value?.status === 404 || !data.value) throw createError({ status: 404, statusText: 'Not Found' })`.
Mutating nested properties on `data` does not trigger re-renders. Either pass `deep: true` or replace the root value (`data.value = { ...data.value, name }`).

## Item 44: Control blocking with `lazy` and `server: false`
- By default, navigation waits until data resolves (best for primary SEO content).
- When you do not want to block navigation, set `lazy: true` (or `useLazyFetch`) and render a loading state via `status`. Even with `await`, `lazy` does not block client-side navigation.
- For data not needed for initial paint (comments, recommendations), use `{ lazy: true, server: false }`.
- To fetch on demand, use `immediate: false` with `execute()`. Pass a getter when the URL changes; use `watch: [x]` when re-fetching without changing the URL.

## Item 45: Minimize payload size
`pick: ['title']` and `transform` shrink the serialized payload and retained memory, not the network response size (trim fields in the server route if needed). From Nuxt 4.6+, `serialize: false` omits data from the payload (the client will re-fetch it). Address dev warnings when payload exceeds 100 kB.

## Item 46: Forward headers and cookies intentionally
- During SSR, `useFetch` with a relative URL automatically forwards client headers and cookies.
- When using `$fetch` during SSR, use `useRequestFetch()` or pass `headers: useRequestHeaders(['cookie'])`. Do not forward `host`, `content-length`, or `x-forwarded-*`.
- Never forward cookies verbatim to external APIs (session leakage). Inside server routes, use `event.$fetch`.

## Item 47: Keep handlers free of side effects
A `useAsyncData` handler is for fetching and caching data. Side effects such as calling Pinia actions to initialize state belong in `callOnce` (Item 33). Run independent fetches in parallel and wire up cancellation:
```ts
const { data } = await useAsyncData('dashboard', (_app, { signal }) =>
  Promise.all([$fetch('/api/stats', { signal }), $fetch('/api/alerts', { signal })]))
```

## Item 48: Build API clients with `createUseFetch`; use Pinia Colada for rich caching needs
```ts
// app/composables/useApiFetch.ts (Nuxt 4.6+)
export const useApiFetch = createUseFetch({ baseURL: '/api' })
```
On versions before 4.6, wrap `useFetch` in a composable with default `baseURL` and `headers`.
- If you need post-mutation invalidation, optimistic updates, or a shared data layer across Vue and Nuxt, consider Pinia Colada (`@pinia/colada` 1.x; `@pinia/colada-nuxt` for Nuxt). For standard page-level fetching, Nuxt's built-in composables are sufficient.
- Sources: https://nuxt.com/docs/4.x/getting-started/data-fetching , https://nuxt.com/docs/4.x/getting-started/upgrade , https://nuxt.com/blog/v4-6
