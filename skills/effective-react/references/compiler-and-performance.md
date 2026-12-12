# Chapter 5: React Compiler and Performance (Items 31–35)

## Table of Contents
- Item 31: Rely on the compiler for new code; don't bulk-delete existing memoization
- Item 32: Adopt the compiler incrementally and pass lint first
- Item 33: Measure before optimizing
- Item 34: Lighten heavy updates with Transitions and splitting
- Item 35: Reduce bundle size with lazy loading

Sources: https://react.dev/learn/react-compiler/introduction, https://react.dev/learn/react-compiler/installation, https://react.dev/learn/react-compiler/incremental-adoption, https://nextjs.org/blog/next-16, https://nextjs.org/blog/next-16-4

## Item 31: Rely on the compiler for new code; don't bulk-delete existing memoization
- When React Compiler is enabled, don't add `useMemo`, `useCallback`, or `memo` to new code. Only use them when you need precise control (e.g., memoized values used as Effect dependencies, or third-party libraries requiring referential equality).
- Keep existing memoization. Removing it can alter compilation output; official guidance is to keep it or remove only after thorough testing.
- If asked to "delete all `useMemo` calls," do not bulk-delete. If the compiler is enabled, propose removing them only in well-tested areas and flag for a decision. If there are no tests, leave them in place and propose writing component tests first and removing one file at a time (existing memoization coexists harmlessly with the compiler).
- In projects without the compiler, add `useMemo` / `memo` only where profiling proves it is needed (Item 33).

## Item 32: Adopt the compiler incrementally and pass lint first
1. Enable `eslint-plugin-react-hooks` `recommended` and fix compiler-derived rule violations (`purity`, `immutability`, `refs`, `set-state-in-render`, etc.). The compiler skips components with violations.
2. Installation:
   - Next 16: `npm i -D babel-plugin-react-compiler` and `reactCompiler: true` (off by default; uses Babel so builds are slower; Next 16.3+ offers experimental Rust compiler via `experimental.turbopackRustReactCompiler`).
   - Vite (`plugin-react` 6+):
     ```ts
     import react, { reactCompilerPreset } from '@vitejs/plugin-react'
     import babel from '@rolldown/plugin-babel'
     export default defineConfig({ plugins: [react(), babel({ presets: [reactCompilerPreset()] })] })
     ```
     On `plugin-react` 5 or earlier: `react({ babel: { plugins: ['babel-plugin-react-compiler'] } })`.
   - Babel: place first in `plugins`.
3. To scope adoption incrementally: Babel `overrides` by directory, `compilationMode: 'annotation'` with `"use memo"`, or gating via feature flag.
4. Opt out broken components temporarily with `"use no memo"`, fix the root cause, and re-enable.
5. Verify via the "Memo ✨" badge in React DevTools and `react/compiler-runtime` in build output.
Default target is React 19; React 17/18 requires setting `target` (see official `reference/react-compiler/target`). Enabling the compiler is a decision needed (impact on build time and lint violation count).

## Item 33: Measure before optimizing
- Use React DevTools Profiler, Chrome Performance panel's React Performance Tracks (React 19.2+), Lighthouse, and field data (Core Web Vitals).
- Next 16 removed per-route size / First Load JS from build output. Inspect bundles with Turbopack Bundle Analyzer (enhanced in 16.4) or `@next/bundle-analyzer`.
- Never add `memo` or `useCallback` without measuring first.

## Item 34: Lighten heavy updates with Transitions and splitting
- Use `useDeferredValue` for heavy renders driven by input, and `startTransition` for view transitions (Item 27).
- Consider virtualization (e.g., `react-window`) for long lists, after measuring.
- Colocate state near where it is used to minimize unrelated re-renders (avoid over-lifting). Passing subtrees via `children` avoids recreating children when the parent re-renders.

## Item 35: Reduce bundle size with lazy loading
- Use `React.lazy(() => import('./Chart'))` + `<Suspense>`. In Next.js Client Components, `next/dynamic` also works (`ssr: false` is only allowed inside Client Components).
- In Next.js, keeping components as Server Components yields the largest bundle reduction (Items 36–37).
- Dynamically `import()` heavy libraries inside event handlers (e.g., on click).
