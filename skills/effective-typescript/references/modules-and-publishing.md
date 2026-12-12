# Chapter 8: Modules and Publishing (Items 51–56)

## Contents
- Item 51: Write only erasable syntax (`erasableSyntaxOnly`)
- Item 52: Follow Node direct-execution rules
- Item 53: Export public API types and write TSDoc
- Item 54: Configure `exports` properly and verify with `publint` and `attw`
- Item 55: Put `typescript` and `@types` in the right dependency section
- Item 56: Use `isolatedDeclarations` only when needed
- References

## Item 51: Write only erasable syntax (Effective TS Item 72)

Write only syntax that becomes valid JavaScript when type annotations are erased. `"erasableSyntaxOnly": true` (TS 5.8+) rejects the following:

| Avoid | Use instead |
|---|---|
| `enum` / `const enum` | Literal unions / `as const` objects (Item 25) |
| Value-emitting `namespace` / `module` | ES modules (separate files). Type-only namespaces are allowed |
| Parameter properties `constructor(private x: T)` | Explicit field declarations + assignments; consider `#x` (JS private fields) |
| `import x = require("x")`, `export =`, `import a = ns.b` | Standard `import` / `export`; use `createRequire` for CJS interop |
| Experimental decorators (`experimentalDecorators`) | Only when required by a framework (e.g., Angular); otherwise standard decorators (TS 5.0+, though unsupported by Node type stripping) |

**Rationale**: Erasable syntax is compatible with Node.js type stripping, single-file transpilers (esbuild/SWC), and future JS type-annotation proposals, ensuring emitted JS matches what you wrote. When migrating existing code, keep public APIs unchanged; flag breaking replacements as "Needs decision".
- TypeScript's `private` modifier is compile-time only and visible at runtime. Use `#field` for true runtime privacy.

## Item 52: Follow Node direct-execution rules

Node.js runs `.ts` files by default starting in v22.18 / v23.6, and the feature became stable in v24.12 / v25.2. It replaces types with whitespace—it does not type-check and does not read `tsconfig.json` (`--experimental-transform-types` was removed in v26).

```jsonc
// tsconfig.json (assets/tsconfig/node-app.json)
{
  "compilerOptions": {
    "module": "nodenext",
    "target": "esnext",
    "noEmit": true,                           // for direct execution only; remove and set outDir if emitting with tsc
    "allowImportingTsExtensions": true,       // with noEmit; use rewriteRelativeImportExtensions if emitting
    "erasableSyntaxOnly": true,
    "verbatimModuleSyntax": true
  }
}
```
Rules:
- Set `"type": "module"` in `package.json` (otherwise `.ts` files are treated as CommonJS).
- Include file extensions on relative imports: `import { f } from "./f.ts"`.
- Use `import type` for type-only imports (otherwise Node tries to import a nonexistent runtime binding and fails).
- `tsconfig` `paths` do not work at runtime -> use `package.json` `"imports": { "#app/*": "./src/*" }`.
- `.tsx`, `.ts` inside `node_modules`, and decorators are not supported; use tools like `tsx` if you need them.
- Run `tsc --noEmit` separately for type checking (Item 4).

## Item 53: Export public API types and write TSDoc (Effective TS Items 31, 67, 68)

```ts
/**
 * Calculates the total price of an order.
 * @param items - Line items; returns 0 if empty.
 * @returns Tax-inclusive total in JPY.
 */
export function total(items: readonly LineItem[]): number { /* ... */ }
export type { LineItem };   // export every type referenced in public signatures
```
- Export all parameter and return types so consumers do not have to extract them via `Parameters<typeof f>[0]`.
- Do not repeat types in comments (`@param {string}` is redundant in `.ts`). Document semantics that types cannot express (units, bounds, side effects).
- Use `interface` for shapes intended for consumer extension so they support module augmentation (`declare module "lib" { interface Config { ... } }`; Effective TS Item 71).

## Item 54: Configure `exports` properly and verify with `publint` and `attw`

```jsonc
// package.json (ESM-only library)
{
  "name": "my-lib",
  "type": "module",
  "exports": {
    ".": { "types": "./dist/index.d.ts", "default": "./dist/index.js" },
    "./package.json": "./package.json"
  },
  "files": ["dist"],
  "sideEffects": false
}
```
- Condition order matters: always place `"types"` first in every export condition block.
- Use `nodenext` in a library `tsconfig` (`assets/tsconfig/library.json`). `bundler` resolution permits extensionless imports that fail in Node.
- With Node 22+ and TS 5.8+ `nodenext`, CommonJS can `require()` ESM modules (provided there is no top-level `await`), so ESM-only publishing is increasingly sufficient. Dual-format publishing (ESM + CJS) cannot be fully type-checked in a single compilation—test each output format separately.
- Pre-publish verification:
```bash
npm run build && npx publint && npx @arethetypeswrong/cli --pack .
```
- Run `npm publish` only when explicitly instructed by the user.

## Item 55: Put `typescript` and `@types` in the right dependency section (Effective TS Items 65, 66)

- Keep `typescript` and build/test-only `@types/*` packages in `devDependencies`.
- If a library's published `.d.ts` files reference types from `@types/x`, put `@types/x` in `dependencies` (or `peerDependencies`) so consumers can resolve them.
- Three versions interact in type declarations: the library itself, the `@types` package, and TypeScript. Match `@types/x`'s major/minor version to the library's version.
- To avoid extra dependencies or pulling in a huge type package for a tiny surface area, consider mirroring just the shapes you need (Effective TS Item 70).

## Item 56: Use `isolatedDeclarations` only when needed

- `isolatedDeclarations` (TS 5.5+, requires `declaration` or `composite`) requires explicit type annotations on exports so `.d.ts` files can be generated without running the full type checker (enabling fast external `.d.ts` generators and parallel monorepo builds).
- Not recommended by default (official guidance marks it situational). Use it for libraries and large monorepos that benefit from parallel declaration emit; skip it for typical applications.

## References
- https://nodejs.org/api/typescript.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-8.html (`erasableSyntaxOnly`, `require(esm)`)
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-5.html (`isolatedDeclarations`)
- https://www.typescriptlang.org/docs/handbook/modules/guides/choosing-compiler-options.html (library settings, `attw`)
- https://effectivetypescript.com/2025/12/19/ts-2025/ (type stripping and Item 72)
