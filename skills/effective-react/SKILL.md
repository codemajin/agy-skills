---
name: effective-react
description: >
  Applies modern React 19 (19.3, including Vite/framework-less) and Next.js App Router 16 (16.4, verified
  2026-11) best practices across 10 chapters and 68 items for creating, reviewing, refactoring, and migrating
  code. Covers security releases, Next 15-to-16 migration, Rules of React, avoiding unnecessary useEffect,
  Actions, use, Activity, React Compiler, Server/Client boundaries, Cache Components (use cache, updateTag),
  Server Action auth and DAL, secrets/XSS, testing, ESLint, and check_react.py. Use when creating, fixing,
  reviewing, or upgrading .tsx/.jsx, next.config, app/ routes, proxy.ts/middleware.ts, custom hooks, or
  react/next dependencies, or debugging hydration, Server Actions, and caching. Excludes new Pages Router,
  React Native, and React Router framework mode / TanStack Start specifics. Pair with effective-typescript,
  effective-html, secure-coding, and web-api-design.
---

# effective-react

A skill for creating, fixing, reviewing, and migrating React 19 and Next.js App Router 16 code in a structured order: **Version Check → Design Decisions → Implementation / Review → Automated Checks → Report**.
Knowledge is organized into 68 items (`Item N`), allowing review findings to cite exact item numbers. Primary sources are react.dev, nextjs.org docs and blog, GitHub Releases, and the npm registry.
Last verified: 2026-11-11. As of this date, the stable releases are React 19.3.1 and Next.js 16.4.6 (Next 16 is Active LTS; Next 15 is Maintenance LTS), and Next.js publishes monthly security releases.

## Core Principles

1. **Verify versions and security patches first.** Next.js ships monthly security fixes, including RCEs in RSC and `use cache`. Correct patterns differ between React 18 vs. 19, Next 15 vs. 16, and with vs. without Cache Components. Never choose patterns without checking the lockfile (Items 1–6).
2. **Keep rendering pure, and use Effects only for external synchronization.** Compute derived values during render and handle events in event handlers. React Compiler and lint rules rely on this assumption (Items 7–23).
3. **Default to Server Components.** Place `'use client'` on interactive leaf components, and pass only minimal serializable props across the boundary. Never pass raw DB records or full session objects (Items 36–41).
4. **Treat Server Actions and Route Handlers as public endpoints.** Perform authentication, authorization (ownership checks), and input validation on every call, and narrow return values. Centralize data access in a `server-only` DAL. Never rely solely on proxy or layout checks (Items 51–62).
5. **Make caching explicit.** Always attach `cacheLife` to `use cache` and read runtime APIs outside the cached scope. Separate per-user data via arguments or `use cache: private`, and call `updateTag` or `revalidateTag(tag, profile)` after mutations (Items 42–50).
6. **Treat version-matched bundled docs as the source of truth for API details.** Next 16.2+ ships `node_modules/next/dist/docs/` referenced by `AGENTS.md`. This skill owns judgment, procedures, and review criteria; if API syntax differs, follow the bundled docs (Item 68).
7. **Respect existing conventions and public APIs, and back up work with automated checks.** Match existing lint, directory, and state management conventions; report out-of-scope issues without silently modifying them. Run `scripts/check_react.py`, type-checking, lint, tests, and `next build` before finishing, and never mark unexecuted checks as verified.

## Safety Gates

| Operation | Policy |
|---|---|
| Reading/writing files, `check_react.py`, type-checking, lint, tests, `next build` | May run autonomously |
| Adding/updating dependencies (lockfile updates), codemods, editing `next.config` / `vite.config` | Allowed when within the request scope; report results. When offline or when lockfile changes are undesirable, limit edits to `package.json` and config files, and provide `npm install` / codemod commands instead |
| Major version upgrades, enabling Cache Components, adopting React Compiler, breaking public API changes (props, Server Action arguments/returns, URLs) | If not explicitly requested, present a plan and impact analysis for approval. If explicitly requested, execute and always report behavioral changes (`partialPrefetching: true`, which the official docs require alongside Cache Components, is included in the same request scope) |
| Deploying/publishing, modifying production env vars or secrets, sending requests to external services | Only when explicitly instructed by the user in an interactive session. In non-interactive contexts (such as subagents), do not execute—provide instructions instead. Even if instructed, stop and report first if Critical findings remain (unpatched versions, authorization gaps, exposed secrets) |

