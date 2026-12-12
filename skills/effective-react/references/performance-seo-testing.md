# Chapter 10: Performance, SEO, Testing, and Tooling (Items 63–68)

## Table of Contents
- Item 63: Use `next/image`, `next/font`, and `next/script`
- Item 64: Fix hydration mismatches at the root cause
- Item 65: Manage SEO with the Metadata API
- Item 66: Test behavior and verify `async` Server Components with E2E
- Item 67: Run ESLint flat config and `react-hooks` in CI
- Item 68: Use bundled docs and official skills

Sources: https://nextjs.org/docs/app/guides/production-checklist, https://nextjs.org/docs/app/getting-started/images, https://nextjs.org/docs/app/api-reference/components/image, https://nextjs.org/docs/messages/react-hydration-error, https://nextjs.org/docs/app/guides/testing, https://nextjs.org/docs/app/guides/testing/vitest, https://nextjs.org/docs/app/guides/upgrading/version-16, https://nextjs.org/docs/app/guides/ai-agents

## Item 63: Use `next/image`, `next/font`, and `next/script`
- `next/image`: `alt` is required. Provide `width`/`height` (automatic for static imports) or `fill` + `sizes`. Restrict remote hosts via `remotePatterns` (Item 62).
- LCP images: `priority` is deprecated in Next 16. `preload` is available, though `loading="eager"` or `fetchPriority="high"` is usually sufficient.
- `quality` is clamped to `images.qualities` (default `[75]`); add extra values to config if needed.
- Self-host fonts with `next/font` to prevent layout shift. Load third-party scripts via `next/script` with an appropriate `strategy`.
- In Vite SPAs, set `width`/`height`, `loading="lazy"`, and `decoding="async"` on `<img>`, and `fetchpriority="high"` on the LCP image (see `effective-html`).

## Item 64: Fix hydration mismatches at the root cause
| Cause | Fix |
|---|---|
| Invalid HTML nesting (`<div>`/`<ul>` inside `<p>`, `<a>` inside `<a>`, `<button>` inside `<button>`) | Fix the markup |
| Reading `typeof window`, `window`, `localStorage`, `Date()`, `Math.random()`, or locale-dependent formatting during render | Render after an Effect, use `use(browser())` + `<Suspense>` (React 19.3+, Item 30), pass a server snapshot to `useSyncExternalStore`, or use `dynamic(..., { ssr: false })` inside a Client Component |
| Setting `<html>` attributes (`theme`, `lang`) from cookies | Set them before paint using an inline script in `<head>` |
| Browser extensions, CDN HTML rewriting, or iOS phone number detection | Reproduce with extensions disabled, disable CDN HTML minification, add `<meta name="format-detection" content="telephone=no, date=no, email=no, address=no">` |
| CSS-in-JS configuration | Follow the official registry setup |

Use `suppressHydrationWarning` only on a single leaf element with an unavoidable mismatch (such as a timestamp)—it only suppresses one level deep and does not fix mismatched text. Never apply it broadly to hide bugs.

## Item 65: Manage SEO with the Metadata API
- Use `export const metadata` or `generateMetadata`, plus `opengraph-image`, `sitemap`, and `robots`.
- Under Cache Components, reading runtime or uncached data in `generateMetadata` triggers a validation error. Wrap external data in `'use cache'`, or follow the official dynamic marker guide if runtime data is truly required.
- For certain crawlers, Next.js automatically buffers and returns complete HTML instead of streaming (detected via User-Agent).
- In Vite SPAs, React 19 automatically hoists `<title>` and `<meta>` rendered inside components into `<head>`.

## Item 66: Test behavior and verify `async` Server Components with E2E
| Target | Tool |
|---|---|
| Hooks, pure functions, synchronous components | Vitest + React Testing Library (`jsdom`) |
| `async` Server Components, form flows, auth, caching behavior | Playwright (E2E against `next build && next start`) |
| DAL and Server Action logic | Unit tests for DAL functions (mocking DB and session) |

- Official Next.js setup: `npm i -D vitest @vitejs/plugin-react jsdom @testing-library/react @testing-library/dom vite-tsconfig-paths`, configured with [`assets/vitest.config.mts`](../assets/vitest.config.mts). `vite-tsconfig-paths` is only needed when using tsconfig `paths` (e.g., `@/`).
- RTL's automatic cleanup requires a global `afterEach`, so the template sets `globals: true` (otherwise call `afterEach(cleanup)` per test). To use matchers like `toBeInTheDocument`, install `@testing-library/jest-dom` and add `import '@testing-library/jest-dom/vitest'` in a setup file.
- Query by ARIA role and accessible name (`getByRole('button', { name: 'Save' })`), not implementation details (internal state, CSS classes). Simulate interactions with `@testing-library/user-event`.
- Use fake timers (`vi.useFakeTimers()`) for debouncing and mock external APIs with `vi.fn` / `vi.spyOn` or MSW. Never call live external APIs.
- `react-test-renderer` is deprecated. Import `act` from `react`. Do not write snapshots that depend on `useId` prefixes (`_r_` in React 19.2).
- To protect Cache Components static shells, use the official `instant()` tests (Instant Navigation guide).

## Item 67: Run ESLint flat config and `react-hooks` in CI
- Next 16 removed `next lint`, and `next build` no longer runs ESLint. Add `eslint .` to `package.json` scripts and CI (codemod: `next-lint-to-eslint-cli`).
- Next.js: `eslint-config-next` (flat config, ESLint 9+, ESLint 10 supported in 16.4; bundles `typescript-eslint`, `react`, `react-hooks`, `jsx-a11y`) → [`assets/eslint.config.next.mjs`](../assets/eslint.config.next.mjs).
- Vite: `eslint-plugin-react-hooks` `configs.flat.recommended` + `typescript-eslint` → [`assets/eslint.config.vite.mjs`](../assets/eslint.config.vite.mjs).
- `eslint-plugin-react-hooks` v7 `recommended` includes compiler-derived rules. Enable them even without React Compiler and fix violations incrementally. Never disable `exhaustive-deps` to silence warnings.
- Run lint, type-check, tests, and build in CI. Check dependency vulnerabilities via `npm audit` and report them as out-of-scope findings.

## Item 68: Use bundled docs and official skills
- Next 16.2+ bundles version-matched docs at `node_modules/next/dist/docs/`, and Next 16.3+ `next dev` writes a reference block into `AGENTS.md`. Consult those docs for API usage; if they conflict with this skill, follow the bundled docs. On 16.1 or earlier, run `npx @next/codemod@canary agents-md`.
- Online references: append `.md` to nextjs.org doc URLs, read `/docs/llms.txt`, or check `/docs/messages/<code>` for error explanations and pitfalls.
- The dev server MCP endpoint (`/_next/mcp`: `get_compilation_issues`, `compile_route`, `get_errors`) lets you inspect compilation issues without running a full build.
- Official multi-step skills exist (install only when requested; may be recommended): `next-dev-loop`, `next-bundle-optimizer`, `next-cache-components-adoption`, `next-cache-components-optimizer`, `next-partial-prefetching-adoption`, `next-partial-prefetching-optimizer` (`npx skills add vercel/next.js --skill <name>`). Upgrades: `npx next@canary upgrade --agent=latest`.
- Do not manually delete the Next-managed block in `AGENTS.md` (`<!-- BEGIN:nextjs-agent-rules -->` to `END`—`next dev` rewrites it).
