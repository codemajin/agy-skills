---
name: effective-vuejs
description: >
  Applies 68 best-practice items across 10 chapters for Vue.js 3 (Composition API, script setup, TypeScript) and Nuxt 4 (verified against Vue 3.5 and Nuxt 4.6 as of 2026-11) to author, review, refactor, and migrate Vue/Nuxt codebases. Covers version verification (Nuxt 3 EOL, Vapor RC, vue-tsc with TypeScript 7), reactivity, props and defineModel, composables, Pinia/useState and SSR state isolation, Vue Router 5, useFetch/useAsyncData keys, hydration, server routes and runtimeConfig secrets, v-html XSS, testing, ESLint, and static checks via check_vue.py. Use whenever working with Vue, Nuxt, components, composables, Pinia, useFetch, Nuxt 4 upgrades, Vue code reviews, hydration errors, or editing/reviewing .vue files, nuxt.config, app/ or server/ directories, composables, stores, or updating vue/nuxt/vue-router/pinia dependencies. Excludes greenfield Vue 2/Nuxt 2 development and UI-library-specific usage; pair with effective-typescript, effective-html, secure-coding, and web-api-design as needed.
---

# effective-vuejs

This skill guides creating, fixing, reviewing, and migrating Vue 3 and Nuxt 4 code following the sequence: **Version Check -> Design Decisions -> Implementation / Review -> Automated Checks -> Reporting**.
The knowledge base is organized into 68 numbered items (`Item N`) so every review finding can be cited by item number. Guidance is grounded primarily in the official documentation at vuejs.org, nuxt.com, router.vuejs.org, and pinia.vuejs.org, as well as GitHub Releases and the npm registry.
Last verified: 2026-11-10. As of this date, the stable releases are Vue 3.5.45 and Nuxt 4.6.4; Vue 3.6 (Vapor) is in RC; Nuxt 5 is unreleased; and Nuxt 3 reached EOL on 2026-07-31.

## Core Principles

1. **Verify versions first.** Correct idioms differ between Vue 3.4 and 3.5 (reactive props destructure), Nuxt 3 and 4 (`data`, `key`, directory layout), Vue Router 4 and 5, and TypeScript 6 and 7. Never choose patterns without checking lockfiles (Items 1-6).
2. **Center on `ref` and preserve reactivity.** Destructuring `reactive`, passing prop values directly to `watch`, and destructuring Pinia stores directly are classic causes of stale UI. Use getters, `toValue`, and `storeToRefs` (Items 7-16, 35).
3. **Assume SSR in Nuxt.** Module-scoped state is shared across requests and leaks between users. Use browser APIs inside `onMounted`, and load initial data with `useFetch` / `useAsyncData` to avoid double fetching (Items 31, 41, 49).
4. **Keep secrets on the server and never render untrusted values as HTML.** Never place secrets in `runtimeConfig.public`, `app.config`, `useState`, or rendered output. Sanitize or allowlist user input before passing it to `v-html`, URLs, or styles. Enforce authorization on the `server/` side (Items 55-62).
5. **Respect existing conventions and public APIs.** For props, emits, `v-model`, store IDs, and API response shapes, prefer backwards-compatible fixes first. Follow existing lint rules and directory layouts. Do not rewrite existing Options API components unless requested; propose migration instead. Report out-of-scope issues without fixing them.
6. **Back up work with automated checks.** Run `scripts/check_vue.py`, type checking (`vue-tsc` / `nuxi typecheck`), linting, and tests before marking work complete. Never report a check as verified if it was not executed.
7. **Load detailed knowledge from `references/`.** This `SKILL.md` contains decisions and procedures only. Read the relevant chapter reference file via `read_file` when needed.

## Safety Gate

| Action | Policy |
|---|---|
| Reading/writing files, `check_vue.py`, type checking, lint, tests | Proceed autonomously |
| Adding/updating dependencies (lockfile updates), running codemods, editing `nuxt.config` | Proceed if within scope of the request and report results. When offline or when lockfile changes should be avoided, edit `package.json` and config files only and present `npm install` / codemod commands to the user |
| Major version migrations (e.g., Nuxt 3 -> 4), adopting Vapor, breaking public API changes | Unless explicitly requested, present a plan and impact summary and ask the user to confirm |
| Deploying/publishing, changing production env vars or secrets, sending data to external services | Only when explicitly instructed by the user; default to presenting instructions |

