# Chapter 1: Versions and Toolchain (Items 1–6)

## Table of Contents
- Version Quick Reference (2026-11-11)
- Item 1: Check versions first
- Item 2: Track monthly security releases
- Item 3: Migrate Next 15 → 16 using the codemod and breaking-changes table
- Item 4: Migrate removed React 19 APIs
- Item 5: Verify TS 7 and linter compatibility
- Item 6: Choose the right setup for new projects

## Version Quick Reference (2026-11-11)
| Package | Stable | Notes |
|---|---|---|
| `next` | `16.4.6` | 16.x = Active LTS. 15.x = Maintenance LTS (security support until 2027-01-31). 14 and older are EOL |
| `react` / `react-dom` | `19.3.1` | 19.3 (2026-09) stabilized `ViewTransition`, Fragment refs, and `browser()` |
| `babel-plugin-react-compiler` | `1.0.0` | Next.js uses `reactCompiler: true` (stable, off by default) |
| `eslint-plugin-react-hooks` | `7.1.1` | Includes compiler-derived rules in `recommended` |
| `eslint-config-next` | `16.4.6` | ESLint 9+ (ESLint 10 supported in 16.4). Includes `typescript-eslint` and `jsx-a11y` |
| `typescript` | `7.0.2` | Next 16.4 defaults to running project-local `tsc` for type-checking |
| `vite` / `@vitejs/plugin-react` | `8.3` / `6.3` | `plugin-react` 6 configures the compiler via `reactCompilerPreset` |
| `vitest` / `@testing-library/react` | `5.1` / `16.3` | |

Next 16 requirements: Node 20.9+, TypeScript 5.1+, Chrome/Edge/Firefox 111+, Safari 16.4+.
Newer releases may exist; check with `npm view next version` during work and prefer newer stable releases over this table.

## Item 1: Check versions first
```bash
npm ls next react react-dom typescript eslint-config-next babel-plugin-react-compiler
```
- Base assumptions on the resolved versions in the lockfile. If only `package.json` ranges are available, assume the lower bound and state this explicitly.
- Check `cacheComponents`, `partialPrefetching`, and `reactCompiler` in `next.config.*`—these change the right patterns (Chapters 7 and 5).
- On Next 16.2+, version-matched docs live in `node_modules/next/dist/docs/` (Item 68).

## Item 2: Track monthly security releases
Since 2026-07, Next.js publishes roughly monthly scheduled security releases plus out-of-band releases for urgent issues.

| Minimum Patched Version (as of 2026-11-11) | Key Fixes |
|---|---|
| `next` `16.4.5` / `15.5.29` (2026-11-03) | Cross-tenant cache leak when combining `use cache` with `unstable_cache` (High), nested `use cache` root param leak, `HttpOnly` cookie leak in Edge Route Handlers, image optimization SVG rejection bypass |
| `next` `16.4.1` / `15.5.28` (2026-10-14) | Unauthenticated RCE when `use cache` returns a typed array (Critical), image optimization RCE (`sharp >= 0.35.5`), Server Actions DoS |
| `react` `19.0.9` / `19.1.10` / `19.2.9` / `19.3.1` (2026-10-14) | Upstream RSC transport protocol fixes for the Next.js fixes above |
| (2025-12) `next` `15.0.5` / `15.5.7` / `16.0.7` et al. | CVE-2025-55182 (React2Shell, unauthenticated RSC RCE, CVSS 10), followed by DoS and source exposure fixes |

- Versions below the minimum baseline are **Critical**. Recommend upgrading immediately, and apply patch/minor updates if within request scope. Next 14 and earlier are EOL—propose migrating to 15.5 or 16.
- Check https://nextjs.org/blog for the latest advisories (if a newer security release exists, use that as the baseline).
- `experimental.agentUpgrade` (16.4, default `'security'`) surfaces security update notifications during dev/build.

## Item 3: Migrate Next 15 → 16 using the codemod and breaking-changes table
1. Run `npx @next/codemod@canary upgrade latest` (moves Turbopack config, migrates `next lint` → ESLint CLI, `middleware` → `proxy`, removes `unstable_` prefixes and `experimental_ppr`). On 16.4+, `npx next@canary upgrade --agent=latest` also works.
2. If synchronous request API access remains, run `npx @next/codemod@canary next-async-request-api .`, and generate types with `npx next typegen` (e.g., `PageProps<'/blog/[slug]'>`).
3. Inspect the codemod diff (it may rename edge middleware to `proxy.ts` or insert `instant = false` into routes).
4. Fix remaining items using the table below.
5. Verify with `next build` and runtime checks (images, redirects, proxy, parallel routes).

