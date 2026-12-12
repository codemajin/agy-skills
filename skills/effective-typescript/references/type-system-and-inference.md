# Chapter 3: Type System and Inference (Items 13–22)

## Contents
- Item 13: Types do not exist at runtime
- Item 14: Design around structural typing
- Item 15: Prefer annotations over `as`; use `satisfies` to preserve literals
- Item 16: Omit inferable local types; annotate boundaries
- Item 17: Prevent mutation with `readonly`
- Item 18: Know when to use `type` vs `interface`
- Item 19: Eliminate duplication with type operations
- Item 20: Use narrowing; treat custom type predicates as a last resort
- Item 21: Enforce exhaustiveness with `never`
- Item 22: Construct objects all at once and use separate variables for different types
- References

## Item 13: Types do not exist at runtime (Effective TS Items 1, 3, 8)

**Summary**: You cannot use `instanceof` on an `interface`, you cannot branch on types, and JS can still be emitted even with type errors. When runtime discrimination is needed, use runtime values (a discriminant property, a class, or a schema).
```ts
// Don't: interfaces do not exist at runtime
// if (shape instanceof Square) ...
// Do: branch on a discriminant property
if (shape.kind === "square") { /* ... */ }
```

## Item 14: Design around structural typing (Effective TS Items 4, 11)

**Summary**: Values with *more* properties than declared in a type are assignable to it. Excess property checking only runs on direct object literals.
```ts
function sum(v: { x: number; y: number }) {
  // Don't: assume Object.keys(v) only yields "x" | "y" (extra keys may be present)
  return v.x + v.y; // Do: access required properties explicitly
}
```
- `Object.keys(obj)` returning `string[]` is by design. Do not override it with `as (keyof T)[]`; instead keep a known key array or use `Object.entries` (Effective TS Item 60).

## Item 15: Prefer annotations over `as`; use `satisfies` to preserve literals (Effective TS Item 9)

| Form | Checking | Resulting type | When to use |
|---|---|---|---|
| `const x: T = v` | Checks that `v` conforms to `T` | `T` (widened) | Default |
| `const x = v satisfies T` | Checks conformance | Inferred type of `v` (preserves literals & keys) | Config objects, lookup tables |
| `const x = { ... } as const satisfies T` | Checks conformance | `readonly` literal types | Constant tables, `enum` alternatives |
| `const x = v as T` | No safety check (nearly arbitrary cast) | `T` | Only when you can prove the type is right (Item 35) |

```ts
type Route = { path: string; method: "GET" | "POST" };
const routes = {
  list: { path: "/items", method: "GET" },
  create: { path: "/items", method: "POST" },
} as const satisfies Record<string, Route>;
routes.list.method; // "GET" (an annotation would widen to "GET" | "POST" and keys to string)
```
- Do not combine a type annotation and `satisfies` on the same declaration (the annotation wins, defeating `satisfies`).

## Item 16: Omit inferable local types; annotate boundaries (Effective TS Items 18, 12)

- Omit annotations on local variables and contextually typed arrow function parameters.
- Annotate function parameters, exported function return types, and functions returning object literals so implementation mistakes surface at the definition rather than at call sites.
```ts
export function parsePort(s: string): number { /* ... */ }      // annotate return type
const ports = inputs.map((s) => parsePort(s));                  // let inference work
const handler: (e: MouseEvent) => void = (e) => { /* ... */ };  // type the whole function expression (Item 12)
```
- If a library enables `isolatedDeclarations`, explicit types on exports are required (Item 56).

## Item 17: Prevent mutation with `readonly` (Effective TS Item 14)

```ts
function total(xs: readonly number[]): number { return xs.reduce((a, b) => a + b, 0); }
type Config = Readonly<{ host: string; port: number }>;
```
- Accept `readonly` arrays/objects in functions that do not mutate their arguments; callers can still pass mutable arrays.
- `readonly` is shallow (nested objects remain mutable). Use `as const` or a deep readonly type when deep immutability is needed.

## Item 18: Know when to use `type` vs `interface` (Effective TS Item 13)

- Unions, intersections, mapped types, conditional types, and tuples can only be expressed with `type`.
- For object shapes, either works—**follow the project's existing convention**. Key differences: `interface` supports declaration merging (augmentation), and `extends` often produces cleaner error messages and better compiler performance than `&` intersections.
- In published libraries, use `interface` for shapes consumers are meant to augment (e.g., plugin registries; see module augmentation in Item 53).

## Item 19: Eliminate duplication with type operations (Effective TS Items 15, 61)

```ts
type User = { id: string; name: string; email: string; createdAt: Date };
type UserSummary = Pick<User, "id" | "name">;
type UserPatch = Partial<Omit<User, "id" | "createdAt">>;
const roles = ["admin", "editor", "viewer"] as const;
type Role = (typeof roles)[number];
type Handlers = { [K in Role]: () => void };   // adding a Role flags missing handlers
```
- Do not force-share types that merely happen to have the same shape across unrelated domain concepts.

## Item 20: Use narrowing; treat custom type predicates as a last resort (Effective TS Item 22)

Preferred order: `typeof` / `instanceof` / `in` / discriminant property / `===` / `Array.isArray` -> inferred type predicates (TS 5.5+) -> schema validation -> custom type predicates.
```ts
const defined = values.filter((v) => v !== undefined);  // TS 5.5+: narrowed to T[] without annotations
// Custom type predicates are not verified by TS; mistakes introduce unsoundness
function isUser(x: unknown): x is User {
  return typeof x === "object" && x !== null && "id" in x && typeof x.id === "string" && "name" in x && typeof x.name === "string";
}
```
- Conditions for inferred type predicates: no explicit return annotation, a single `return`, and no parameter mutation. `(v) => !!v` is not inferred because `0` and `""` are falsy, making intent ambiguous.
- In TS 5.4+, narrowing is preserved inside closures created after the last assignment, eliminating the old workaround of copying into a `const`.

## Item 21: Enforce exhaustiveness with `never` (Effective TS Item 59)

```ts
type Shape = { kind: "circle"; r: number } | { kind: "square"; size: number };

function assertNever(x: never): never {
  throw new Error(`Unexpected: ${JSON.stringify(x)}`);
}
function area(s: Shape): number {
  switch (s.kind) {
    case "circle": return Math.PI * s.r ** 2;
    case "square": return s.size ** 2;
    default: return assertNever(s);   // adding a Shape variant causes a compile error here
  }
}
```
- Returning a silent fallback in `default` hides missing cases when new variants are added. You can also pair this with the `switch-exhaustiveness-check` lint rule.
- If unknown values can arrive at runtime (external inputs), make `assertNever` throw an error.

## Item 22: Construct objects all at once and use separate variables for different types (Effective TS Items 19, 20, 21)

```ts
// Don't: const p = {}; p.x = 1;  // causes errors or tempts using `any`
const p = { x: 1, y: 2, ...(label ? { label } : {}) };   // construct all at once
// Don't: let id = "123"; id = 123;
const idText = "123"; const idNum = Number(idText);      // separate variable per type
```
- Values declared with `let` widen (`let m = "GET"` becomes `string`). Use `const` or an explicit annotation when you need a literal type.

## References
- https://www.typescriptlang.org/docs/handbook/2/narrowing.html
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-4-9.html (`satisfies`)
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-4.html (narrowing in closures)
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-5.html (inferred type predicates)
- Original book item list: https://github.com/danvk/effective-typescript
