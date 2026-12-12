# C# / .NET Naming

Sources: .NET Framework Design Guidelines (https://learn.microsoft.com/en-us/dotnet/standard/design-guidelines/ — capitalization-conventions, general-naming-conventions, names-of-type-members, names-of-classes-structs-and-interfaces) / C# identifier names https://learn.microsoft.com/en-us/dotnet/csharp/fundamentals/coding-style/identifier-names / TAP https://learn.microsoft.com/dotnet/standard/asynchronous-programming-patterns/task-based-asynchronous-pattern-tap / naming rules https://learn.microsoft.com/en-us/dotnet/fundamentals/code-analysis/style-rules/naming-rules

## Casing
| Kind | Form | Examples |
|---|---|---|
| Namespace, type, interface, method, property, event, public field, enum value, local function | PascalCase | `OrderService.SendInvoice` |
| Constants (including private/internal) | PascalCase | `MaxRetries` |
| Parameters & local variables | camelCase | `retryCount` |
| private/internal instance fields | `_camelCase` | `_workerQueue` |
| private/internal static fields | `s_camelCase` (team-dependent; not VS default) | `s_cache` |
| thread static | `t_camelCase` | |
| Record positional parameters | PascalCase (become properties) | `record Person(string FirstName)` |
| Class/struct primary constructor parameters | camelCase | |

## Acronyms
- Two-letter acronyms are all caps (`IOStream`); three or more letters use PascalCase (`HtmlTag`,
  `XmlReader`). Lowercase at the start of camelCase (`ioStream`, `htmlTag`).
- Treat `Id` and `Ok` as words, not acronyms (never `ID`, `OK`). Closed compound words are one word
  (`Callback`, `Email`, `Endpoint`; `UserName` is two words).

## Prefixes & Suffixes
- Interfaces: `I` prefix required (`IPersistable`). Paired implementation differs only by `I`
  (`IComponent` / `Component`).
- No `C` prefix on classes. No `g_`/`s_` prefixes on public/protected static fields (private `_` /
  `s_` belongs to C# coding conventions).
- Derived types end with the base name: `XxxException`, `XxxAttribute`, `XxxEventArgs`,
  `XxxEventHandler`, `XxxCollection`, `XxxDictionary`, `XxxStream`. Do not suffix delegates with
  `Delegate`; use `Callback` for non-event delegates.
- Enums: singular (plural for `[Flags]`). No `Enum`/`Flag`/`Flags` suffix; no prefixes on values.
- Type parameters: `T` or `TSession`.
- Async: methods returning an awaitable take the `Async` suffix (`GetAsync`). Use `TaskAsync` when
  colliding with legacy EAP `XxxAsync`.

## Word Choice
- Readability > brevity (`CanScrollHorizontally` > `ScrollableX`). Avoid abbreviations and
  contractions (`GetWindow`, not `GetWin`). No Hungarian notation. Never separate words with `_` or
  hyphens.
- Methods are verbs; properties are nouns, noun phrases, or adjectives. Booleans are affirmative
  (`CanSeek`); use `Is`/`Can`/`Has` only when they add value.
- Collection properties are plural (`Items`, not `ItemList`). Never pair a `GetX()` method with a
  same-named property. A property may share its type's name (`Color Color`).
- Use CLR type names rather than language-specific aliases (`ToInt64`, not `ToLong`). Generic
  parameter names when meaning is abstract: `value`, `item`.
- Events: present/past tense (`Closing`/`Closed`, never `BeforeClose`). Handler parameters: `sender`,
  `e`.
- Do not suffix new versions with `Ex`. Never create identifiers differing only in case. Avoid `__`.

## Tooling
`.editorconfig` naming rules (violations report as `IDE1006`):
```ini
[*.cs]
dotnet_naming_rule.private_fields_underscore.symbols  = private_fields
dotnet_naming_rule.private_fields_underscore.style    = underscore_camel
dotnet_naming_rule.private_fields_underscore.severity = warning
dotnet_naming_symbols.private_fields.applicable_kinds = field
dotnet_naming_symbols.private_fields.applicable_accessibilities = private
dotnet_naming_style.underscore_camel.capitalization  = camel_case
dotnet_naming_style.underscore_camel.required_prefix = _
dotnet_diagnostic.IDE1006.severity = warning   # to enforce during builds
```
- `capitalization` values: `pascal_case`, `camel_case`, `first_word_upper`, `all_upper`,
  `all_lower`. Rule-level `severity` applies in the IDE only.
