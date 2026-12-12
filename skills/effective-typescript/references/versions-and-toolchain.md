# Chapter 1: Versions and Toolchain (Items 1–5)

## Contents
- Version Quick Reference
- Item 1: Check versions and tools first
- Item 2: Separate TS 7 `tsc` from TS API-dependent tools
- Item 3: Upgrade from 5.x via 6.0
- Item 4: Separate type checking from execution and transpilation
- Item 5: Label Beta features with their version
- References

## Version Quick Reference (as of 2026-11-10)

| Version | Released | Highlights |
|---|---|---|
| 5.9 | 2025 | `import defer`, `--module node20`, minimal `tsc --init` |
| 6.0 | 2026-03-23 | Final JS-based release. `strict`, `module: esnext`, `types: []`, etc. become defaults. Many options deprecated (removed in 7.0) |
| 7.0 | 2026-07-08 | Go native. `tsc` in the `typescript` package is 7.0 directly. 8–12x faster full builds. **No programmatic API** |
| 7.1 | Beta (2026-10-20) | New API (Beta), content mappers (for Vue/Svelte/Astro), `import source`, `es2026` lib |

## Item 1: Check versions and tools first (Effective TS Item 2)

**Summary**: Before making recommendations, check the TypeScript version and whether any tools depend on the programmatic TypeScript API.

```bash
npx tsc -v
npm ls typescript @typescript/typescript6 typescript-eslint @typescript-eslint/parser vue-tsc @vue/language-core svelte-check @astrojs/check ts-jest ts-morph 2>/dev/null
cat tsconfig.json   # also inspect extended configs
```

**Rationale**: Defaults changed in 6.0 and 7.0 (`strict` defaults to `true`, `types` defaults to `[]`, `rootDir` defaults to the `tsconfig` directory), so the same `tsconfig` behaves differently across versions. Because 7.0 has no programmatic API, tools that call the compiler API cannot run on 7.0.

## Item 2: Separate TS 7 `tsc` from TS API-dependent tools

**Summary**: Use 7.0's `tsc` for type checking and builds, and expose `@typescript/typescript6` via an npm alias to tools that require the TS API.

Tools that do not work on TS 7.0 / must stay on 6.0 (as of 2026-11):
- `typescript-eslint` (supported range `>=4.8.4 <6.1.0`; maintainers state TS 7 support must wait for the TS 7 API)
- Language server plugins for Vue (`vue-tsc` / Volar), Svelte, Astro, and MDX
- Angular template type checking in editors (CLI checking works on 7.0)
- `ts-jest`, `ts-morph`, webpack loaders, and other tools calling the compiler API

**Do** (recommended by the official TypeScript blog; adjust alias names to project conventions):
```jsonc
// package.json
{
  "devDependencies": {
    "typescript": "npm:@typescript/typescript6@^6.0.2",   // "typescript" imported by API-dependent tools resolves to 6.0
    "@typescript/native": "npm:typescript@^7.0.2"         // 7.0 for type checking
  },
  "scripts": {
    "typecheck": "tsc --noEmit",   // tsc is 7.0 (from @typescript/native); tsc6 is provided by 6.0
    "lint": "eslint ."
  }
}
```
- `@typescript/typescript6` provides the `tsc6` binary and the 6.0 API. Verified on 2026-11-10 that the setup above resolves `tsc` to 7.0.2 and both `tsc6` and `require("typescript")` to 6.0.3. Always verify `npx tsc -v` (should be 7.0) and `npx tsc6 -v` (should be 6.0) after setup; if they differ, specify the binary path explicitly in `scripts`.
- If no API-dependent tools are used, no alias is needed (`npm i -D typescript@^7` alone suffices).

