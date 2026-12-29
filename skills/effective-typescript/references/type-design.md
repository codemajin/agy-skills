# Chapter 4: Type Design (Items 23–32)

## Contents
- Item 23: Represent only valid states
- Item 24: Prefer precise types over `string`
- Item 25: Prefer literal unions and `as const` over `enum`
- Item 26: Push `null` to the perimeter
- Item 27: Use distinct types for special values
- Item 28: Minimize optional properties
- Item 29: Be liberal in what you accept and strict in what you return
- Item 30: Avoid adjacent parameters of the same type
- Item 31: Use branded types only where mix-ups happen
- Item 32: Prefer precise types over index signatures
- References

## Item 23: Represent only valid states (Effective TS Items 29, 34)

**Don't**: Model correlated properties as independent optional fields or boolean flags.
```ts
type Req = { isLoading: boolean; error?: string; data?: Item[] };  // allows isLoading=true AND error present
```
**Do**: Use a discriminated union.
```ts
type Req =
  | { state: "idle" }
  | { state: "loading" }
  | { state: "error"; error: string }
  | { state: "success"; data: Item[] };
```
**Rationale**: Making invalid states unrepresentable makes each branch's required fields non-optional, eliminating `!` and redundant existence checks. Adding new variants is caught by exhaustiveness checking (Item 21).

## Item 24: Prefer precise types over `string` (Effective TS Items 35, 41)

```ts
type Currency = "JPY" | "USD" | "EUR";
type IsoDate = `${number}-${number}-${number}`;   // shape hint only; does not validate values (Item 46)
function pluck<T, K extends keyof T>(xs: readonly T[], key: K): T[K][] { return xs.map((x) => x[key]); }
```
- Use literal unions for finite sets of values, `keyof T` for property names, and domain-specific names (`OrderStatus` rather than `status: string`).

## Item 25: Prefer literal unions and `as const` over `enum` (Effective TS Item 72)

```ts
// When a runtime list of values is not needed: literal union
type Status = "draft" | "paid" | "shipped";

// When a runtime list of values is also needed: derive the type from an `as const` object
export const Status = { Draft: "draft", Paid: "paid", Shipped: "shipped" } as const;
export type Status = (typeof Status)[keyof typeof Status];   // "draft" | "paid" | "shipped"
const all = Object.values(Status);                            // runtime list
```
**Rationale**: `enum` is non-erasable syntax and fails under Node.js type stripping and `erasableSyntaxOnly`. Numeric enums accept arbitrary numbers, and `const enum` conflicts with `isolatedModules` and can inline stale values across mismatched dependency versions (official Handbook).
**Existing enums**: If part of a public API or persisted values (DB, JSON), report replacement as "Needs decision" (unless running directly on Node type stripping where it crashes at startup, which is Critical and must be fixed). Migrating to an `as const` object with the same values preserves value usage like `Status.Paid`. What you lose:
- Reverse mapping on numeric enums (`Status[1] === "Paid"`): build a separate lookup table if needed.
- Using enum members as types (`let s: Status.Paid`): rewrite as `typeof Status.Paid`.
- Assigning arbitrary numbers to a numeric enum (a hole worth closing).
- Changing an exported `interface` into a discriminated union breaks downstream `extends`—see "Strategies for fixing public APIs" in `review-checklist.md`.

## Item 26: Push `null` to the perimeter (Effective TS Items 32, 33)

```ts
// Don't: a pair where only one side can be null
let min: number | null = null, max: number | null = null;
// Do: make the entire result nullable
function extent(xs: readonly number[]): [min: number, max: number] | null { /* ... */ }
```
- Avoid hiding `null` inside type aliases (do not overuse `type MaybeUser = User | null`). Writing `User | null` at use sites keeps nullability visible.

## Item 27: Use distinct types for special values (Effective TS Item 36)

```ts
// Don't: return -1 or "" for "not found"
function findIndexOf(xs: readonly string[], x: string): number | null { /* ... */ }
```
- Sentinel values like `-1`, `""`, or `0` are indistinguishable from normal values at the type level and are not caught even with `noUncheckedIndexedAccess`.

## Item 28: Minimize optional properties (Effective TS Item 37)

- Optional properties multiply combinations and invite missed defaults.
- Keep external input types (option bags) optional, and convert them at the boundary into an **internal resolved type where all fields are required**.
```ts
type Options = { retries?: number; timeoutMs?: number };
type ResolvedOptions = Required<Options>;
function resolve(o: Options): ResolvedOptions { return { retries: o.retries ?? 3, timeoutMs: o.timeoutMs ?? 5000 }; }
```

## Item 29: Be liberal in what you accept and strict in what you return (Effective TS Item 30)

- Parameters: accept `readonly T[]`, `Iterable<T>`, or only the properties actually needed.
- Return types: return concrete, specific types. Wide unions and heavily optional return types push complexity onto every caller.

## Item 30: Avoid adjacent parameters of the same type (Effective TS Item 38)

```ts
// Don't: drawRect(x, y, w, h) — the type checker cannot catch swapped arguments
function drawRect(r: { x: number; y: number; width: number; height: number }) {}
```

## Item 31: Use branded types only where mix-ups happen (Effective TS Item 64)

```ts
declare const brand: unique symbol;
type Brand<T, B extends string> = T & { readonly [brand]: B };
export type UserId = Brand<string, "UserId">;
export type OrderId = Brand<string, "OrderId">;

export function parseUserId(s: string): UserId {
  if (!/^u_[a-z0-9]+$/.test(s)) throw new Error("invalid user id");
  return s as UserId;   // keep `as` inside the validation function (Item 35)
}
```
- Use when multiple IDs share a primitive type and swapping them causes real bugs, when distinguishing validated values (`Email`, `NonEmptyString`), or for units (`Meters` vs `Feet`).
- Do not brand every `string` (YAGNI). Zod 4 and similar libraries support `.brand()` to validate and brand in one step.

## Item 32: Prefer precise types over index signatures (Effective TS Items 16, 17, 61)

| Situation | Type to use |
|---|---|
| Known, finite keys | `Record<Key, V>` (where `Key` is a literal union) or explicit properties |
| Keys added/removed dynamically at runtime | `Map<K, V>` |
| Truly arbitrary keys | `Record<string, V>` (lookup yields `V \| undefined` under `noUncheckedIndexedAccess`) |
| Array-like structures | Arrays, tuples, or `ArrayLike<T>` instead of numeric index signatures |

## References
- https://www.typescriptlang.org/docs/handbook/enums.html (Objects vs Enums, `const enum` pitfalls)
- https://www.typescriptlang.org/docs/handbook/2/narrowing.html (discriminated unions)
- https://effectivetypescript.com/ (Item 36 article, etc.)
- Original book item list: https://github.com/danvk/effective-typescript