| Change | Fix |
|---|---|
| `params` / `searchParams` / `cookies()` / `headers()` / `draftMode()` are Promises only | `const { slug } = await params`. In synchronous Client Components, use `use(params)` |
| `middleware.ts` deprecated → `proxy.ts` (Node runtime only, `export function proxy`) | Keep `middleware.ts` if edge runtime is required and flag as a decision needed. Rename `skipMiddlewareUrlNormalize` → `skipProxyUrlNormalize` |
| Single-argument `revalidateTag(tag)` deprecated (TS error) | Use `revalidateTag(tag, 'max')`, or `updateTag(tag)` in a Server Action for read-your-writes |
| `next lint` removed; `next build` no longer runs lint | Use `eslint .` in scripts and CI; remove the `eslint` key from `next.config` |
| Every parallel route slot requires `default.js` | Add `default.js` calling `notFound()` or returning `null` |
| `serverRuntimeConfig` / `publicRuntimeConfig` removed | Use environment variables (after `await connection()` on the server; Item 59) |
| Turbopack is default; custom webpack config fails build | Migrate to Turbopack or pass `next build --webpack`. Tilde (`~`) Sass imports are unsupported |
| `next/image`: `priority` deprecated → `preload`; `qualities` defaults to `[75]`; `minimumCacheTTL` 4h; `16` removed from `imageSizes`; `dangerouslyAllowLocalIP`; `maximumRedirects` 3; local image queries require `localPatterns.search`; `images.domains` deprecated | See Items 63 & 62 |
| `experimental.dynamicIO` / `useCache` / `ppr` removed | If used, migrate to `cacheComponents: true` (changes behavior; Item 49). Otherwise delete |
| No longer overrides `scroll-behavior: smooth` automatically | Add `<html data-scroll-behavior="smooth">` if desired |
| AMP and `unstable_rootParams` removed | AMP is retired; use `next/root-params` |

Key points from the official migration checklist: never mechanically rename edge middleware, do not enable React Compiler or Cache Components solely to finish an upgrade, and do not consider migration complete just because `next build` passes.

## Item 4: Migrate removed React 19 APIs
```bash
npx codemod@latest react/19/migration-recipe        # render→createRoot, string refs, act import, useFormState, propTypes→TS
npx types-react-codemod@latest preset-19 ./src
```
- **Removed**: `propTypes` / `defaultProps` on function components, legacy context, string refs, `createFactory`, `ReactDOM.render` / `hydrate` / `unmountComponentAtNode` / `findDOMNode`, `act` from `react-dom/test-utils`, UMD builds.
- **Deprecated**: `forwardRef`, `<Context.Provider>`, `element.ref`, `react-test-renderer`, `ReactDOM.useFormState`.
- **TypeScript**: `useRef()` requires an initial argument; JSX namespace is `React.JSX`; ref callbacks must not implicitly return a value (`ref={el => { node = el }}`).
- `react-dom` throws on `javascript:` URLs in `src`/`href` (Item 60).

## Item 5: Verify TS 7 and linter compatibility
- Next 16.4's `next build` defaults to project-local `tsc`, allowing TypeScript 7 (setting `experimental.useTypeScriptCli: false` breaks `next build` on TS 7).
- `eslint-config-next` bundles `typescript-eslint` (which requires the TypeScript JS API). When adopting TS 7, follow the `effective-typescript` procedure (aliasing TS 6 for the JS API).
- When in doubt, prioritize a setup where both type-checking and linting pass, and flag a TypeScript major upgrade as a decision needed.

## Item 6: Choose the right setup for new projects
| Requirement | Recommended Setup |
|---|---|
| Web app needing SEO, server data fetching, and authentication | Next.js App Router (`create-next-app`; Cache Components and Partial Prefetching are enabled by default) |
| Client-only SPA (internal tool, existing backend API) | Vite + React (`npm create vite@latest -- --template react-ts`) |
| Existing Pages Router app | Maintain as-is and propose building new routes in `app/` (do not start new Pages Router projects) |
| React Router framework mode, TanStack Start, Expo | Out of scope for this skill; apply only general React items (Chapters 2–5) |