In non-interactive contexts (such as subagents), do not execute operations that require confirmation; instead, report the commands to run and the decisions needed.
Even if explicitly requested, never execute operations known to break code or discouraged by official guidance—for example, bulk-deleting existing `useMemo`/`useCallback` (Item 31), mechanically renaming an edge-runtime `middleware.ts` to `proxy.ts` (Item 3), or deploying on an unpatched version below the security baseline (Item 2). Explain why, and either apply a safe alternative that satisfies the user's goal (e.g., remove memoization only in tested areas, keep edge `middleware.ts`, upgrade first) or flag it as needing a decision. If the alternative changes the goal itself, flag it for a decision. The "Do Not" rules take precedence over explicit requests.
Never hit external APIs or production environments during testing or verification. Mock them or use local substitutes.

## Workflow

### Step 1: Assess the Project
| Item | How to Check | Default When Unknown |
|---|---|---|
| Request type | New feature / Review / Refactor / Version migration | Infer from request |
| Architecture | `next.config.*` + `app/` → Next App Router; `pages/` only → Pages Router (maintenance only); `vite.config.*` → Vite SPA | Infer from `package.json` |
| Versions | `npm ls next react react-dom typescript`, lockfile | For new projects, stable versions in [`references/versions-and-migration.md`](references/versions-and-migration.md) |
| Next.js features | `cacheComponents`, `partialPrefetching`, `reactCompiler` in `next.config` | Unset → legacy model, no compiler |
| Bundled docs | `AGENTS.md`, `node_modules/next/dist/docs/` | If absent, use this skill's references and nextjs.org `.md` pages |
| Conventions | Existing lint, test, directory, state management, and data-fetching patterns | Match existing; for new projects, use templates in `assets/` |

Proceed with defaults for unknown items and state them under "Assumptions" at the top of your report. When neither a lockfile nor `node_modules` exists, assume the lower bound of the `package.json` version ranges and note this explicitly.

### Step 2: Align Versions and Security
Read [`references/versions-and-migration.md`](references/versions-and-migration.md).
- If `next` or `react` is below the security-patched baseline, flag it as **Critical** and prioritize upgrading (patch/minor updates may be applied within request scope). Next 14 and earlier are EOL.
- For Next 15 → 16 migration, follow: codemod → fix remaining items using the breaking-changes table → `next build` → verify runtime behavior. Run the codemod first when the environment allows (`npx @next/codemod@canary upgrade latest`). If it cannot be run and changes are made manually, report why and list the codemod items handled manually. If migration was not requested, propose it.
- Inspect the diff after running the codemod. The `upgrade` codemod may rename edge `middleware.ts` to `proxy.ts` and insert `export const instant = false` into routes. Restore edge-dependent middleware, and report whether `instant = false` is kept for incremental adoption or removed from updated routes. If the codemod itself fails, report the cause and any workaround used.
- Store backups or temporary files in a scratch area outside the working directory (or rely on git diff if no scratch area is available) so they are excluded from codemods and linting.
- Do not enable Cache Components or React Compiler as a side effect of migration unless explicitly requested (if explicitly requested, proceed per the Safety Gates). Otherwise, list them as decisions needed, explaining the impact (caching semantics, UI state retention, build times).
Exit criteria: target versions and whether Cache Components and React Compiler are enabled are decided.