In non-interactive contexts (such as subagents), do not execute actions requiring confirmation; report the commands to run and the decisions needed.
Even when explicitly requested, do not apply technically broken or unstable configurations as-is (e.g., upgrading `typescript` to 7 in a `vue-tsc` setup, or enabling RC Vapor across an entire app). Explain why, and either apply a working alternative that fulfills the request's goal (such as the Item 3 alias setup for TS 7) or return a decision point when the alternative changes the goal (such as limiting Vapor to specific components). "What Not to Do" rules take precedence over explicit requests.
Never hit external APIs during tests or verification; mock them or use a local server.

## Workflow

### Step 1: Understand the Context
| Aspect | How to Check | Default When Unknown |
|---|---|---|
| Request type | New / Review / Fix / Version migration | Infer from request |
| Stack | `nuxt.config.*` present -> Nuxt; otherwise Vue (e.g., Vite SPA) | Check `package.json` |
| Versions | `npm ls vue nuxt vue-router pinia typescript vue-tsc`, lockfile | For new projects, stable versions in the Version Quick Reference (`references/versions-and-migration.md`) |
| Rendering mode | SSR / SSG / SPA (`ssr: false`, `routeRules`) | SSR for Nuxt |
| Conventions | Existing lint, tests, directory layout (`app/` vs legacy), naming | Match existing; for new projects, use templates in `assets/` |

Proceed with defaults for unknown items and state them under "Assumptions" at the top of the report. If neither a lockfile nor `node_modules` exists, assume the lower bound of the `package.json` version ranges and note that explicitly.

### Step 2: Align Versions and Toolchain
Read `references/versions-and-migration.md`.
- If on Nuxt 3, it is EOL. If migration was requested, proceed in order: codemod -> breaking-changes table -> type check. Otherwise, propose migration.
- If `typescript` is 7 in a `vue-tsc` setup, pin back to 6.x or use the alias setup (Item 3, two verified working configurations).
- Vapor is RC. Treat adoption as a decision item and outline its scope and constraints (Item 4).
Exit criteria: Target versions and the TypeScript version used for type checking are determined.

### Step 3: Write or Fix Code
Use the Decision Table below to read the relevant reference files and align code with each item's "Do" pattern.
- Author new SFCs with `<script setup lang="ts">`, type-based `defineProps` with destructured defaults, named-tuple `defineEmits`, and `defineModel` for `v-model` (Items 15-19).
- Author new composables to accept `MaybeRefOrGetter` arguments read with `toValue`, return a plain object of `ref`s, and clean up side effects (Items 25-28).
- When modifying code, list all behavioral changes (UI output, fetch timing, public API, SSR output).
- When writing or updating tests, test behavior and mock external network calls (Items 66, 67).
- If minimal scaffolding files required to run the project (e.g., `vite.config.ts`, `tsconfig.json`, `index.html` for a Vue SPA) are missing and needed for the task, add minimal versions and report what was added. Follow the app-bundler tsconfig template from the `effective-typescript` skill for `tsconfig.json`.

### Step 4: Review Code
Work through `references/review-checklist.md` from top to bottom, attaching `Item N` and a severity (`Critical` / `High` / `Medium` / `Low`) to every finding.
- Treat `check_vue.py` output as leads; always verify in context. Also inspect issues the script cannot detect (e.g., `useFetch` calls sharing a key with mismatched options, missing authorization, misuse of caching) using the checklist.
- Determine severity using the checklist definitions, using `check_vue.py`'s severity as a baseline. Adjust for context:
  - Module-scoped state is `Critical` in Nuxt / SSR, `Low` in a pure SPA.
  - `v-html` is `Critical` if content is user-derived, `Low` if static author-controlled HTML. When provenance is unclear, rate `High` and note "Critical if user-derived".
- Out-of-scope findings are issues found outside the requested target files or review scope. If the request is a full project review, the entire project is in scope.
- Report non-Vue/Nuxt-specific issues discovered along the way (undeclared dependencies, calls to nonexistent API routes, missing server error handling, etc.).

