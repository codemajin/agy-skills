# C / C++ Naming

Sources: C++ Core Guidelines NL section https://isocpp.github.io/CppCoreGuidelines/CppCoreGuidelines#S-naming / Google C++ Style Guide https://google.github.io/styleguide/cppguide.html#Naming / Linux kernel coding style https://www.kernel.org/doc/html/latest/process/coding-style.html / clang-tidy https://clang.llvm.org/extra/clang-tidy/checks/readability/identifier-naming.html

Style guides diverge widely in C/C++, so **existing codebase conventions always come first**. For
greenfield code with no established style, either ask the user which guide to adopt or choose
between the C++ Core Guidelines default (`underscore_style`) and the Google style below, explicitly
stating your choice.

## C++ Core Guidelines (NL)
- NL.5: Avoid encoding type information in names (makes changing types harder).
- NL.7: Make the length of a name roughly proportional to the length of its scope.
- NL.8: Use a consistent naming style. Keep imported libraries in their original style.
- NL.9: Use `ALL_CAPS` for macro names only (to avoid colliding with scoped/typed identifiers).
- NL.10: Prefer `underscore_style` names (default when choosing). The standard library also uses
  `snake_case`.
- NL.19: Avoid names that are easily misread.

## Google C++ Style
| Kind | Form | Examples |
|---|---|---|
| Types (`class`, `struct`, `enum`, alias, `concept`) | PascalCase | `UrlTable`, `MyExcitingEnum` |
| Variables & parameters | snake_case | `table_name` |
| `class` data members | snake_case + trailing `_` | `table_name_` |
| `struct` data members | snake_case (no trailing `_`) | `num_entries` |
| Constants (`constexpr`/`const` with static storage duration) | `k` + MixedCase | `kDaysInAWeek` |
| Functions | PascalCase | `OpenFileOrDie()` |
| Accessors & mutators | snake_case allowed | `count()`, `set_count()` |
| Namespaces | snake_case | `websearch::index` |
| Enumerators | Same as constants | `kOk`, `kOutOfMemory` (`OK` is legacy) |
| Macros | Avoid; if required, `ALL_CAPS` + project prefix | `MYPROJECT_ROUND(x)` |
| Files | Lowercase with `_` or `-` (`_` preferred); specific | `http_server_logs.h` (not `logs.h`) |
- Treat acronyms as words: `StartRpc()` (not `StartRPC()`).
- Descriptiveness scales with visibility (`n` is fine in a tight loop; `kNum` is not fine at broad
  scope). Avoid project-opaque or vowel-dropped abbreviations (`cstmr_id`). Never shorten names just
  to save horizontal space.
- Use inclusive terminology (`allowlist`, `primary`).

## C (Linux Kernel Coding Style & Common Idioms)
- Lowercase with `_` (`do_work`); mixed-case is discouraged.
- Globals (use only when truly needed) take descriptive names; locals stay short (loop counter `i`,
  temporary `tmp`).
- Hungarian notation (encoding types in names) is forbidden.
- Macros and constant macros use `ALL_CAPS`. Since C lacks namespaces, prefixing public symbols with
  the library name is common practice (follow existing code).

## Tooling
- clang-tidy `readability-identifier-naming`: configure `<Kind>Case`, `<Kind>Prefix`, `<Kind>Suffix`
  per kind (`ClassCase`, `FunctionCase`, `VariableCase`, `MemberCase`, `PrivateMemberSuffix`, etc.).
  Case values: `lower_case`, `UPPER_CASE`, `camelBack`, `CamelCase`, `camel_Snake_Back`,
  `Camel_Snake_Case`, `aNy_CasE`, `Leading_upper_snake_case`. Only configured kinds are checked.
```yaml
Checks: 'readability-identifier-naming'
CheckOptions:
  - { key: readability-identifier-naming.ClassCase,           value: CamelCase }
  - { key: readability-identifier-naming.FunctionCase,        value: CamelCase }
  - { key: readability-identifier-naming.VariableCase,        value: lower_case }
  - { key: readability-identifier-naming.PrivateMemberSuffix, value: _ }
  - { key: readability-identifier-naming.ConstantPrefix,      value: k }
```