### Step 3: Write or Refactor Code
Consult the Decision Table below, read the relevant reference files, and align code with the "Do" patterns. If bundled docs exist, also read the pages for the APIs you use.
- Write new components as pure function components. Accept `ref` as a prop, use destructuring for defaults, and do not store derived values in state (Items 7–17).
- In Next.js, start with Server Components and extract only interactive parts into `'use client'` leaf components (Items 36–41).
- Use `<form action>` + Server Action + `useActionState` as the standard pattern for forms and mutations, performing authentication, authorization, and validation inside the action (Items 24, 51–56).
- When modifying code, list all behavioral changes (rendering, caching, fetch timing, public APIs, UI state retention).
- When writing or updating tests, verify behavior via ARIA roles and mock external calls. Verify `async` Server Components with E2E tests (Item 66).
- If minimal required files (such as `vite.config.ts`, `tsconfig.json`, `index.html`, or test config for a Vite SPA) are missing and needed for the request, add the minimal set and report what was added. For `tsconfig.json`, follow `effective-typescript` templates for Vite, or let `next dev`/`next build` auto-generate the recommended config for Next.js (if it cannot be generated, add a minimal config including `next-env.d.ts`, `.next/types/**/*.ts`, `**/*.ts`, `**/*.tsx`). Add `paths` if existing code uses aliases like `@/`. If strict flags conflict with out-of-scope existing files, omit those flags instead of editing out-of-scope files, and report it.

### Step 4: Review Code
Work through [`references/review-checklist.md`](references/review-checklist.md) from top to bottom. Tag every finding with `Item N` and a severity (`Critical` / `High` / `Medium` / `Low`), ordered by severity.
- Treat `check_react.py` output as leads; make final judgments in context. Manually verify items the script cannot detect (authorization logic, IDOR, DTO over/under-exposure, cache key separation, Effect intent).
- Assign severity using the checklist definitions. `check_react.py` severities are initial heuristics—adjust up or down based on context (e.g., destructive action, user-controlled input) and state your reasoning when adjusting.
- To determine data provenance, cite code, comments, naming, or data flow (e.g., user-writable columns). If provenance is unclear, assign High and note "Critical if user-controlled."
- Treat stubs (e.g., `// implementation omitted`) as if they will run as written. If dangerous, flag conditionally ("Critical if shipped to production as-is") and include under Decisions Needed.
- For findings that can only be confirmed by `next build` (e.g., Cache Components validation errors), add "(requires `next build` verification)" if build cannot be executed.
- When secrets are exposed, include key rotation under Decisions Needed in addition to code fixes. Issues in dependencies outside the repository (e.g., external API routes being called) belong under Out-of-Scope Findings.
- Out-of-scope findings are issues discovered outside the requested files or review focus. If the user asked for a full project review, the entire project is in scope.
- Report non-React/Next issues you encounter (SQL construction, undeclared dependencies, missing error handling, etc.). Refer to `secure-coding` for general vulnerability details.

### Step 5: Run Automated Checks
Run via `run_command`:
```bash
python3 <this-skill-dir>/scripts/check_react.py <project-dir>   # supports --format json / --min-severity medium
npx next typegen && npx tsc --noEmit     # For Vite: npx tsc -b --noEmit (match project setup)
npx eslint .                             # If unconfigured, suggest a template from assets/
npx vitest run
npx next build                           # For Next.js; also surfaces Cache Components validation errors
```
- If ESLint is not configured, do not install dependencies unprompted—suggest the matching template from `assets/` (install only if ESLint setup is part of the request).
- `next build` may fetch external APIs during prerendering. To avoid hitting external services, override the target URL via an environment variable pointing to a local mock (a small change to allow env override while preserving the default is acceptable), or intercept `fetch` with `NODE_OPTIONS=--import`, and report that you did so. If mocking is not feasible, mark `next build` as "Not run."
- For parts that cannot run locally due to edge middleware or external services (e.g., Edge Config), explicitly note what could not be verified. If temporarily disabled to verify other parts, confirm you restored them.
- Mark checks that could not run (missing dependencies, no network, etc.) as "Not run" with the reason. Never claim type-checking passed based solely on `check_react.py`.
- `check_react.py` exit codes: `0` = no findings at/above min-severity, `1` = findings detected, `2` = argument or I/O error.

