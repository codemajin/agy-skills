# Swift Naming (API Design Guidelines)

Sources: https://www.swift.org/documentation/api-design-guidelines/ / SwiftLint: https://realm.github.io/SwiftLint/identifier_name.html

## Casing
- Types and protocols: `UpperCamelCase`. Everything else (functions, variables, properties, enum
  cases, constants): `lowerCamelCase`.

## Acronyms
- Uniformly case acronyms that ordinarily appear in all-caps: `utf8Bytes`, `isRepresentableAsASCII`,
  `userSMTPServer`.
- Treat all other acronyms as ordinary words: `radarDetector`, `enjoysScubaDiving`.

## Core Principles
- Clarity at the point of use is the most important goal. Clarity > brevity.
- Omit needless words (`remove(_ member:)`, not `removeElement(_ member:)`), but keep words needed
  to prevent ambiguity.
- Name by role, not type (`greeting`, not `string`). Precede weakly typed parameters (`Any`,
  `NSObject`, `Int`, `String`) with a noun describing their role (`addObserver(_:forKeyPath:)`).
- Strive for fluent, grammatical English at the call site (`x.insert(y, at: z)`).
- Avoid abbreviations; use terms of art strictly with their established meaning.

## Per-Kind Rules
| Kind | Rule | Examples |
|---|---|---|
| No side effects | Noun phrase | `x.distance(to: y)`, `i.successor()` |
| Has side effects | Imperative verb phrase | `print(x)`, `x.sort()`, `x.append(y)` |
| Mutating / non-mutating (verbs) | Imperative / `-ed` (or `-ing` if unnatural) | `sort()` / `sorted()`, `append(_:)` / `appending(_:)`, `stripNewlines()` / `strippingNewlines()` |
| Mutating / non-mutating (nouns) | `form` prefix / noun | `formUnion(_:)` / `union(_:)` |
| Bool properties & methods | Read as assertions about the receiver | `isEmpty`, `line1.intersects(line2)` |
| Protocol (what something is) | Noun | `Collection` |
| Protocol (capability) | `-able` / `-ible` / `-ing` | `Equatable`, `ProgressReporting` |
| Factory method | Start with `make` | `makeIterator()` |
| Protocol collides with associated type | Suffix protocol with `Protocol` | `IteratorProtocol` |
- Avoid overloads that differ only in return type.

## Tooling
- SwiftLint `identifier_name` (alphanumeric only, starts lowercase; defaults: warn <3 or >40 chars,
  error <2 or >60 chars; `id` excluded), `type_name`.
