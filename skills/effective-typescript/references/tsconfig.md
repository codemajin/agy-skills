# Chapter 2: tsconfig (Items 6–12)

## Contents
- Recommended Flags
- Item 6: Keep `strict` enabled
- Item 7: Enable `noUncheckedIndexedAccess`
- Item 8: Separate type and value imports with `verbatimModuleSyntax`
- Item 9: Choose `module` from the runtime environment
- Item 10: Specify `types`, `rootDir`, and `lib` explicitly
- Item 11: Enable extra strict flags on new projects; adopt incrementally on existing ones
- Item 12: Replace removed options (mapping table)
- References

## Recommended Flags

| Flag | Recommendation | Rationale |
|---|---|---|
| `strict` | `true` | Enables all 9 strict flags listed below. Default in TS 6.0+ |
| `noUncheckedIndexedAccess` | `true` | Adds `undefined` to `arr[i]` and `record[key]` |
| `verbatimModuleSyntax` | `true` | Enforces `import type` for type-only imports; matches transpilers and Node |
| `isolatedModules` | `true` | Disallows syntax that breaks single-file transpilation |
| `moduleDetection` | `"force"` | Treats every file as a module |
| `skipLibCheck` | `true` | Skips checking `.d.ts` files in `node_modules` (faster builds) |
| `noImplicitOverride` | `true` | Requires `override` on overridden methods |
| `exactOptionalPropertyTypes` | `true` for new projects | Disallows assigning `undefined` to `?:` properties (Item 11) |
| `erasableSyntaxOnly` | `true` for Node direct execution / type stripping | Disallows `enum`, parameter properties, etc. (Item 51) |
| `noUncheckedSideEffectImports` | `true` | Catches unresolved side-effect imports. Default in TS 6.0+ |
| `noFallthroughCasesInSwitch` | Optional | Catches fallthrough in `switch` statements |

Flags enabled by `strict`: `alwaysStrict`, `strictNullChecks`, `strictBindCallApply`, `strictBuiltinIteratorReturn`, `strictFunctionTypes`, `strictPropertyInitialization`, `noImplicitAny`, `noImplicitThis`, `useUnknownInCatchVariables`.

## Item 6: Keep `strict` enabled (Effective TS Items 2, 83)

**Don't**: Set `"strict": false` or `"strictNullChecks": false` just to reduce error counts.
**Do**: If an existing project cannot enable everything at once, keep `"strict": true` and temporarily set only the noisiest individual flags to `false` with a TODO and cleanup plan. During JS-to-TS migration, see Item 59.
**Rationale**: Without `strictNullChecks`, `null` and `undefined` are assignable to every type, so types prevent almost no runtime errors.

## Item 7: Enable `noUncheckedIndexedAccess` (Effective TS Item 48)

```ts
const first = items[0];          // T | undefined
if (first) use(first);
const v = map.get(key) ?? fallback;   // Map already returns T | undefined
for (const item of items) use(item);  // for-of and array methods are unaffected
```
**Rationale**: Indexed access is one of TypeScript's classic soundness holes. If retrofitting produces many errors, adopt it incrementally (Item 11).

## Item 8: Separate type and value imports with `verbatimModuleSyntax`

```ts
import type { User } from "./user.ts";
import { createUser, type CreateUserInput } from "./user.ts";
```
**Rationale**: Makes it explicit which imports survive at runtime, matching type stripping, esbuild, and SWC. Note that in CommonJS-emitting projects this prevents writing ESM syntax (either migrate to ESM or defer this flag and document why).

## Item 9: Choose `module` from the runtime environment

Each `tsconfig` should describe a single runtime environment. If environments are mixed, split into multiple configs (`tsconfig.app.json`, `tsconfig.node.json`, etc.).

