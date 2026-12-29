# Chapter 1: Versions & Toolchain (Items 1-6)

Last verified: 2026-11-10. Versions are verified against npm dist-tags and GitHub Releases.

## Table of Contents
- Version Quick Reference
- Item 1: Check versions first
- Item 2: Nuxt 3 is EOL; migrate to Nuxt 4
- Item 3: Pass the TS 6 API to `vue-tsc`
- Item 4: Vapor Mode is RC; adoption requires a decision and narrow scope
- Item 5: Prepare for Nuxt 5
- Item 6: Stay on security-patched releases

## Version Quick Reference
| Package | Stable Version | Notes |
|---|---|---|
| vue | 3.5.45 | 3.6.0-rc.14 is RC (Vapor, alien-signals-based reactivity) |
| nuxt | 4.6.4 | Node `^22.22.3 \|\| ^24.15.0 \|\| >=26`. Nuxt 3 (3.21.11) reached EOL on 2026-07-31 |
| vue-router | 5.4.0 | peer: vue ^3.5.34, pinia ^3.0.4 \|\| ^4.0.2 |
| pinia / @pinia/nuxt | 4.1.0 / 1.0.3 | Pinia 4 is ESM only. Install `@vue/devtools-api` v8 alongside |
| vite / @vitejs/plugin-vue | 8.3.7 / 6.0.10 | Rolldown |
| vue-tsc | 3.3.14 | Does not work with the TS 7 `typescript` package (Item 3) |
| vitest / @nuxt/test-utils / @vue/test-utils | 5.1.0 / 4.4.0 / 2.5.1 | |
| eslint-plugin-vue / @nuxt/eslint | 10.12.1 / 1.17.0 | flat config |

## Item 1: Check versions first
Correct idioms differ between Vue 3.4 and 3.5 (reactive props destructure), Nuxt 3 and 4 (`data`, `key`, directory layout), Vue Router 4 and 5, and TypeScript 6 and 7.
```bash
npm ls vue nuxt vue-router pinia @pinia/nuxt typescript vue-tsc vite vitest 2>/dev/null
cat package.json; ls app server 2>/dev/null   # Check whether Nuxt 4 layout (app/) or legacy layout is used
```
- Base decisions on the actual resolved versions in the lockfile, not solely on `package.json` version ranges.
- If versions are unknown for a new project, assume the stable versions in the table above and state them under "Assumptions" in the report.

