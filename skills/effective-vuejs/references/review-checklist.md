# Code Review Checklist (All Items)

Severity levels:
- **Critical**: Cross-user data leaks, secret exposure, XSS / arbitrary code execution, missing authorization
- **High**: Runtime crashes, wrong data rendered, double fetching or infinite redirects, version incompatibilities
- **Medium**: Broken reactivity causing stale UI, performance issues, deprecated APIs
- **Low**: Style, naming, or typing improvements

- Issues that break type checking or linting without breaking runtime (e.g., importing a nonexistent type) are `Medium`.
- Even if the request highlights a particular focus area ("especially ..."), the scope covers the entire requested target. Review the focus area first and clearly distinguish focus vs. non-focus findings in the report. Future cautions with no relevant code yet (e.g., unset `appSecret`) belong in notes rather than findings.

Work through from top to bottom, attaching `Item N` and a severity to each finding. Do not fix out-of-scope issues; report them separately under "Out-of-scope findings".

## 0. Assumptions & Versions
- [ ] Verified versions of `vue`, `nuxt`, `vue-router`, `pinia`, `typescript`, and `vue-tsc` (1)
- [ ] Reported Nuxt 3 as EOL (2); checked whether Nuxt is on the latest patch release (6)
- [ ] Flagged `typescript` 7 with `vue-tsc` as `High` (3)
- [ ] If Vapor is used, verified no Options API, `v-memo`, or `globalProperties` are used, and RC version is pinned (4)

## 1. Potentially Critical Issues
- [ ] Module-scoped `ref` / `reactive` / `let` state in `composables`, `utils`, or `stores` under Nuxt / SSR (31)
- [ ] Secrets placed in `runtimeConfig.public`, `app.config`, `useState`, or rendered output (57)
- [ ] User-derived values passed to `v-html`, or templates assembled at runtime (59)
- [ ] User-supplied URLs passed directly to `:href` (59)
- [ ] Missing input validation, authentication, or ownership checks in `server/` routes; relying solely on route middleware (55, 40)
- [ ] `swr` / `isr` / `cache` enabled on pages whose content varies per user (51)

## 2. Data Fetching (Nuxt)
- [ ] Top-level `await $fetch` in `setup` for initial data -> use `useFetch` (41)
- [ ] Calls sharing a `key` with mismatched `transform` / `pick` / `default` / etc. (42)
- [ ] Nuxt 3 patterns such as `data.value === null` or `pending` (`=== null` is `High` as it breaks 404 checks, etc.); mutating nested `data` properties directly (43)
- [ ] Boolean `dedupe: true/false` (2)
- [ ] Mutating state inside a `useAsyncData` handler -> use `callOnce` (47)
- [ ] Missing cookie forwarding on SSR `$fetch`, or forwarding cookies to external APIs (46)

## 3. Reactivity & Components
- [ ] Destructuring or reassigning `reactive`, or directly destructuring a Pinia store (8, 35)
- [ ] Passing a value instead of a getter to `watch` (e.g., `watch(destructuredProp)` or `watch(state.x)`) (12, 16)
- [ ] Mutating props or nested properties of object/array props (17)
- [ ] Relying on `defineModel` default in a way that desynchronizes parent and child (18)
- [ ] Side effects inside `computed` (11)
- [ ] Unstopped asynchronously created watchers, or uncancelled async race conditions (12)
- [ ] Missing `:key` on `v-for`, `v-if` + `v-for` on the same element, or single-word component names (23)
- [ ] Untyped `defineProps` / `defineEmits` (15, 19); untyped `inject` or unhandled missing providers (20)

## 4. SSR & Routing
- [ ] Top-level `window`, `document`, `localStorage`, or `setInterval` in `setup` (49)
- [ ] Random values, current timestamps, or locale-dependent formatting in render output causing hydration mismatches (50)
- [ ] Using `next()` in navigation guards (37); redirect loops; unvalidated `redirect` query parameters (38)
- [ ] `navigateTo` in middleware without `return`; using `useRoute()` instead of `to`/`from` (40)
- [ ] Heavy plugins, or async plugins missing `parallel: true` (53)

## 5. Server & Errors
- [ ] Casting `readBody` with `as T` without schema validation (55)
- [ ] Mixing `nuxt/server` imports with h3 auto-imports in the same file (56)
- [ ] Legacy `statusCode` / `statusMessage` in `createError`, or leaking internal details in `message` (61)
- [ ] Cross-importing between `app/` and `server/` (62)

## 5b. Non-Vue/Nuxt-Specific Checks
- [ ] All imported packages (e.g., `zod`) are declared in `package.json`
- [ ] Referenced API routes and import paths actually exist
- [ ] Server routes return appropriate errors (e.g., 404 when a record is not found) (61)

## 6. Performance, SEO, Testing & Tooling
- [ ] Large lists lacking virtual scrolling, or massive data stored in deep `ref` (63, 10)
- [ ] LCP images missing `width`/`height` or high fetch priority (64)
- [ ] Head metadata hardcoded statically instead of using `useSeoMeta` / `useHead` (65)
- [ ] Tests asserting internal state or hitting real external APIs (66)
- [ ] Nuxt tests relying on environment comments or duplicating `mockNuxtImport` (67)
- [ ] Type checking and linting missing from CI (68)
