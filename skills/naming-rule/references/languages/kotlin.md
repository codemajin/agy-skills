# Kotlin Naming (Kotlin Coding Conventions)

Sources: https://kotlinlang.org/docs/coding-conventions.html / detekt: https://detekt.dev/docs/rules/naming

## Casing
| Kind | Form | Examples |
|---|---|---|
| Package | Lowercase, no `_` (concatenate multi-word names, or camelCase if needed) | `org.example.myproject` |
| Class, object, interface | UpperCamelCase | `DeclarationProcessor` |
| Function, property, local | lowerCamelCase, no `_` | `processDeclarations` |
| Constant (`const val`, deeply immutable top-level/object `val`) | SCREAMING_SNAKE_CASE | `MAX_COUNT` |
| Mutable or behavior-bearing top-level/object property | lowerCamelCase | `mutableCollection` |
| Singleton reference | Same as `object` allowed | `PersonComparator` |
| Enum constants | SCREAMING_SNAKE or UpperCamel (by usage) | `RED` / `Red` |
| `@Composable` function returning `Unit` | PascalCase | `TabHeader` |
| File | UpperCamelCase; matches class name if single class | `Processor.kt` |

## Acronyms
- Two-letter acronyms are all uppercase (`IOStream`); three or more letters capitalize only the
  first letter (`XmlFormatter`, `HttpInputStream`). Note this differs from Google Java Style (which
  treats all acronyms as words).

## Kotlin-Specific Idioms
- Backing properties: prefix the private property with `_` (`private val _elementList` backing
  public `elementList`).
- Functions use verbs. Distinguish mutating vs. non-mutating by name (`sort` mutates; `sorted`
  returns a new copy).
- Factory functions may share the return type's name (the guide itself is slightly inconsistent on
  this — follow existing code).
- Tests: backticked names with spaces are allowed in test code only (`` fun `ensure everything works`() ``;
  Android runtime requires API 30+). Underscores are also allowed.
- Boolean properties: `is` prefix etc. (the generated getter is exposed to Java as `isX`).

## Avoid
- Low-information words like `Manager`, `Wrapper`, and filenames like `Util`.

## Tooling
- detekt `naming` ruleset (2.0 docs): `ClassNaming`, `FunctionNaming`, `VariableNaming`,
  `TopLevelPropertyNaming`, `ObjectPropertyNaming`, `EnumNaming`, `PackageNaming`,
  `BooleanPropertyNaming` (disabled by default, requires type resolution, default pattern
  `^(is|has|are)`), `NonBooleanPropertyPrefixedWithIs`, `MemberNameEqualsClassName`,
  `FunctionNameMinLength`/`MaxLength`, etc.