## Item 2: Nuxt 3 is EOL; migrate to Nuxt 4
Nuxt 3 no longer receives security fixes. Perform migration in the following order:
1. Run `npx nuxt upgrade --dedupe`, or update specifying `nuxt@^4`.
2. Run `npx codemod@0.18.7 nuxt/4/migration-recipe` (version pinned by the official guide). Fix anything the codemod misses manually.
3. Verify the following breaking changes (many are outside the codemod's scope):

   | Change | How to Fix |
   |---|---|
   | `app/` is now `srcDir` | Move files into `app/` or set `srcDir: '.'` (moving is optional) |
   | `useFetch` / `useAsyncData` sharing a key share `data` | Align `deep`, `transform`, `pick`, `getCachedData`, `default`, or use distinct keys (Item 42) |
   | `data` is now a `shallowRef` | Pass `deep: true` if mutating nested properties (Item 43) |
   | `data` and `error` default to `undefined` | Replace `=== null` checks with `status` or `!data.value` |
   | `pending` is `true` only when `status === 'pending'` | Branch on `status === 'pending'` |
   | Boolean `dedupe: true/false` removed | Use `'cancel'` / `'defer'` |
   | `getCachedData(key, nuxtApp, ctx)` | Branch on `ctx.cause` |
   | TypeScript split via project references | Remove `extends` of `.nuxt/tsconfig.json`; use `vue-tsc -b --noEmit` |
   | `noUncheckedIndexedAccess: true` by default | Fix resulting type errors |
   | Unhead v2 | Remove `hid`, `vmid`, `children`, `body` |
   | `window.__NUXT__` removed | Use `useNuxtApp().payload` |
   | Top-level `generate` removed | Use `nitro.prerender.routes` / `ignore` |

   - **Moving to `app/` vs setting `srcDir: '.'`**: For small-to-medium projects, move to `app/` (the Nuxt 4 default; the codemod moves files automatically, or move manually if the codemod cannot run). For large projects with many hardcoded paths in configs, tests, and CI, complete the upgrade first with `srcDir: '.'` and move to `app/` in a separate change.
   - **Coupled major upgrades**: Include module upgrades required for Nuxt 4 (`@pinia/nuxt` 0.x -> 1.x with `pinia` 2 -> 4, `@nuxt/test-utils` 4.x, etc.) within the migration scope. Verify version compatibility against each package's `peerDependencies` and list them in the report. Pinia 4 requires `@vue/devtools-api ^8.2.1` as a peer dependency (verified on `pinia` 4.1.0).
   - In Nuxt 4, the root `tsconfig.json` should use `references` pointing to `.nuxt/tsconfig.app.json`, `.nuxt/tsconfig.server.json`, `.nuxt/tsconfig.shared.json`, and `.nuxt/tsconfig.node.json` (do not `extends` `.nuxt/tsconfig.json`). You may add this if missing.
   - If `nuxt.config` lacks `compatibilityDate` (e.g., `'2026-11-01'`), add it to pin Nitro preset behavior by date.
4. Pass type checking and tests. Because migration is a breaking change, confirm scope with the user before starting (proceed if explicitly requested).
- Source: https://nuxt.com/docs/4.x/getting-started/upgrade

## Item 3: Pass the TS 6 API to `vue-tsc`
`vue-tsc` 3.3.x imports and patches `typescript/lib/tsc`, so it crashes with `ERR_PACKAGE_PATH_NOT_EXPORTED` under `typescript@7`. `nuxi typecheck` also uses `vue-tsc`.
```jsonc
// Default (simplest)
{ "devDependencies": { "typescript": "~6.0.3", "vue-tsc": "^3.3.14" } }

// When also using TS 7 for fast .ts checking (alias the `typescript` name itself to 6.0)
{ "devDependencies": {
    "typescript": "npm:@typescript/typescript6@^6.0.2",
    "@typescript/native": "npm:typescript@^7.0.2",
    "vue-tsc": "^3.3.14" } }
```
- Verified on a real machine on 2026-11-10: both configurations run `vue-tsc` as `Version 6.0.3` and catch type errors inside `.vue` files. Simply installing `typescript@7` alongside `@typescript/typescript6` fails.
- Default to the first configuration (pinning TS 6). If the user explicitly wants TS 7 and benefits from TS 7's `tsc` for fast `.ts` checks, use the second alias configuration. In either case, explain that type checking involving `.vue` files (`vue-tsc` / `nuxi typecheck`) runs on the TS 6 API.
- If a dependency update bot or `npm i typescript@latest` bumps `typescript` to 7, revert immediately. Keep this pin until `vue-tsc`'s CHANGELOG explicitly declares TS 7 support (planned via v4's content mapper).
- Follow `effective-typescript` for general TypeScript configuration.

## Item 4: Vapor Mode is RC; adoption requires a decision and narrow scope
Vapor (`<script setup vapor>`) exists only in Vue 3.6 RC, not in stable 3.5.
- Unsupported features: Options API, `app.config.globalProperties`, `getCurrentInstance()` (returns `null`), `@vue:xxx`, `v-memo`, template refs exposing `$el`/`$attrs`, etc. Suspense support has not been confirmed from primary sources (unverified).
- When adopting: pin the Vue version, benchmark first, and apply only to isolated leaf components or pages where profiling shows a win. Avoid nesting Vapor inside VDOM UI library components. Only make an entire app Vapor (`createVaporApp`) for greenfield apps written 100% in Vapor.
- Nuxt 4.6: set `vue: { vapor: true }` and mark individual SFCs with `<script setup vapor lang="ts">` (requires `vue ^3.6.0-rc.2`).
- Always report production adoption as a user decision item.
- Sources: https://github.com/vuejs/core/releases/tag/v3.6.0-rc.1 , https://nuxt.com/blog/v4-6

## Item 5: Prepare for Nuxt 5
Nuxt 5 (Nitro v3 / h3 v2) is unreleased as of 2026-11-10.
- Import newly written server handlers from `nuxt/server` (Item 56).
- Setting `future: { compatibilityVersion: 5 }` lets you opt into upcoming defaults together (`typedPages`, typed `$fetch`, case-sensitive routing, early return for `navigateTo`, `clearNuxtState` reset behavior, etc.). Run tests before enabling in production.
- `nuxt init` has been removed (use `npm create nuxt@latest`).

## Item 6: Stay on security-patched releases
Nuxt ships frequent security patches: 4.5.1 fixed server-side RCE and route-rule authorization bypass; 4.6.3 fixed dev server issues; 4.6.4 addressed 8 advisories (stripping details from production SSR errors and restricting `cache`/`swr`/`isr` to `GET`/`HEAD`).
- Recommend staying on the latest 4.x patch release (`npx nuxt upgrade --dedupe`) and the latest stable Vue 3.5.x patch.
- Never expose the dev server publicly (restrict `devServer.allowedHosts` to what is required).
