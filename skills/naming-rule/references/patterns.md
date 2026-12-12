# Kind-Specific Naming Patterns

## Contents
- boolean
- functions / methods
- getter / properties
- conversions
- mutating / non-mutating pairs
- factories & constructors
- collections
- constants & enums
- classes & types
- interface (protocols / traits)
- exceptions & errors
- async
- events & callbacks
- tests
- type parameters
- unused variables
- packages, modules & files

## boolean
- Phrase as an affirmative assertion about the subject (.NET: `CanSeek`, not `CantSeek`).
- Choosing prefixes: state `is` (`isVisible`), possession `has` (`hasChildren`), capability/permission
  `can` (`canEdit`), policy `should` (`shouldRetry`), third-person verb (Swift: `intersects(_:)`,
  `containsKey`).
- Avoid negation: invert `isEmpty` instead of `isNotEmpty`; use `use_ssl` instead of `disable_ssl`.
| Language | Form |
|---|---|
| Python | `is_valid`, `has_items` (`snake_case` for both functions and variables) |
| JS/TS/Java/Kotlin/Swift | `isValid`, `hasItems`. Java follows JavaBeans `isX()` getters; Swift phrases as assertions about the receiver (`isEmpty`) |
| C# | `IsValid`, `CanSeek`. Use `Is`/`Can`/`Has` only when they add value (`Enabled` is also fine) |
| Go | `valid`, `IsValid()`. Idiomatic second return value is `ok` |
| Rust | `is_empty()`, `has_x()` |
| Ruby | Predicate methods end with `?` and omit `is_` (`valid?`, `tall?`). Instance variables: `@valid` |

## functions / methods
- Operations with side effects or actions use verb phrases (`sendInvoice`, `parse`, `compareTo`) —
  consistent across .NET, Google Java, and Google TS.