**For Vue (`vue-tsc`)**: TS 7's `tsc` cannot parse `.vue` files, so `vue-tsc` (TS 6.0 API) remains the primary type checker for projects with `.vue` files. Use TS 7's `tsc` for fast `.ts`-only checking, and add a module shim (`src/env.d.ts`: `declare module "*.vue" { import type { DefineComponent } from "vue"; const c: DefineComponent; export default c; }`) so `.vue` imports resolve. Verified on 2026-11-10 that with the alias setup above, `vue-tsc` 3.x runs as `Version 6.0.3` and catches type errors inside `.vue` files, while TS 7 `tsc` without a shim fails with `TS2307 Cannot find module './App.vue'`.
```jsonc
{ "scripts": { "typecheck": "vue-tsc --noEmit", "typecheck:ts": "tsc --noEmit", "build": "vue-tsc --noEmit && vite build" } }
```
The same applies to Svelte (`svelte-check`) and Astro (`astro check`). This may change once 7.1's content mappers stabilize—check the version first (Item 5).
- If you prioritize speed and want linting on 7.0 too, consider `oxlint` + `tsgolint` (Item 57).

## Item 3: Upgrade from 5.x via 6.0

**Summary**: Upgrade in two steps—5.x -> 6.0 -> 7.0—making sure type checking passes at each stage.

Steps:
1. Upgrade to 6.0 (without aliases at this step: `npm i -D typescript@~6.0.3`; also update `vue-tsc` and `typescript-eslint` to 6.0-compatible versions). Deprecations in 6.0 are **errors**, not warnings (e.g., `TS5101 Option 'baseUrl' is deprecated`, `TS5107 Option 'moduleResolution=node10' is deprecated`). Resolve them using the "Removed options mapping" in `tsconfig.md` (`ignoreDeprecations: "6.0"` silences them temporarily, but does not work in 7.0). In 7.0, the same options fail with `TS5108` / `TS5102` ("has been removed").
2. Make changed defaults explicit: `"types": ["node", ...]`, `"rootDir": "./src"` (when `tsconfig` and source live in different directories), and explicit `strict`.
3. Temporarily enable `"stableTypeOrdering": true` and get a clean 6.0 pass (this matches 7.0's type ordering to isolate differences; it is up to 25% slower, so remove it after verifying).
4. Upgrade to 7.0. Officially, if 6.0 passes cleanly without `ignoreDeprecations` and with `stableTypeOrdering`, 7.0 produces the same results.
5. If API-dependent tools are present, switch to the alias setup from Item 2 (`typescript` on 6.0, `@typescript/native` on 7.0). Verify with `npx tsc -v`, `npx tsc6 -v`, and `node -p 'require("typescript").version'`.
6. Tune `--checkers`, `--builders`, or `--singleThreaded` based on CI timings (reduce parallelism on memory-constrained CI runners).

Additional 7.0 differences: template literal inference operates on code points, and JS (JSDoc) parsing matches `.ts` (Closure-style function types and `@enum` are no longer supported).

Additional 5.9 differences: `ArrayBuffer` is no longer a supertype of `Buffer` and similar views—update `@types/node`, use `Uint8Array<ArrayBuffer>`, or pass `data.buffer`.

## Item 4: Separate type checking from execution and transpilation (Effective TS Items 3, 72)

**Summary**: esbuild, SWC, Vite, `tsx`, and Node.js type stripping only strip types—they do not type-check. Always run `tsc --noEmit` (or `tsc -b`) separately in CI.

```jsonc
{ "scripts": { "dev": "node src/main.ts", "typecheck": "tsc --noEmit", "test": "vitest run" } }
```
- "It ran" is not proof that "the types are valid". Always distinguish the two in reports.

## Item 5: Label Beta features with their version

**Summary**: Whenever using 7.1 Beta features (import attributes in ambient modules, `import source`, content mappers, the new API) or proposal-stage APIs in `esnext` lib (`Promise.allKeyed`, `Iterator.zip`, etc.), state the required version explicitly and provide a stable-version alternative.
- 7.1 tightens distributive conditional types and updates DOM types. Check type-checking diffs carefully when upgrading.

## References
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-1-beta/
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-9.html
- https://typescript-eslint.io/users/dependency-versions / https://github.com/typescript-eslint/typescript-eslint/issues/12518