### Step 6: Report
Return the report directly in your response. If saving to a file was requested, write the same structure there (if environment constraints prevent writing, return the full report in chat and explain why). Follow this order:
1. **Assumptions** (versions, architecture, Cache Components / React Compiler status, bundled docs availability)
2. **Changes or Findings** (Item number, severity, file/line, fix)
3. **Behavioral Changes**
4. **Decisions Needed** (upgrades, Cache Components, React Compiler, public API changes, key rotation, etc.)
5. **Out-of-Scope Findings**
6. **Checks Run and Results / Checks Not Run**

## Decision Table

| Cue | Reference to Read | Main Items |
|---|---|---|
| Versions, CVEs, Next 15→16, React 18→19, TS 7, new project setup | [`references/versions-and-migration.md`](references/versions-and-migration.md) | 1–6 |
| Purity, Rules of Hooks, `key`, resetting state, `ref`, `forwardRef`, `propTypes` | [`references/components-and-rules.md`](references/components-and-rules.md) | 7–14 |
| State shape, `useEffect`, derived state, fetch races, `useEffectEvent`, custom hooks | [`references/state-and-effects.md`](references/state-and-effects.md) | 15–23 |
| Forms, `useActionState`, `useOptimistic`, `use`, Transitions, `Activity`, `ViewTransition`, `browser()` | [`references/react19-apis.md`](references/react19-apis.md) | 24–30 |
| Input-driven search/filtering (non-blocking UI, avoiding stale overwrites) | [`references/state-and-effects.md`](references/state-and-effects.md) and [`references/react19-apis.md`](references/react19-apis.md) | 20, 27 |
| React Compiler, `useMemo`/`useCallback`/`memo`, slow renders, bundle size | [`references/compiler-and-performance.md`](references/compiler-and-performance.md) | 31–35 |
| Server/Client Components, `'use client'`, prop serialization, Providers, `server-only` | [`references/server-client-boundary.md`](references/server-client-boundary.md) | 36–41 |
| Data fetching, Suspense, `use cache`, `cacheLife`, `cacheTag`, revalidation, legacy segment config, TanStack Query | [`references/next-data-and-caching.md`](references/next-data-and-caching.md) | 42–50 |
| Server Actions, form validation, `redirect`, `error.js`, `notFound`, deployment skew errors | [`references/next-mutations-and-errors.md`](references/next-mutations-and-errors.md) | 51–55 |
| AuthN/AuthZ, DAL/DTO, `proxy`, env vars, XSS, caching + auth, CSP, image config | [`references/next-security.md`](references/next-security.md) | 56–62 |
| Images/fonts/scripts, hydration errors, SEO, testing, ESLint, bundled docs & official skills | [`references/performance-seo-testing.md`](references/performance-seo-testing.md) | 63–68 |
| Full code review | [`references/review-checklist.md`](references/review-checklist.md) | All items |

Templates: [`assets/eslint.config.next.mjs`](assets/eslint.config.next.mjs) (Next.js with `eslint-config-next`), [`assets/eslint.config.vite.mjs`](assets/eslint.config.vite.mjs) (Vite SPA), [`assets/vitest.config.mts`](assets/vitest.config.mts) (Vitest + RTL for Next.js / Vite).

## Item Index