| Environment | Template | `module` | `moduleResolution` | Notes |
|---|---|---|---|---|
| Bundled app (Vite, webpack, Next, etc.) | `assets/tsconfig/app-bundler.json` | `esnext` or `preserve` | `bundler` (implied by `preserve`) | `noEmit`. Official guidance advises against relying on `"type": "module"` or `.mts` for new bundler apps, but do not remove an existing `"type": "module"` (e.g., Vite templates) since config files depend on it. Use `react-jsx` for React, `preserve` for Vue |
| Node.js app (`tsc` emit / Node direct execution) | `assets/tsconfig/node-app.json` | `nodenext` | implied | Relative imports require file extensions. `"type": "module"` in `package.json` is required for ESM (otherwise `.ts` is treated as CJS and `verbatimModuleSyntax` fails with TS1287 / TS1295) |
| Executed with `tsx` | Same as bundler | | | |
| npm library (unbundled) | `assets/tsconfig/library.json` | `nodenext` (or pinned `node18`/`node20`) | implied | Never use `bundler` resolution (it allows imports Node cannot resolve) |
| npm library (bundled) | — | `esnext` | `bundler` | Must also bundle `.d.ts` files; otherwise use `nodenext` |

Set `target` to the ES version supported by your runtime for apps, or the minimum supported runtime for libraries (`target` also determines the default `lib`).

## Item 10: Specify `types`, `rootDir`, and `lib` explicitly (Effective TS Item 76)

```jsonc
{
  "compilerOptions": {
    "types": ["node"],          // Defaults to [] in TS 6.0+. Add test runner globals if needed (["node", "vitest/globals"])
    "rootDir": "./src",         // Defaults to the tsconfig directory in TS 6.0+
    "outDir": "./dist",
    "lib": ["es2024", "dom"]    // Browser. Omit DOM for Node-only code (otherwise nonexistent globalThis.document type-checks)
                                // In TS 6.0+, dom.iterable and dom.asynciterable are merged into dom (old names remain as empty stubs)
  }
}
```
**Rationale**: Allowing globals that do not exist at runtime (`document` in Node, `process` in browsers) defers bugs to runtime. Narrowing `types` also speeds up builds. In shared base configs, use `${configDir}` (TS 5.5+) for relative paths.

## Item 11: Enable extra strict flags on new projects; adopt incrementally on existing ones

Enable `exactOptionalPropertyTypes`, `noUncheckedIndexedAccess`, `noImplicitOverride`, and `noPropertyAccessFromIndexSignature` from the start in new projects. In existing projects:
1. Enable the flag and count errors (`npx tsc --noEmit | grep -c "error TS"`).
2. If there are zero or only a few errors, enable and fix them now. If there are many, adopt per-directory via `tsconfig` project references, or defer and record the reason. Do not add suppression comments in bulk.

Fixing `exactOptionalPropertyTypes`: if you do not want to distinguish "absent" from `undefined`, write `prop?: T | undefined`.

## Item 12: Replace removed options (deprecated in 6.0 -> removed in 7.0)

| Old setting | Replacement |
|---|---|
| `"target": "es5"`, `downlevelIteration` | `es2015` or higher. Use a bundler if ES5 output is required |
| `"moduleResolution": "node"` / `"node10"` / `"classic"` | `nodenext` for Node; `bundler` for bundlers and Bun |
| `"module": "amd" / "umd" / "systemjs" / "none"` | `esnext` / `nodenext` / `preserve` + bundler |
| `baseUrl` | Move the prefix into `paths`: `"paths": { "@app/*": ["./src/app/*"] }`. Without `baseUrl`, `paths` entries must start with `./` (leaving `src/*` triggers TS5090). For Node direct execution, use `package.json` `imports` (`#app/*`; `#/` is also supported from TS 6.0) |
| `esModuleInterop: false`, `allowSyntheticDefaultImports: false` | Remove (always behaves as `true`). Review `import * as x` and default imports |
| `alwaysStrict: false` | Remove |
| `outFile` | Use a bundler |
| `module Foo { }` (legacy namespace syntax) | `namespace Foo { }`, or preferably ES modules |
| `import x from "./a.json" assert { type: "json" }` | `with { type: "json" }` |
| `tsc file.ts` when a `tsconfig.json` exists | `tsc --ignoreConfig file.ts`, or list in `tsconfig` `files` |
| `ignoreDeprecations: "6.0"` in TS 6.0 | Stopgap only; does not work in 7.0—complete the replacements above |

## References
- https://www.typescriptlang.org/tsconfig/
- https://www.typescriptlang.org/docs/handbook/modules/guides/choosing-compiler-options.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-6-0.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-9.html (`tsc --init` defaults)
- https://www.totaltypescript.com/tsconfig-cheat-sheet
