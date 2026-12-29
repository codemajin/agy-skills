# Code Review Checklist

Work through this checklist from top to bottom, tagging every finding with `Item N` and a severity level.

## Severity Levels
- **Critical**: Crashes at runtime, corrupts data, or silently drops failures (treating unvalidated external input as validated, floating Promises swallowing rejections, `catch` swallowing everything)
- **High**: Types lie or type checking is bypassed (`as any`, double assertions, `@ts-ignore`, `strict` disabled, unsound custom type predicates, misuse of `!`, missing exhaustiveness)
- **Medium**: Type design flaws inviting future bugs (types allowing invalid states, overused `string`, `enum`, excessive optional properties, unnecessary type parameters)
- **Low**: Readability and style (redundant inferable annotations, duplicated types, missing TSDoc)

Adjust severity based on the runtime environment. In projects running `.ts` directly via Node type stripping, non-erasable syntax (`enum`, parameter properties, value-emitting `namespace`, `import =`) prevents startup and is **Critical**; in bundler-based projects it stays **Medium**.

## Strategies for Fixing Public APIs
When callers live in other repositories or teams, prefer backward-compatible approaches first.
| Desired change | Backward-compatible strategy | What breaks (list in report) |
|---|---|---|
| `interface` -> discriminated union | Add `prop?: undefined` to each variant for read-only callers; keep the old type name | `interface X extends Old`, object-literal construction |
| Numeric `enum` -> `as const` | Keep the exact numeric values (0, 1, ...) and export both value and type under the same name | Reverse lookup `E[1]`, using members as types `E.Paid` (change to `typeof E.Paid`), assigning arbitrary numbers |
| Sentinel value (`-1`) -> `null` | Change only the internal representation and convert at I/O boundaries | Callers comparing directly against `-1` |
| Sync function -> `async` | Add a new async function and keep the sync version | Return type, callers not using `await` |
| Return value -> `throw` on failure | Preserve existing return type (e.g., `T \| undefined`) or add a new function name | Callers not expecting exceptions |
| Fix a lying return type (typed `T` but returns `undefined`) | Changing to `T \| undefined` causes compile errors in callers (same runtime behavior), so mark "Needs decision". For an immediate safe path, add `findOrThrow()` and mark the old function `@deprecated` with a TSDoc warning | Call sites using the old return value |
| `void` return -> concrete return (e.g., success `boolean`) | Usually compatible (callers expecting `void` still compile) | Type inference where passed as `() => void` |

## 0. Prerequisites (`versions-and-toolchain.md`, `tsconfig.md`)
- [ ] Identified the TS version and runtime environment (Item 1)
- [ ] Ran `check_ts.py` and reviewed its output
- [ ] `strict` is enabled, no removed options remain, and `module` matches the runtime (Items 6, 9, 12)
- [ ] `tsc --noEmit` runs separately (not relying solely on a transpiler) (Item 4)

## 1. Runtime Boundaries (`runtime-boundaries.md`) — Check Critical First
- [ ] No `JSON.parse` / `res.json()` / env vars / storage values cast with `as T`; validated via schema or narrowing (Items 33, 46)
- [ ] `catch` variables are not typed `any`; unexpected errors are not swallowed (Item 47)
- [ ] No missing `await` or `forEach(async ...)` (Item 49)
- [ ] Resources needing cleanup are released via `using` or `try-finally` (Item 48)

## 2. Type-Safety Violations (`any-and-unsoundness.md`)
- [ ] Any `any` is confined to a single expression with a documented reason; no functions return `any` (Item 34)
- [ ] `as` is used only where invariants are guaranteed (e.g., inside validation helpers); no `as unknown as` (Item 35)
- [ ] No `@ts-ignore` / `@ts-nocheck`; every `@ts-expect-error` has an explanation (Item 36)
- [ ] `!` is used only where initialization is guaranteed (Item 37). Unsound `!` that can fail at runtime (e.g., `find()!`) is **High**; guaranteed-safe but redundant `!` is **Low** (`check_ts.py` `SRC050` reports all candidates as `low`)
- [ ] Indexed access results handle `undefined` (Items 7, 38)
- [ ] Custom type predicates match their claimed types accurately (Item 20)

## 3. Control Flow (`type-system-and-inference.md`)
- [ ] `switch` / `if` over unions enforces exhaustiveness with `never` (Item 21)
- [ ] No `Object.keys` assumptions that ignore structural typing (Item 14)
- [ ] Appropriate choice among annotations, `satisfies`, and `as` (Item 15)
- [ ] Function parameters and exported return types are annotated; local variables avoid redundant annotations (Item 16)

## 4. Type Design (`type-design.md`)
- [ ] Correlated boolean flags or optional properties modeled as discriminated unions (Items 23, 28)
- [ ] Finite string sets narrowed to literal unions (Item 24)
- [ ] No new `enum` declarations (Items 25, 51)
- [ ] Missing values not encoded as `-1` or `""` (Item 27)
- [ ] No 3+ adjacent parameters of the same type (Item 30)
- [ ] Branded types considered where ID mix-ups cause real bugs (Item 31)

## 5. Generics (`generics-and-type-level.md`)
- [ ] No type parameters used only once (e.g., `parse<T>(): T`) (Item 40)
- [ ] Overloads do not reject union arguments (Item 42)
- [ ] Reusable utilities have type tests (Item 44)

## 6. Modules & Publishing (`modules-and-publishing.md`)
- [ ] Type-only imports use `import type` (Items 8, 52)
- [ ] No value-emitting `namespace`, parameter properties, or `import =` (Item 51)
- [ ] Libraries: public types exported, `types` placed first in `exports`, verified with `publint` and `attw` (Items 53, 54)
- [ ] `@types` placed in the correct dependency section (Item 55)

## 7. Tooling (`tooling-and-migration.md`)
- [ ] Type-aware linting is configured (Item 57)

## Report Format
```markdown
## Assumptions
- TypeScript 7.0.2 / Node 24 / Vite (bundler) / typescript-eslint present (TS 6 alias)
## Findings
| # | Severity | Item | Location | Issue | Fix |
|---|---|---|---|---|---|
| 1 | Critical | 46 | src/api.ts:12 | Casting res.json() with `as Order` | Parse with the `Order` schema |
## Behavioral Changes / Needs Decision
## Verification
- check_ts.py: 3 findings >= medium -> 0 after fixes
- tsc --noEmit: 0 errors (or: Not run, reason)
```
