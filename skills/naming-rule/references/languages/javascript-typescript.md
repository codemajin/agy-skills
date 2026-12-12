# JavaScript / TypeScript Naming

Sources: Google TypeScript Style Guide https://google.github.io/styleguide/tsguide.html / MDN JavaScript code style guide https://developer.mozilla.org/en-US/docs/MDN/Writing_guidelines/Code_style_guide/JavaScript / typescript-eslint https://typescript-eslint.io/rules/naming-convention/

JavaScript has no single official naming convention. Follow the precedence: existing code → team's
adopted guide (Google, Airbnb, etc.) → rules below.

## Casing (Google TS)
| Kind | Form | Examples |
|---|---|---|
| class, interface, type, enum, decorator, type param, TSX component function | UpperCamelCase | `OrderService`, `UserProps`, `T` |
| variable, param, function, method, property, module alias | lowerCamelCase | `sendInvoice`, `retryCount` |
| Global constants & enum values | CONSTANT_CASE | `MAX_RETRIES`, `SupportLevel.BASIC` |
| Files | Google uses `snake_case` (`foo_bar.ts`); follow existing (`kebab-case`, etc.) if present | |
- `CONSTANT_CASE` signals "deeply immutable by intent" and is restricted to module-level constants,
  static properties of module-level classes, and enum values. Values re-created per invocation
  (local `const` inside functions) use `lowerCamelCase`.
- MDN (JS): variables and functions use `lowerCamelCase` without `_`; classes use `PascalCase`.

## Acronyms
- Treat as words: `loadHttpUrl` (not `loadHTTPURL`), `customerId` (never `customerID`).
- Keep platform-defined names verbatim: `XMLHttpRequest`.

## Prefixes & Suffixes
- Do not prefix interfaces with `I` or suffix with `Interface` (Google TS). If an existing project
  consistently uses `IUserRepository`, match existing code and note the divergence.
- Do not prefix or suffix private members with `_` (use the `private` modifier). Google TS also
  avoids `#private`.
- Do not prefix parameters with `opt_` or trail identifiers with `_`.
- Leading `_`: syntactically required but unused parameters (`(_event, value) =>`).
- Avoid `$` in general. If using trailing `$` for Observables, decide as a team and apply
  consistently.

## Word Choice
- Use descriptive names understandable to new readers. Ban vowel-dropped abbreviations (`cstmrId`,
  `nCompConns`) and Hungarian notation (`kSecondsPerDay`, `bBought`).
- Short (single-letter) names are acceptable in scopes of ~10 lines or fewer.
- Collections use plurals (`cars`, not `carArray`). Omit articles/possessives (`myCar`) (MDN).
- No standard rule for `Async` suffixes on async functions — match existing code.

## Tooling
- typescript-eslint `@typescript-eslint/naming-convention`: configure `format`, `prefix`,
  `leadingUnderscore`, etc. per selector (`variable`, `function`, `typeLike`, `property`, ...).
  Evaluation order is leading `_` → trailing `_` → `prefix` → `suffix` → `custom` → `format`, so
  allowing `is`/`has` prefixes requires `format: ["PascalCase"]`. Using `types: ["boolean"]`
  requires type-aware linting. This rule is feature-frozen (no new options).
```json
{ "selector": "variable", "types": ["boolean"], "format": ["PascalCase"], "prefix": ["is", "should", "has", "can", "did", "will"] }
```