### Step 5: Run Checks
Run via `run_command`:
```bash
python3 <this-skill-dir>/scripts/check_vue.py <project-dir>   # supports --format json / --min-severity medium
npx vue-tsc --noEmit        # for Nuxt: npx nuxi typecheck
npx eslint .                # if unconfigured, suggest a template from assets/
npx vitest run
```
- If ESLint is not configured, do not install dependencies unprompted; suggest the appropriate `assets/` template (unless setting up linting was part of the request).
- Report dependency vulnerabilities found via `npm audit` etc. as out-of-scope findings. Recommend patch/minor updates; treat major updates as decision items.
- For any check that could not run (missing dependencies, offline environment, etc.), report it as "Not Run" with the reason. Never claim type checking passed based solely on `check_vue.py`.
- `check_vue.py` exit codes: `0` = no findings, `1` = findings detected, `2` = argument or read error.

### Step 6: Report
Return the report directly in the conversation (and write to a file if requested), in this order:
1. Assumptions (versions, stack, rendering mode)
2. Changes or Findings (item number, severity, location, fix)
3. Behavioral changes
4. Decisions needed (migrations, Vapor, public API changes, etc.)
5. Out-of-scope findings
6. Checks executed (with results) and checks not run

## Decision Table

| Clues / Topics | Reference to Read | Key Items |
|---|---|---|
| Versions, Nuxt 3->4, Vue Router 5, TS 7 & vue-tsc, Vapor, Nuxt 5, security patches | [`references/versions-and-migration.md`](references/versions-and-migration.md) | 1-6 |
| `ref`, `reactive`, `shallowRef`, `computed`, `watch`, `nextTick`, UI not updating | [`references/reactivity.md`](references/reactivity.md) | 7-14 |
| SFC, `props`, `defineModel`, `emits`, `provide`/`inject`, template refs, `generic`, naming, `v-for` keys | [`references/components.md`](references/components.md) | 15-24 |
| Composables, state placement, Pinia, `useState`, `callOnce`, SSR state leaks | [`references/composables-and-state.md`](references/composables-and-state.md) | 25-35 |
| Vue Router, navigation guards, redirects, Nuxt middleware | [`references/routing.md`](references/routing.md) | 36-40 |
| `$fetch`, `useFetch`, `useAsyncData`, `key`, `data`/`status`, `lazy`, payload, cookie forwarding | [`references/nuxt-data-fetching.md`](references/nuxt-data-fetching.md) | 41-48 |
| SSR failures, hydration mismatch, `routeRules`, `Lazy`, delayed hydration, plugins, `Teleport` | [`references/ssr-and-rendering.md`](references/ssr-and-rendering.md) | 49-54 |
| `server/api`, input validation, `nuxt/server`, `runtimeConfig`, env vars, `appSecret`, `v-html`/URLs/CSP, `createError` | [`references/nuxt-server-and-security.md`](references/nuxt-server-and-security.md) | 55-62 |
| Slow/heavy UI, large lists, images/fonts, SEO and head | [`references/performance-and-seo.md`](references/performance-and-seo.md) | 63-65 |
| Testing (Vitest, VTU, `@nuxt/test-utils`), ESLint, type checking, CI | [`references/testing-and-tooling.md`](references/testing-and-tooling.md) | 66-68 |
| General code review | [`references/review-checklist.md`](references/review-checklist.md) | All items |

Templates: [`assets/eslint.config.vue.mjs`](assets/eslint.config.vue.mjs) (Vue SPA), [`assets/eslint.config.nuxt.mjs`](assets/eslint.config.nuxt.mjs) (Nuxt with `@nuxt/eslint`), [`assets/vitest.config.nuxt.ts`](assets/vitest.config.nuxt.ts) (Nuxt `projects` test setup).

## Item Index

