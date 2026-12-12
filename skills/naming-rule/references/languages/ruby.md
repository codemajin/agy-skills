# Ruby Naming (Ruby Style Guide)

Sources: https://rubystyle.guide/#naming-conventions / RuboCop Naming: https://docs.rubocop.org/rubocop/cops_naming.html

## Casing
| Kind | Form | Examples |
|---|---|---|
| Methods, variables, symbols | snake_case | `some_method`, `:some_symbol` |
| Classes & modules | CapitalCase; keep acronyms uppercase | `SomeXML`, `XMLSomething` (not `SomeXml`) |
| Constants (non-class/module) | SCREAMING_SNAKE_CASE | `SOME_CONST` |
| Files & directories | snake_case | `lib/hello_world/hello_world.rb` |
- Do not separate digits with `_`: `var10`, `some_method1` (not `var_10`).
- Name identifiers in English (`salary`, not `zaplata`).

## Ruby-Specific Idioms
- Predicate methods (returning boolean) end with `?` and never use `is_`/`does_`/`can_` prefixes:
  `tall?`, `basketball_player?`, `likes_candy?` (not `is_tall?`). Do not import `is_` habits from
  other languages.
- Dangerous methods (mutating `self` or arguments, etc.) take `!` *only* when a safe counterpart
  exists (`update!` and `update`). Omit `!` if there is no safe counterpart. Implement the safe
  variant in terms of the `!` variant.
- Unused block parameters and local variables: `_` or `_k`.
- Symmetric binary operators (`+`, `-`, `==`, `<`) name their parameter `other` (do not use `other`
  for `<<`, `[]`, `===`).
- `attr_reader :name` → `name`; setter is `name=`.

## Tooling
- RuboCop `Naming/*`: `Naming/PredicateName` (disallows banned prefixes; allows `is_a?`),
  `Naming/MethodName`, `Naming/VariableName`, `Naming/ConstantName`, etc.