- **Ch. 1 Versions & Toolchain**: 1 Check versions first / 2 Track monthly security releases / 3 Migrate Next 15→16 with codemod and breaking-changes table / 4 Migrate removed React 19 APIs / 5 Verify TS 7 and linter compatibility / 6 Choose the right setup for new projects
- **Ch. 2 Components & Rules of React**: 7 Keep rendering pure / 8 Never mutate props, state, or hook values / 9 Call hooks at the top level / 10 Never call components directly or define them inside other components / 11 Use stable IDs for list keys / 12 Reset state with `key` / 13 Accept `ref` as a prop and render `<Context value>` / 14 Use destructuring for default values
- **Ch. 3 State & Effects**: 15 Keep minimal state and compute derived values / 16 Avoid contradictory state pairs / 17 Don't copy props into state / 18 Use Effects only for external synchronization / 19 Handle events in event handlers / 20 Prevent fetch races in Effects with cleanup / 21 Extract non-reactive logic with `useEffectEvent` / 22 Name custom hooks by purpose, not lifecycle / 23 Read external stores with `useSyncExternalStore`
- **Ch. 4 React 19 APIs**: 24 Build forms with `action` and `useActionState` / 25 Use `isPending`/`useFormStatus` for pending state and `useOptimistic` for optimistic updates / 26 Read Promises and Context with `use` / 27 Choose between Transitions and `useDeferredValue` / 28 Hide UI while preserving state with `Activity` / 29 Apply `ViewTransition` to Transition updates / 30 Isolate browser-only code with `browser()` or Effects
- **Ch. 5 Compiler & Performance**: 31 Rely on the compiler for new code; don't bulk-delete existing memoization / 32 Adopt the compiler incrementally and pass lint first / 33 Measure before optimizing / 34 Lighten heavy updates with Transitions and splitting / 35 Reduce bundle size with lazy loading
- **Ch. 6 Server & Client Boundaries**: 36 Default to Server Components / 37 Keep `'use client'` at the leaves / 38 Pass minimal serializable props across the boundary / 39 Pass Server Components via `children` / 40 Make Providers Client Components and place them deep / 41 Prevent environment leakage with `server-only`
- **Ch. 7 Data Fetching & Caching**: 42 Fetch on the server and parallelize / 43 Place Suspense close to slow data / 44 Deduplicate per-request work with `React.cache` / 45 Always pair `use cache` with `cacheLife` / 46 Read runtime APIs outside `use cache` and pass values as arguments / 47 Never mix per-user data in public caches / 48 Call `updateTag` or `revalidateTag(tag, profile)` after mutations / 49 Migrate legacy route segment configs / 50 Add a client data cache only when needed
- **Ch. 8 Mutations & Error Handling**: 51 Use Server Actions for mutations only and expect sequential execution / 52 Validate inputs and return expected errors as values / 53 Revalidate before calling `redirect` / 54 Use `retry` in `error.js` and provide `global-error` / 55 Prepare for action ID mismatches across deployments
- **Ch. 9 Security**: 56 Authenticate and authorize in every Server Action and Route Handler / 57 Restrict data with a DAL and DTOs / 58 Never rely on `proxy` or `layout` as the sole authorization gate / 59 Keep secrets out of `NEXT_PUBLIC_` and Client Components / 60 Sanitize HTML and validate URLs before rendering / 61 Never put secrets in cache keys or tags / 62 Tighten CSP and image optimization settings
- **Ch. 10 Performance, SEO, Testing & Tooling**: 63 Use `next/image`, `next/font`, and `next/script` / 64 Fix hydration mismatches at the root cause / 65 Manage SEO with the Metadata API / 66 Test behavior and verify `async` Server Components with E2E / 67 Run ESLint flat config and `react-hooks` in CI / 68 Use bundled docs and official skills

## Do Not

- Choose patterns without checking versions and security patches; recommend deploying on an unpatched version.
- Skip authentication, authorization, or input validation in Server Actions or Route Handlers; rely solely on `proxy`, `layout`, or page-level checks.
- Pass raw DB records, sessions, or tokens into Client Components or Server Action return values; prefix secrets with `NEXT_PUBLIC_`; read secret `process.env` variables in Client Components.
- Pass unsanitized user-controlled HTML to `dangerouslySetInnerHTML`; pass user-controlled URLs to `href`/`src` without scheme validation.
- Call `cookies()`/`headers()` inside `use cache`; store per-user data in a public cache without user-distinguishing arguments; put secrets in cache keys or tags.
- Trigger side effects during render; sync derived values to state in Effects; fetch in Effects without cleanup.
- Bulk-delete existing `useMemo`/`useCallback`/`memo`; silently enable Cache Components or React Compiler, run major upgrades, or break public APIs without requesting approval or reporting.
- Rename an edge-runtime `middleware.ts` to `proxy.ts` (Node-only) without checking edge dependencies.
- Broadly mask hydration mismatches with `suppressHydrationWarning`.
- Leave deprecated or renamed npm dependencies unreported (report them as out-of-scope findings).
- Hit external APIs or production environments during testing or verification; deploy or publish without explicit user instruction.
- Claim type-checking, linting, or builds are verified when they were not executed.