- **Chapter 1: Versions & Toolchain**: 1 Check versions first / 2 Nuxt 3 is EOL; migrate to Nuxt 4 / 3 Pass the TS 6 API to `vue-tsc` / 4 Vapor Mode is RC; adoption requires a decision and narrow scope / 5 Prepare for Nuxt 5 / 6 Stay on security-patched releases
- **Chapter 2: Reactivity**: 7 Prefer `ref` by default / 8 Know the limits of `reactive` / 9 Know ref unwrapping rules / 10 Use `shallowRef` for large immutable data / 11 Keep `computed` pure and stable / 12 Use a getter as `watch` source and `onWatcherCleanup` for cleanup / 13 Read updated DOM after `nextTick` / 14 Do not mix reactive Proxies with raw objects
- **Chapter 3: Components**: 15 Use `<script setup lang="ts">` and type-based `defineProps` / 16 Destructure props with defaults and pass getters to `watch` / 17 Never mutate props / 18 Use `defineModel` for `v-model` and watch for default mismatches / 19 Type `emits` with named tuples / 20 Type `provide`/`inject` with `InjectionKey` / 21 Use `useTemplateRef` for template refs and `useId` for IDs / 22 Declare type parameters with the `generic` attribute / 23 Follow essential Style Guide rules / 24 Avoid unnecessary component abstraction
- **Chapter 4: Composables**: 25 Only extract stateful logic into `useXxx` / 26 Accept `MaybeRefOrGetter` arguments and read them with `toValue` / 27 Return a plain object of `ref`s / 28 Run DOM side effects in `onMounted` and clean them up / 29 Call composables synchronously in `setup`; never use mixins
- **Chapter 5: State Management**: 30 Place state as close to where it is used as possible / 31 Never put state in module scope under SSR / 32 Use `useState(key)` with serializable values for shared Nuxt state / 33 Use `callOnce` for async initialization / 34 Return all state from Pinia setup stores / 35 Destructure stores with `storeToRefs`; do not use Vuex for new code
- **Chapter 6: Routing**: 36 Use Vue Router 5 file-based routing / 37 Return values from guards instead of calling `next()` / 38 Prevent infinite redirects and open redirects / 39 Lazy-load routes / 40 Write Nuxt middleware with `return navigateTo` and `to`/`from`
- **Chapter 7: Nuxt Data Fetching**: 41 Choose properly among `$fetch`, `useFetch`, and `useAsyncData` / 42 Make `key` unique and keep options consistent for the same key / 43 `data` is a `shallowRef` defaulting to `undefined`; branch on `status` / 44 Control blocking with `lazy` and `server: false` / 45 Minimize payload size / 46 Forward headers and cookies intentionally / 47 Keep handlers free of side effects / 48 Build API clients with `createUseFetch`; use Pinia Colada for rich caching needs
- **Chapter 8: SSR & Rendering**: 49 Avoid browser APIs and side effects requiring cleanup in `setup` / 50 Fix hydration mismatches at their root cause / 51 Choose per-route rendering modes with `routeRules` / 52 Use `Lazy` components and delayed hydration / 53 Keep plugins minimal and mark async plugins `parallel` / 54 Handle SSR for `Teleport` and custom directives
- **Chapter 9: Server, Config & Security**: 55 Use HTTP-method suffixes for server routes and validate input / 56 Import new handlers from `nuxt/server` / 57 Put secrets in private `runtimeConfig` / 58 Set `appSecret` per environment / 59 Never put untrusted values into `v-html`, URLs, styles, or templates / 60 Configure CSP and security headers / 61 Throw with `createError` without leaking internal details / 62 Respect `app` / `server` / `shared` boundaries
- **Chapter 10: Performance, SEO, Testing & Tooling**: 63 Measure before optimizing / 64 Use Nuxt's built-in components / 65 Manage SEO with `useSeoMeta` and `useHead` / 66 Test behavior / 67 Configure Nuxt tests with `@nuxt/test-utils` `projects` / 68 Run lint and type checking in CI

## What Not to Do

- Choosing patterns without checking versions (relying on reactive props destructure on Vue <= 3.4, or carrying Nuxt 3's `pending` / `=== null` checks into Nuxt 4)
- Storing per-user or per-request state in module-scoped `ref`, `reactive`, or `let` in Nuxt / SSR
- Placing secrets in `runtimeConfig.public`, `app.config`, `useState`, or client code, or reading `process.env` on the client
- Inserting unsanitized user-derived values into `v-html` or `:href`, or constructing templates dynamically at runtime
- Relying solely on route middleware for authorization without validating and authorizing in `server/` routes
- Fetching initial data with top-level `await $fetch` in `setup`, or calling `navigateTo` without `return`
- Upgrading `typescript` to 7 in a `vue-tsc` project, or applying unstable Vapor Mode indiscriminately across an entire app
- Rewriting Options API to Composition API, changing public APIs, or performing major version migrations without being asked and reporting it
- Calling external APIs or production environments during tests/verification, or deploying/publishing without explicit user instruction
- Claiming type checks or lint passed when they were not actually run