- Side-effect-free computations may use noun phrases (Swift: `distance(to:)`, `x.successor()`).
- Verb selection (communicates cost and semantics):
| Meaning | Verbs |
|---|---|
| Cheap in-memory access | Bare noun (Go/Rust/Swift), `get` (Java/C# convention) |
| I/O or remote retrieval | `fetch`, `load`, `read`, `download` |
| Computation | `compute`, `calculate`, `count` |
| Lookup (may be absent) | `find` (returns null/None if missing), `lookup`; use `get` when guaranteed present |
| Creation | `create`, `build`, `make` (Swift factories), `new` (Go/Rust constructors) |
| Inspection only | `validate`, `check`, `verify` (must not mutate) |
| Conversion | `to`, `as`, `into`, `parse`, `format`, `serialize` |
- Do not repeat words already obvious from arguments (`user.updateUserName(name)` →
  `user.rename(name)`).

## getter / properties
| Language | Rule |
|---|---|
| Go | `Owner()` / `SetOwner()`. Omit `Get`. Use `Fetch`/`Compute` when expensive or fallible |
| Rust | `first()` / `first_mut()`. Omit `get_`. Use `get` only for a single obvious item (`Cell::get`). Unchecked variants use `_unchecked` |
| C# | Properties (nouns/adjectives). Do not pair a `GetX()` method with a same-named property. Property may match its type name (`Color Color`) |
| Java | JavaBeans `getX()`/`isX()`/`setX()` is standard (Google Java Style doesn't mandate it). Records use bare component names (`name()`) |
| Kotlin/Swift/Python | Use properties (`user.name`, `@property`); do not prefix methods with `get` |
| C++ (Google) | Accessors use `snake_case`: `count()` / `set_count()` |
| Ruby | `attr_reader :name` → `name`; setter is `name=` |
- If `get` does more than cheap retrieval (I/O, state mutation, heavy computation), do not make it a
  getter — choose an accurate verb (Linguistic Antipattern).

## conversions
- Rust's C-CONV provides a clear model:
| Prefix | Cost | Ownership | Examples |
|---|---|---|---|
| `as_` | Free | Borrowed → Borrowed | `str::as_bytes()` |
| `to_` | Expensive | Borrowed → Owned, etc. | `str::to_lowercase()` |
| `into_` | Variable | Owned → Owned (consumes) | `String::into_bytes()`, `into_inner()` |
- Other languages: `toString()`/`toList()` (JS/Java/Kotlin), `ToInt64()` (.NET uses CLR type names),
  Go uses canonical `String()` (not `ToString`), Python uses `to_dict()`/`from_dict()` or `__str__`.
- "Construct from X": `from` / `fromX` / `parse` (`Date.parse`, `from_str`).

## mutating / non-mutating pairs
| Language | Mutating (in-place) | Non-mutating (returns new) |
|---|---|---|
| Swift | `sort()`, `append()`, `formUnion()` | `sorted()`, `appending()`, `union()` (`-ed`/`-ing`, noun) |
| Kotlin | `sort()` | `sorted()` |
| Python | `list.sort()` | `sorted(list)` |
| Ruby | `sort!`, `flatten!` (`!` only when a safe counterpart exists) | `sort`, `flatten` |
| Rust | `sort(&mut self)` | `into_sorted` etc. depending on crate; ownership also distinguishes |
- When an API offers both forms, distinguish them clearly in the word form.

## factories & constructors
- Swift: `make` prefix (`makeIterator()`).
- Go: `New` if the package exports a single type (`ring.New`); `NewReader` if multiple.
- Rust: `new`; alternate constructors use `with_capacity`, `from_x`; conversions implement `From`.
- Kotlin: Factory functions may share the return type's name (Kotlin conventions — note another
  section of the same guide advises against it, so follow existing code).
- Java, .NET, and others: No formal rule; match existing code and standard library verbs (`of`,
  `from`, `create`, `parse`, etc.).

## collections
- Use the plural of the element (`users`, `orderIds`). Do not append container types (`List`,
  `Array`, `Set`) — MDN, Go, and .NET all favor plurals for collection properties.
- Name maps/dictionaries so key and value are clear (common idiom: `usersById`, `price_by_sku`; no
  formal standard, so match existing code).
- Counts: `count`/`userCount`/`len`. Go Decisions flags `num_users` as type-like (prefer
  `userCount`).

## constants & enums
- Casing varies by language (see `case-and-acronyms.md`): Go uses `MaxPacketSize` (never
  `MAX_PACKET_SIZE`), Google C++ uses `kDaysInAWeek`, C# uses `PascalCase`, Swift uses
  `lowerCamelCase`.
- Name by role, not value (Go: `MonthsPerYear`, never `Twelve = 12`).
- Java/Kotlin/TS: Use constant case only for deeply immutable constants; local `final`/`const` or
  mutable objects use normal variable casing.
- Enums: Singular type name (.NET: plural for `[Flags]` enums). Omit `Enum`/`Flags` suffixes. Do not
  repeat the type name on members (`Color.Red`, not `Color.ColorRed`). C enums lack scoping, so
  prefixing members is idiomatic (follow existing code).
- Macros: Reserve `ALL_CAPS` for macros only (C++ Core Guidelines NL.9) with a project prefix
  (`MYPROJECT_ROUND`).

## classes & types
- Nouns or noun phrases (`InvoiceRepository`, `HttpClient`). Use verb class names (`ProcessOrder`)
  only for explicit command objects or similar patterns.
- .NET: Derived types end with the base name (`ArgumentOutOfRangeException`). Reserved suffixes:
  `Attribute`, `EventArgs`, `EventHandler`, `Exception`, `Collection`, `Dictionary`, `Stream`. No
  `C` prefix; no `Delegate` suffix.
- An `Impl` suffix often signals only one implementation exists; prefer naming by what distinguishes
  it (`InMemoryUserRepository`, `PostgresUserRepository`).
- Test classes: Java uses `XxxTest`.

## interface (protocols / traits)
| Language | Rule |
|---|---|
| C# | `I` prefix required (`IDisposable`). Paired implementation differs only by `I` (`IComponent` / `Component`) |
| Java | No prefix; noun or adjective (`List`, `Readable`) |
| TypeScript | Google TS forbids `I` prefix and `Interface` suffix. If the project consistently uses `I`, follow existing code |
| Go | Single-method interfaces: method name + `-er` (`Reader`, `Stringer`). Define in the consumer package |
| Swift | Nouns for "what it is" (`Collection`); `-able`/`-ible`/`-ing` for capabilities (`Equatable`, `ProgressReporting`) |
| Rust | Verbs, adjectives, or nouns (`Read`, `Clone`, `Iterator`) |
| Python | No prefix; same CapWords as classes (PEP 8). Omit `I`. Express abstraction via `abc.ABC` or `typing.Protocol` (stdlib `collections.abc.Iterable`, `Mapping` have no prefix) |
| Kotlin/PHP | Typically no prefix (some PHP/PSR projects use `Interface` suffix — follow existing code) |

## exceptions & errors
| Language | Rule |
|---|---|
| Python | Exception classes use CapWords; errors end with `Error` (ruff N818) |
| C#/Java/Kotlin | `Exception` suffix (.NET guideline; Java/Kotlin stdlib convention) |
| Go | Error types `XxxError`; sentinel variables `ErrXxx`/`errXxx` (Go Wiki: Errors). Error strings start lowercase with no trailing punctuation |
| Rust | Consistent Verb-Object-Error word order (`ParseAddrError`) |
| Swift | Types conforming to `Error`; `XxxError` is standard |
| Ruby | Subclass `StandardError` with `XxxError` |

## async
- .NET: Methods returning an awaitable take the `Async` suffix (`GetAsync`). Use `XxxTaskAsync` if
  colliding with legacy EAP `XxxAsync`.
- Other languages: No universal convention. JS/TS, Python, Kotlin (`suspend`), and Swift (`async`)
  commonly omit it — match existing code. Consider a distinguishing suffix only when sync and async
  variants coexist in the same API.

## events & callbacks
- .NET: Use present/past tense for before/after (`Closing`/`Closed`); never prefix `Before`/`After`.
  Handler parameters: `sender`, `e`.
- Other languages: No official convention; match existing code and framework idioms.

## tests
| Language / Framework | Form |
|---|---|
| Java (JUnit) | `transferMoney_deductsFromSource` (Google Java allows `_` separators; no single mandatory form) |
| Kotlin | `` `returns empty list when no orders` `` (tests only; Android requires API 30+) |
| Go | `TestParse`, `TestParse_EmptyInput`; table-driven tests use a `name` field per case |
| Python (pytest) | `test_parse_returns_none_for_empty_input` |
| C# | `MethodName_Scenario_ExpectedBehavior` (Microsoft unit-testing best practices / Osherove 3-part naming) |
| JS/TS (Jest/Vitest) | `describe('parse')` + `it('returns null for empty input')` |
| Rust | `#[test] fn parses_empty_input()` (inside `mod tests`, `snake_case`) |
| Ruby (RSpec) | `describe '#parse'` + `it 'returns nil for empty input'` |
- Universal: Names should clearly state *what* is tested, *under what condition*, and *what should
  happen*. Never use `test1` or `testParse2`.

## type parameters
- Java: Single uppercase letter (`T`, `E`, `K`, `V`, `T2`) or class name + `T` (`RequestT`).
- C#: `T` or descriptive name prefixed with `T` (`TSession`, `TKey`).
- Python: `T`, `AnyStr`; variance suffixes `T_co` / `T_contra`.
- Rust/Go/Swift/TS: Single uppercase letter is typical; use descriptive names when multiple parameters
  need clarity (Swift `Element`, TS `TItem` or `Item`).

## unused variables
- Python/TS/Rust/Ruby/Kotlin/Java 22+: `_` or `_name`. Go: `_` (blank identifier). Ruby blocks:
  `|_k, v|`.

## packages, modules & files
- Use short names describing contents; avoid `util`/`common`/`helpers`/`misc`/`base`/`types` (Go).
- Go: single lowercase word, no `_` (`tabwriter`). Java: flat lowercase (`com.example.deepspace`).
  Python: short lowercase (`_` allowed for modules). Rust: `snake_case`; never suffix crates with
  `-rs`.
- Files: Java/Kotlin/C#/Swift match the type name; Python/Ruby/Rust/Go/C/C++ use `snake_case`
  (Google C++ allows `_` or `-`); TS uses `snake_case` in Google style, but prioritize existing
  project conventions (e.g., `kebab-case`).
