# Chapter 6: Routing (Items 36-40)

## Item 36: Use Vue Router 5 file-based routing
Vue Router 5 integrates `unplugin-vue-router` into core. Existing v4 code that does not use file-based routing continues to work as-is.
```ts
// vite.config.ts (Vue SPA)
import Vue from '@vitejs/plugin-vue'
import VueRouter from 'vue-router/vite'
export default defineConfig({ plugins: [VueRouter(), Vue()] })   // Place VueRouter() before Vue()
// router.ts
import { createRouter, createWebHistory } from 'vue-router'
import { routes } from 'vue-router/auto-routes'
export const router = createRouter({ history: createWebHistory(), routes })
```
- Starting the dev server generates `typed-router.d.ts`. Commit it and add it to `include` in `tsconfig.json` (`moduleResolution: "Bundler"`). For typed `useRoute` inside SFCs, add `vue-router/volar/sfc-typed-router` to `vueCompilerOptions.plugins`.
- When migrating from `unplugin-vue-router`, change imports from `unplugin-vue-router/vite` to `vue-router/vite`, move data loaders to `vue-router/experimental`, and remove `unplugin-vue-router/client` from `tsconfig.json`.
- Nuxt handles this via `app/pages/`, so do not configure `vue-router` manually in Nuxt.
- v6 is planned to be ESM-only and remove deprecated APIs; resolve deprecation warnings while on v5.

## Item 37: Return values from guards instead of calling `next()`
`next` has been deprecated since Vue Router 5.0.3.
```ts
// Don't
router.beforeEach((to, from, next) => { if (!auth.ok) next('/login'); else next() })
// Do
router.beforeEach((to) => {
  const auth = useAuthStore()                       // Stores and inject() can be used inside global guards
  if (to.meta.requiresAuth && !auth.ok && to.name !== 'login')
    return { name: 'login', query: { redirect: to.fullPath } }
})
```
Returning `undefined` or `true` proceeds, `false` aborts, and a route location redirects. Throwing aborts navigation and forwards the error to `router.onError`.

## Item 38: Prevent infinite redirects and open redirects
Before redirecting, verify the target is not already the redirect destination (`to.name !== 'login'`). Using a `redirect` query parameter verbatim creates an open redirect; allow only internal paths (starting with `/` and not `//`).
`beforeEnter` only runs when entering from a different route, not when `params` or `query` change. To react to `params` changes, use `watch(() => route.params.id, ...)` or `onBeforeRouteUpdate` in the component.

## Item 39: Lazy-load routes
Use `component: () => import('./pages/Admin.vue')` (automatic with file-based routing). Keep routes not needed for initial paint out of the main bundle.

## Item 40: Write Nuxt middleware with `return navigateTo` and `to`/`from`
```ts
// app/middleware/auth.ts
export default defineNuxtRouteMiddleware((to) => {
  const user = useUser()
  if (!user.value && to.path !== '/login') return navigateTo('/login')
})
```
- If you do not `return` `navigateTo(...)`, navigation will not stop (Don't: `if (!user.value) navigateTo('/login')`).
- Use the `to` and `from` arguments instead of `useRoute()`.
- Middleware runs on both SSR and client; branch with `import.meta.client` when needed. It also re-runs on error pages, so check `useError()` if necessary.
- `.global` middleware runs on all routes in alphabetical filename order (`01.auth.global.ts`).
- Middleware controls UI navigation, not authorization. Always enforce data authorization on the `server/` side (Item 55).
- Sources: https://router.vuejs.org/file-based-routing/ , https://router.vuejs.org/guide/migration/v4-to-v5.html , https://router.vuejs.org/guide/advanced/navigation-guards.html , https://nuxt.com/docs/4.x/directory-structure/app/middleware , https://vuejs.org/guide/best-practices/performance.html
