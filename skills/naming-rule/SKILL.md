---
name: naming-rule
description: >
  Chooses, reviews, and renames code identifiers (variables, constants, functions, classes/types, interfaces,
  enums, modules, files, and tests) using project conventions, official language style guides (PEP 8, Google,
  Effective Go, Rust API, .NET, Swift, etc.), and language-agnostic naming principles. Supports Python, JS/TS,
  Java, Kotlin, C#, Go, Rust, C/C++, Swift, Ruby, and PHP, covering casing styles, acronyms (URL/Url/ID/Id),
  booleans, getters, conversions, async functions, exceptions, and test names. Use when asked about naming,
  renaming, naming conventions, or camelCase vs. snake_case, and proactively when creating identifiers,
  reviewing unclear names, or naming booleans/conversions/tests. Out of scope: DB names (effective-rdb),
  API URLs/JSON fields (web-api-design), Terraform names (effective-terraform), Git branches, and formatting.
---

# naming-rule

A skill for choosing, reviewing, and renaming identifiers in source code.
Decisions follow the precedence order **existing project conventions → official/mainstream language
conventions → language-agnostic principles**, and every suggestion cites its governing convention or
principle. Casing styles (e.g., `camelCase`) are determined mechanically from language conventions,
while word choice is guided by principles.

## Core Principles

1. **Existing conventions always take priority.** Consistency within a project impacts readability
   more than any individual style guide rule (C++ Core Guidelines NL.8, PSR-1). Even when existing
   code or linter configuration diverges from the language's mainstream convention, match the
   existing convention for new names and merely note the divergence. Treat bulk-renaming existing
   code as a separate proposal.
2. **Determine casing and acronyms from the language reference tables.** Acronym casing rules are
   directly opposite across languages (PEP 8: `HTTPServerError`; Google Java/TS: `XmlHttpRequest` /
   `loadHttpUrl`; Go: `URL` / `ID`; .NET: `IOStream` / `HtmlTag` / `Id`). Never rely on memory —
   always consult `references/case-and-acronyms.md` or the language file.
