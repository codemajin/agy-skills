# Chapter 6: Generics and Type-Level Programming (Items 40–45)

## Contents
- Item 40: Add type parameters only when used at least twice
- Item 41: Control inference with `const` type parameters and `NoInfer`
- Item 42: Prefer conditional types over overloads and control distribution
- Item 43: Express string relationships with template literal types
- Item 44: Test your types
- Item 45: Prefer codegen over overly complex types
- References

## Item 40: Add type parameters only when used at least twice (Effective TS Items 50, 51)

```ts
// Don't: T appears only once (essentially a disguised `any` / false safety)
function parse<T>(json: string): T { return JSON.parse(json); }
function len<T extends { length: number }>(x: T): number { return x.length; }
// Do
function parse(json: string): unknown { return JSON.parse(json); }
function len(x: { length: number }): number { return x.length; }
function first<T>(xs: readonly T[]): T | undefined { return xs[0]; }   // T links parameter and return type
```
- Generics are functions from types to types. If a type parameter does not relate multiple positions (e.g., parameter to return type, or two parameters), remove it.

## Item 41: Control inference with `const` type parameters and `NoInfer`

```ts
// `const` type parameters (TS 5.0+): infer literal types without making callers write `as const`
function defineRoutes<const T extends readonly string[]>(paths: T): T { return paths; }
const r = defineRoutes(["/a", "/b"]);   // readonly ["/a", "/b"]

// `NoInfer` (TS 5.4+): exclude this position from type inference
function createLight<C extends string>(colors: C[], defaultColor?: NoInfer<C>) {}
createLight(["red", "green"], "blue");   // Error (without NoInfer, "blue" would be inferred into C)
```

## Item 42: Prefer conditional types over overloads and control distribution (Effective TS Items 52, 53)

```ts
// Use a conditional type when you want to handle union inputs
function double<T extends string | number>(x: T): T extends string ? string : number;
function double(x: string | number) { return typeof x === "string" ? x + x : x * 2; }
```
- Function overloads reject union arguments (`double(Math.random() ? "a" : 1)` fails). For simple cases, a single conditional type is friendlier to callers. Because the implementation body cannot be checked against the conditional type directly, keep the implementation signature broad.
- Conditional types distribute over unions. To prevent distribution, wrap both sides in tuples: `[T] extends [U]`.
```ts
type IsString<T> = [T] extends [string] ? true : false;   // IsString<string | number> is false
```

## Item 43: Express string relationships with template literal types (Effective TS Item 54)

```ts
type EventName<T extends string> = `on${Capitalize<T>}`;
type Getters<T> = { [K in keyof T & string as `get${Capitalize<K>}`]: () => T[K] };
```
- Template literal types connect string-based DSLs (route params, CSS units, event names) at the type level, though they do not validate runtime values. Starting in TS 7.0, template literal inference operates on Unicode code points (an emoji counts as one character).

## Item 44: Test your types (Effective TS Items 55, 56)

For libraries and reusable utilities, write type tests alongside runtime tests.
```ts
// src/pluck.test-d.ts (Vitest treats *.test-d.ts as type tests by default)
import { expectTypeOf, test } from "vitest";
import { pluck } from "./pluck.ts";

test("pluck", () => {
  expectTypeOf(pluck([{ a: 1 }], "a")).toEqualTypeOf<number[]>();
  // @ts-expect-error -- reject nonexistent keys
  pluck([{ a: 1 }], "b");
});
```
- Run with: `npx vitest --typecheck` (invokes `tsc --noEmit` internally).
- `toEqualTypeOf` checks exact equality; `toExtend` checks assignability. Watch out for tests accidentally passing because a type resolved to `any`.
- If displayed types are noisy (unexpanded `Pick<...> & Omit<...>`), consider flattening them for consumers with a mapped type (`type Simplify<T> = { [K in keyof T]: T[K] } & {}`).

## Item 45: Prefer codegen over overly complex types (Effective TS Items 57, 58)

- When type-level computations grow deep and trigger "Type instantiation is excessively deep" or sluggish editor performance, consider generating types from OpenAPI, GraphQL, or database schemas (e.g., `openapi-typescript`, GraphQL Code Generator, ORM-generated types).
- If you must write recursive types, make them tail-recursive (using an accumulator type parameter) so they handle deeper inputs.
- Avoid elaborate type-level programming in application code. The readability and compiler performance cost only pays off for library APIs with many callers.

## References
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-0.html (`const` type parameters)
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-4.html (`NoInfer`)
- https://vitest.dev/guide/testing-types
- https://devblogs.microsoft.com/typescript/announcing-typescript-7-0/ (template literal inference changes)
- Original book item list: https://github.com/danvk/effective-typescript
