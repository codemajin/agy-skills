# Chapter 5: `any` and Soundness (Items 33–39)

## Contents
- Item 33: Use `unknown` for unknown values
- Item 34: Keep `any` as narrow as possible
- Item 35: Encapsulate unsafe `as` inside typed functions
- Item 36: Prefer explained `@ts-expect-error` over `@ts-ignore`
- Item 37: Avoid non-null assertions
- Item 38: Know the soundness holes
- Item 39: Track type coverage
- When asked to silence a large number of type errors
- References

## Item 33: Use `unknown` for unknown values (Effective TS Item 46)

```ts
function parseJson(text: string): unknown { return JSON.parse(text); }  // never return `any`
const data = parseJson(body);
// data.foo; // Error: cannot use until narrowed -> validate with a schema (Item 46)
```
- `any` disables checking and spreads virally. `unknown` forces callers to narrow before use.
- Immediately treat results of `JSON.parse`, `response.json()`, and `localStorage.getItem` as `unknown`.

## Item 34: Keep `any` as narrow as possible (Effective TS Items 5, 43, 44)

```ts
// Don't: type an entire function or variable as `any`
function f(x: any) { /* ... */ }
// Do: confine to a single expression and use a more specific form
const legacy = (window as unknown as { legacyApi?: LegacyApi }).legacyApi;
function logAll(xs: readonly unknown[]) {}   // unknown[] over any[]
type AnyFn = (...args: never[]) => unknown;  // "some function"
```
- When `any` is unavoidable, confine it to a single expression and comment why. Never write a function that returns `any` (it infects every caller).

## Item 35: Encapsulate unsafe `as` inside typed functions (Effective TS Item 45)

```ts
// Expose a sound signature; keep the `as` inside the implementation
export function cacheGet<T>(key: CacheKey<T>): T | undefined {
  return store.get(key.name) as T | undefined;   // CacheKey<T>'s design guarantees the value matches T
}
```
- `as` is acceptable only when the function's implementation upholds an invariant the type system cannot express; document that invariant in a comment.
- Double assertions (`x as unknown as T`) almost always signal a design problem—first check whether boundary validation (Item 46) can replace them.

## Item 36: Prefer explained `@ts-expect-error` over `@ts-ignore`

```ts
// @ts-expect-error -- lib types are missing the v3 2nd argument (upstream issue #123); remove after upgrading types
legacy.init(config, extra);
```
- `@ts-expect-error` becomes an error itself once the underlying issue disappears, preventing stale suppressions from lingering.
- `typescript-eslint`'s `ban-ts-comment` (included in `recommended`) bans `@ts-ignore` and `@ts-nocheck` by default and allows `@ts-expect-error` only with a description (3+ chars by default, 10+ in `strict`).
- Never use file-wide `// @ts-nocheck` except on JS files being migrated incrementally (Item 59).

## Item 37: Avoid non-null assertions

```ts
// Don't
const el = document.querySelector("#app")!;
// Do: fail explicitly
const el = document.querySelector("#app");
if (!el) throw new Error("#app not found");
```
- `!` is an unchecked promise that a value is never null/undefined. Check first whether a discriminated union (Item 23) or early return eliminates it.
- In test code or framework-guaranteed initialization sites (e.g., Angular `@ViewChild`), follow existing project conventions.

## Item 38: Know the soundness holes (Effective TS Item 48)

Common places where code type-checks yet fails at runtime:
| Hole | Example | Mitigation |
|---|---|---|
| Indexed access | `arr[10]` typed as `T` | `noUncheckedIndexedAccess` (Item 7) |
| `as` / `!` / custom type predicates | Unchecked promises | Items 20, 35, 37 |
| Array/object covariance | `const a: Animal[] = dogs; a.push(cat)` | Accept `readonly` parameters (Item 17) |
| Method-syntax parameter bivariance | `{ m(x: Dog): void }` accepts non-`(x: Animal)` | Use property syntax for callbacks: `m: (x: Dog) => void` |
| Narrowing not invalidated by calls | `if (obj.x) { mutate(obj); obj.x.foo }` | Extract to a local variable first |
| APIs returning `any` | `JSON.parse`, some `@types` | Convert immediately to `unknown` (Item 33) |

## Item 39: Track type coverage (Effective TS Item 49)

- Use `npx type-coverage --detail` to count identifiers typed as `any` and enforce a CI threshold to prevent regressions (only add this if within the requested scope).
- `typescript-eslint`'s `no-unsafe-*` rules (included in `recommendedTypeChecked`) catch `any` propagation.

## When asked to silence a large number of type errors

Never silence errors in bulk with `any`, `@ts-ignore`, or `@ts-nocheck`. Instead:
1. Group `npx tsc --noEmit` output by error code and file to categorize root causes (config issues, missing `@types`, null handling, real bugs).
2. Fix config and `@types` issues first (missing `types`, missing `lib`, etc.), which often clear large batches cleanly.
3. Fix real bugs or report them explicitly.
4. Only for items that cannot be fixed immediately, place line-level `@ts-expect-error` with explanations and report a full list (file, line, reason).
5. Under tight deadlines, report how far you got in this order and ask for decisions on the remainder.

Guidelines for judgment:
- "Cannot be fixed immediately" means the specification is undecided, the root cause lies in another team's types or generated code, or fixing it changes a public API. Simple fixes like adding an `undefined` check should just be fixed.
- Default when the spec is unclear: keep public types (parameters/return types) unchanged, fail with an explicit exception or error value, and record the chosen default under "Needs decision". Replacing a lie in the types (e.g., promising `T` while actually returning `undefined` or crashing with `TypeError`) with an explicit error is a valid bug fix—list it under "Behavioral changes".
- Do not throw for missing environment variables or config at the top level of a module imported by others; validate inside the function that uses the value or at the application entrypoint and pass it in (`runtime-boundaries.md`, Item 50).
- Never disable already-enabled strict flags or `noUncheckedIndexedAccess` to clear errors—those errors are bug candidates found by the flag (incremental adoption in Item 11 only applies when introducing a flag that is not yet enabled).
- If unvalidated JSON or similar external data is found, add validation if within scope, or report it if out of scope.

## References
- https://typescript-eslint.io/rules/ban-ts-comment/
- https://typescript-eslint.io/users/configs
- Original book item list: https://github.com/danvk/effective-typescript