3. **Judge names by clarity at the call site.** Name by role, not type (`users` over `userList`,
   `userCount` over `numUsers`). Do not repeat words already obvious from the package, class, or
   arguments (Go's `widget.New`, `Project.Name()`).
4. **Scale length to scope and visibility.** Short names like `i` in a few-line loop or Go's `r`/`w`
   are appropriate, while names visible outside a module should be descriptive. Never use vowel-dropped
   abbreviations (`cstmrId`, `calcTtl`); empirical studies show full words are understood faster than
   abbreviations.
5. **Align names with behavior.** When a name contradicts what the code does — e.g., `get` performs
   writes or I/O, `is` returns a non-boolean, `validate` mutates values (Linguistic Antipatterns) —
   propose either renaming it or splitting the responsibilities.
6. **Treat externally visible renames as breaking changes.** For public APIs, serialized fields,
   configuration keys, and string-referenced names, include the impact scope and a migration path
   (deprecated aliases).
7. **Cite conventions or principles, never personal preference.** Attach a source such as "PEP 8" or
   "Go Code Review Comments: Initialisms" to each suggestion. When no convention exists or conventions
   conflict, state that explicitly and present options with a recommendation.

## Workflow

### Step 1: Check the Context
- Identify the language, framework, and task type (new naming / review / rename).
- Inspect existing conventions: casing in surrounding code, conventions like `I` prefixes or `_`
  fields, and established vocabulary (`fetch` vs. `load`, `user` vs. `account`).
- Check linter configurations if present (`N` in `pyproject.toml`/`ruff.toml`, `naming-convention` in
  `.eslintrc*`/`eslint.config.*`, `dotnet_naming_*` in `.editorconfig`, `.clang-tidy`,
  `.rubocop.yml`, `detekt.yml`, `.swiftlint.yml`, `revive.toml`, `checkstyle.xml`).
- Count something as an **existing convention** only when it is **consistently used in surrounding
  code outside the review/edit target or in linter configuration**. Do not treat names inside the
  target file itself, or inconsistent styles mixed within a file, as an existing convention; instead
  apply the language default and note under open/deferred items to align if surrounding code uses a
  different convention.
- Existing conventions extend beyond casing to word patterns (`<entity>_id` ordering, `find`/`fetch`
  verbs, `I<Name>Repository`). Even if an existing word pattern conflicts with a general principle
  (e.g., avoiding context repetition), follow the existing convention and note the difference.
- If no existing convention can be observed, proceed with the language's default convention and
  state in the output: "No existing convention found; followed <convention name>."
- If existing conventions conflict with language conventions, follow the existing convention and note
  the divergence.
- When usage or assumptions are unclear (e.g., whether a struct is a request or response), do not
  block to ask — state a reasonable assumption, proceed, and record it under "Deferred Decisions &
  Assumptions".

### Scoping
- This skill governs **in-code identifier names**. Struct/class field names are in scope; their
  serialization names (`json:"..."` tags, `@JsonProperty`, `alias`), DB column names, and URLs are
  out of scope.
- If a request mixes in-scope and out-of-scope items, finish the identifier naming first, then
  delegate out-of-scope items to the appropriate skill (DB → `effective-rdb`, HTTP API/JSON →
  `web-api-design`, Terraform → `effective-terraform`). If that skill is unavailable, explicitly
  mark those items as out of scope and offer non-binding reference suggestions mapped to the code
  names.
- When adding code for naming purposes, keep members/fields minimal and aligned with existing
  peer code (e.g., matching methods on existing repositories), placing additional design ideas in
  separate suggestions. Keep non-naming design observations (such as where a function should live) to
  a single-line note.

Exit criterion: You can state the governing convention (existing or language default) in one line.

### Step 2: Determine Casing Style
- Open the language file using Decision Table A below and apply its per-kind casing, prefix, suffix,
  and acronym rules.
- For cross-language comparisons, consult `references/case-and-acronyms.md`.

### Step 3: Choose the Words
Verify in order using `references/principles.md`:
1. Does it express role and intent (not type or implementation)?
2. Does it avoid duplicating context (package, class, arguments, type)?
3. Does its length match its scope and visibility, with no vowel-dropped abbreviations?
4. Is it consistent with existing vocabulary/glossary (no competing words for the same concept)?
5. Is it unambiguous (units, range endpoints, negation, lookalike characters)?

### Step 4: Apply Kind-Specific Patterns
Use Decision Table B to open the relevant section of `references/patterns.md` (boolean, functions,
getters, conversions, mutating/non-mutating pairs, collections, constants, enums, interfaces,
exceptions, async, factories, tests, type parameters, unused variables, packages/files).

### Step 5: Verify and Output
- Run a final check against `references/review-checklist.md`.
- Format the response using the "Output Format" section below.

### Step 6: When Renaming
- First classify the impact scope: internal (within a module) vs. public API, serialized field,
  config key, or reflection/string-referenced name.
- For internal renames, apply via IDE/LSP rename or symbol-aware replacement, grep for string
  references, and run tests and type checks.
- For public renames, provide a migration path keeping the old name as a deprecated alias (see
  "Safe Renaming" in `references/review-checklist.md`).
- Do not rename identifiers outside the requested scope; list them as separate suggestions.

## Decision Table A: Language → Reference File

| Clues | Reference File |
|---|---|
| `.py`, `pyproject.toml` | `references/languages/python.md` |
| `.js`, `.mjs`, `.ts`, `.tsx`, `package.json` | `references/languages/javascript-typescript.md` |
| `.java`, `pom.xml`, `build.gradle` | `references/languages/java.md` |
| `.kt`, `.kts` | `references/languages/kotlin.md` |
| `.cs`, `.csproj` | `references/languages/csharp.md` |
| `.go`, `go.mod` | `references/languages/go.md` |
| `.rs`, `Cargo.toml` | `references/languages/rust.md` |
| `.c`, `.h`, `.cc`, `.cpp`, `.hpp` | `references/languages/c-cpp.md` |
| `.swift` | `references/languages/swift.md` |
| `.rb`, `Gemfile` | `references/languages/ruby.md` |
| `.php`, `composer.json` | `references/languages/php.md` |
| Other languages | Check the official style guide; if none exists, rely on `references/principles.md` and state so |

## Decision Table B: Identifier Kind → Section in `patterns.md`

| Target Kind | Section | Notable Cross-Language Differences |
|---|---|---|
| Holds or returns true/false | boolean | Ruby uses `tall?` (no `is_` prefix) |
| Simply returns a value | getter / properties | Go and Rust omit `Get`/`get_` |
| Converts type or representation | conversions | Rust's `as_`/`to_`/`into_` |
| Mutates in-place vs. returns new | mutating/non-mutating pairs | Swift `sort`/`sorted`, Ruby `!` |
| Interface, protocol, or trait | interface | C# requires `I`; Java/TS omit it; Go uses `-er` |
| Exceptions and errors | exceptions / errors | `Error` (Python/Go types), `Exception` (.NET), `ErrXxx` (Go vars) |
| Async methods | async | .NET uses `Async` suffix; others follow existing code |
| Constants and enums | constants / enums | Go uses `MaxSize` (not SCREAMING); Google C++ uses `kMaxSize` |
| Test functions and methods | tests | Formats vary by language and framework |
| Packages, modules, and files | packages / files | Avoid `util`/`common`/`helper` |

## Output Format

**New naming proposals**:
- For a single name: give 1 recommended name and 1–2 alternatives if helpful. For multiple names, use
  a table with columns `Target / Recommended / Alternatives / Rationale (Source)`.
- Where no convention exists (e.g., JS `Async` suffix), explicitly state "No convention; match
  existing code."

**Review / Rename**: Use the following table format. Severity follows `references/review-checklist.md`
(High / Medium / Low):

| Current Name | Suggestion | Rationale (Source) | Severity | Impact Scope |
|---|---|---|---|---|
| `getData` | `save_order` | Writes instead of reading (Linguistic Antipattern: "get" more than accessor); PEP 8 requires `snake_case` | High | 1 definition + callers (unverified) |

- Report only verified impact scope; if callers were not inspected, write "unverified" (never guess
  counts).
- Add a line-number column when multiple identifiers share the same name. When unsure between two
  severities, choose the higher one.
- Even when intent cannot be inferred from the file (e.g., `lst`, `flag`), do not leave the cell
  blank — provide an assumption-based suggestion tagged "(needs confirmation)" and document the
  assumption under deferred items.

**Common**:
- End with a short summary of "Convention Followed" and "Deferred Decisions & Assumptions (decisions
  for the user / assumptions made)".
- If asked to edit code, apply only the changes listed in the table and keep out-of-scope items as
  separate suggestions.

## What Not to Do

- Silently bulk-rename code to match a mainstream language guide while ignoring existing conventions
- Decide acronym or casing rules from memory (always consult the language file)
- Rename public APIs, serialized names, or config keys without a migration plan
- Declare a rename complete without checking string references (`getattr`, reflection, templates, DI
  config)
- Recommend embedding type names (`strName`, `userList`, redundant `IUserRepoImpl`)
- Push personal naming preferences without citing a convention or principle
- Decide DB column names or API JSON field names solely within this skill (delegate to
  `effective-rdb` / `web-api-design`)
