# Review Checklist and Safe Renaming Procedure

## Contents
1. Checklist (with Severity)
2. Enforcing Conventions with Linters
3. Safe Renaming
4. Sample Review Output

## 1. Checklist
Severity: **High** = risks bugs or misunderstandings, **Medium** = convention violation or poor
readability, **Low** = closer to polish/consistency.

- [ ] High: Name matches behavior (`get` does not write/do I/O, `is` returns bool, `validate` does
      not mutate)
- [ ] High: No numeric names with ambiguous units, range endpoints, or timezones (`timeout` →
      `timeout_ms`, `limit` → `max_items`)
- [ ] High: No negated or double-negated booleans (`!isNotReady`)
- [ ] High: Same concept uses the same word; different concepts use different words
- [ ] Medium: Follows language casing and acronym rules (verified against the language file)
- [ ] Medium: Matches existing codebase conventions (prefixes, vocabulary, word order)
- [ ] Medium: No type, package, or class name duplication (`userList`, `widget.NewWidget`)
- [ ] Medium: No vowel-dropped abbreviations or project-opaque shorthand
- [ ] Medium: Length fits scope (exported names not too cryptic, loop variables not too verbose)
- [ ] Medium: Does not rely on low-information words like `util`/`Manager`/`Data`
- [ ] Medium: Follows kind-specific language rules (C# `I`/`Async`, Ruby `?`/`!`, Rust
      `as_`/`to_`/`into_`, Go omitting `Get`)
- [ ] Medium: Avoids names explicitly banned by the language guide (e.g., PEP 8 `l`/`O`/`I`)
- [ ] Low: No easily confused spellings or typos
- [ ] Low: Uses inclusive terminology (`allowlist`, `primary`)

## 2. Enforcing Conventions with Linters
Follow existing linter configs if present; if none exist, only *propose* adding one (do not create
config files unprompted).
| Language | Tool & Configuration Example |
|---|---|
| Python | ruff: `[tool.ruff.lint] extend-select = ["N"]`; exceptions via `lint.pep8-naming.ignore-names` |
| TS/JS | typescript-eslint `@typescript-eslint/naming-convention`. When requiring `is` etc. prefixes, `format` runs *after* prefix stripping, so specify `format: ["PascalCase"]`. `types: ["boolean"]` requires type-aware linting. Rule is feature-frozen |
| C# | `.editorconfig`: `dotnet_naming_rule.<name>.symbols/.style/.severity`, `dotnet_naming_symbols.<name>.applicable_kinds`, `dotnet_naming_style.<name>.capitalization = pascal_case` / `required_prefix = _`. Enforce in builds with `dotnet_diagnostic.IDE1006.severity = warning` |
| Java | Checkstyle naming checks (`TypeName`, `MethodName`, `MemberName`, `ConstantName`, `AbbreviationAsWordInName` [limits consecutive caps; default `allowedAbbreviationLength=3`]) |
| Kotlin | detekt `naming` ruleset (`FunctionNaming`, `VariableNaming`, `BooleanPropertyNaming` [off by default, needs type resolution], `NonBooleanPropertyPrefixedWithIs`, etc.) |
| Go | revive `var-naming` (acronym allowlist/blocklist; `upper-case-const` allows UPPER_CASE constants). Enable via golangci-lint |
| Rust | rustc lints `non_snake_case`, `non_camel_case_types`, `non_upper_case_globals` (warn by default) |
| C/C++ | clang-tidy `readability-identifier-naming` (`.clang-tidy` CheckOptions such as `readability-identifier-naming.ClassCase: CamelCase`; only checks configured kinds) |
| Swift | SwiftLint `identifier_name` (defaults: warn <3 or >40 chars; `id` excluded), `type_name` |
| Ruby | RuboCop `Naming/*` (`Naming/PredicateName`, `Naming/MethodName`, etc.) |

## 3. Safe Renaming
### 3.1 Classify Impact Scope
| Category | Examples | Handling |
|---|---|---|
| Local / private | Local variables, private methods | Safe to rename in one shot |
| Shared within module | Package-internal functions, internal classes, symbols imported only within the same service/repo | Update all references (no deprecated alias needed) |
| Public API | Library exports, public methods, CLI flags | **Breaking change.** Provide a deprecation path |
| Name leaks externally | JSON/DB serialized fields, config keys, env vars, event names, log keys | Preserve external name via serialization alias while renaming only the code identifier, or plan data migration. Delegate APIs to `web-api-design` and DB to `effective-rdb` |

### 3.2 Procedure
1. Use IDE/LSP rename (or symbol-aware replacement). Avoid naive text search-and-replace, which can
   hit unrelated symbols.
2. Check keyword/named arguments: in Python, Kotlin, Swift, C#, etc., renaming a parameter alone
   breaks callers passing it by name (`f(item_list=...)`).
3. Grep for string references: `getattr`/`setattr`, reflection (`Class.forName`, strings outside
   `nameof`), DI/routing config, templates, mock targets (`mock.patch("pkg.mod.name")`), docs,
   READMEs, and log queries.
4. Run tests, type checkers, and linters.
5. For public APIs, keep the old name as a deprecated alias:
   - Python: emit `warnings.warn(..., DeprecationWarning, stacklevel=2)` in the old function and
     delegate to the new one.
   - TS/JS: `/** @deprecated Use newName */ export const oldName = newName;`
   - Java/Kotlin: `@Deprecated` (with `ReplaceWith` in Kotlin). C#: `[Obsolete("Use NewName")]`.
   - Rust: `#[deprecated(note = "use new_name")]`. Go: `// Deprecated: Use NewName.` comment on the
     old symbol.
   - Document in the changelog and set a removal timeline.
6. Do not rename identifiers outside the requested scope; list them as proposals.

## 4. Sample Review Output
| Current Name | Suggestion | Rationale (Source) | Severity | Impact Scope |
|---|---|---|---|---|
| `getData()` | `save_order()` | Writes to DB rather than reading (Linguistic Antipattern); PEP 8 requires `snake_case` | High | 3 sites in module |
| `timeout` | `timeout_secs` | Unit is ambiguous (Unambiguous Names) | High | 1 config loader site |
| `userList` | `users` | Avoid embedding type names | Medium | Local |

Convention followed: PEP 8 (existing code also uses `snake_case`). Deferred: confirm the exact
responsibility name for the `Mgr` class with the user.
