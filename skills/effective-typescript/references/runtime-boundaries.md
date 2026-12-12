# Chapter 7: Runtime Boundaries (Items 46–50)

## Contents
- Item 46: Validate external inputs with a schema at the boundary
- Item 47: Keep `catch` errors `unknown` and narrow them
- Item 48: Manage cleanup with `using`
- Item 49: Never leave floating Promises
- Item 50: Keep runtime environment types accurate
- References

## Item 46: Validate external inputs with a schema at the boundary (Effective TS Item 74)

**Summary**: Because types do not exist at runtime, validate external data once at the boundary and derive the TypeScript type from the schema (never duplicate types and schemas manually).

```ts
import * as z from "zod";   // Zod 4 (requires TS 5.5+ and strict)

const Order = z.object({
  id: z.string().min(1),
  status: z.enum(["draft", "paid", "shipped"]),
  items: z.array(z.object({ sku: z.string(), qty: z.number().int().positive() })),
});
export type Order = z.infer<typeof Order>;

export async function fetchOrder(id: string): Promise<Order> {
  const res = await fetch(`/api/orders/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return Order.parse(await res.json());   // throws ZodError on failure; use safeParse if caller handles errors
}
```
- Common boundaries: HTTP responses/request bodies, `JSON.parse`, environment variables (validate once at startup), `localStorage`, `postMessage`, files, LLM outputs, database JSON columns.
- **Don't**: `const order = (await res.json()) as Order;` (treats unvalidated data as validated).
- Choosing a library (prefer existing dependencies): use Zod if already installed; use modular Valibot when bundle size is critical. Library authors should accept **Standard Schema** (`@standard-schema/spec`) rather than locking into one library, so callers can pass Zod, Valibot, or ArkType schemas:
```ts
import type { StandardSchemaV1 } from "@standard-schema/spec";
export async function validate<S extends StandardSchemaV1>(schema: S, input: unknown): Promise<StandardSchemaV1.InferOutput<S>> {
  const r = await schema["~standard"].validate(input);   // may return a Promise
  if (r.issues) throw new Error(r.issues.map((i) => i.message).join("; "));
  return r.value;
}
```
- Only add new dependencies when within the requested scope. Otherwise, write a validation function that narrows from `unknown`. An assertion function that throws with a path on failure (`function assertOrder(v: unknown, path = "$"): asserts v is Order`) is ergonomic and preserves extra properties because it returns the original object. Reconstructing a new object with only known fields strips extra properties—report that as a behavioral change if you choose it. As with custom type predicates, you are responsible for keeping the runtime checks in sync with the type (Item 20).
- If an OpenAPI or similar schema already exists, consider generating both types (Item 45) and validators from it.

## Item 47: Keep `catch` errors `unknown` and narrow them

```ts
try { await save(); }
catch (e) {                        // under strict (useUnknownInCatchVariables), e is unknown
  if (e instanceof HttpError && e.status === 409) return conflict();
  throw e;                         // never swallow unexpected errors; rethrow them
}
```
- Never write `catch (e: any)`. Narrow with `e instanceof Error` before reading `e.message`. Only throw `Error` subclasses (never `throw "x"`).
- For best-effort side effects that must not halt the main flow (notifications, metrics, cache updates), catch and record (log/metric) and return success/failure—never swallow silently. Because rejecting a Promise that no caller awaits crashes Node with an unhandled rejection, update callers whenever changing a function to rethrow.
- Follow existing conventions when choosing between Result-style return unions (`{ ok: true, value } | { ok: false, error }`) and exceptions. For expected domain errors that callers must branch on, discriminated unions enforce handling at compile time.

## Item 48: Manage cleanup with `using`

```ts
class TempDir implements Disposable {
  readonly path: string;                         // avoid parameter properties (Item 51)
  constructor(path: string) { this.path = path; }
  [Symbol.dispose]() { rmSync(this.path, { recursive: true, force: true }); }
}
async function work() {
  using dir = new TempDir(mkdtempSync("x-"));   // disposed when leaving scope, including on throw
  await using conn = await openConnection();    // async cleanup ([Symbol.asyncDispose])
  // ...
}
```
- For one-off cleanup callbacks, use `DisposableStack.defer()`. Multiple resources are disposed in reverse declaration order.
- Explicit resource management is ES2026: shipped in V8 (Chromium 134+) and native in Node.js 24+. For older runtimes, add `esnext.disposable` (or `es2026` in TS 7.1) to `lib` and polyfill `Symbol.dispose`.

## Item 49: Never leave floating Promises (Effective TS Item 27)

```ts
// Don't
save(data);                 // missing await: rejections vanish
items.forEach(async (i) => await put(i));   // forEach does not await Promises
// Do
await save(data);
await Promise.all(items.map((i) => put(i)));
void fireAndForget().catch(reportError);   // when intentionally fire-and-forget, mark with `void` and handle rejections
```
- Type checking does not catch floating Promises—rely on linting (`no-floating-promises` / `no-misused-promises` in `typescript-eslint`, `oxlint` + `tsgolint`, or `noFloatingPromises` in Biome; Item 57).
- Prefer Promise-based APIs (`fs/promises`, `util.promisify`) over callback APIs so types and errors propagate cleanly.

## Item 50: Keep runtime environment types accurate (Effective TS Items 75, 76)

- Match `lib` and `types` to the runtime environment (Item 10): no DOM types in Node-only code, no `@types/node` in browser code.
- `process.env.X` is `string | undefined`. Validate environment variables once with a schema at startup and pass the typed config object down (Item 46). Perform validation at the entrypoint or config module—never throw at the top level of a shared module imported by others (it crashes on import and hurts testability). Either read inside the function that needs it or accept it as an argument.
- `querySelector<HTMLInputElement>` does not validate the element type at runtime—narrow with `instanceof HTMLInputElement`.
- Type custom globals (`window.myLib`) via `declare global` module augmentation instead of `(window as any)`.

## References
- https://zod.dev/ / https://standardschema.dev/
- https://www.typescriptlang.org/tsconfig/ (`useUnknownInCatchVariables`)
- https://www.typescriptlang.org/docs/handbook/release-notes/typescript-5-2.html (`using`)
- https://v8.dev/features/explicit-resource-management
- Original book item list: https://github.com/danvk/effective-typescript
