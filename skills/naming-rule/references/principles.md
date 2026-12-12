# Language-Agnostic Naming Principles

## Contents
1. Name by Role and Intent
2. Avoid Context Duplication and Type Encoding
3. Scale Length to Scope and Visibility
4. Abbreviations
5. Consistency and Vocabulary (Glossary)
6. Unambiguous Names (Units, Ranges, Negation, Lookalikes)
7. Name–Behavior Alignment (Linguistic Antipatterns)
8. Low-Information Words
9. Identifier Language (English / Romanization)
10. Supporting Research

## 1. Name by Role and Intent
- A name should communicate why something exists, what it does, and how it is used. A name that
  requires an explanatory comment is a candidate for renaming (Clean Code, Ch. 2: Intention-Revealing
  Names).
- Make clarity at the call site the final test (Swift: "Clarity at the point of use", "Clarity is
  more important than brevity").
- Name by role rather than type (Swift): use `customerName` and `invoice`, not `string`, `data`, or
  `obj`.
- Examples: `d = 150` → `delay_days = 150`, `calc(x, y)` → `distance(from, to)`.

## 2. Avoid Context Duplication and Type Encoding
| Bad | Good | Reason / Source |
|---|---|---|
| `userList`, `carArray` | `users`, `cars` | Collections use plural of their elements (MDN, Go Decisions) |
| `numUsers`, `usersInt` | `userCount` | Do not encode types in names (Go Decisions, C++ Core Guidelines NL.5) |
| `nameString` | `name` | Same; qualify only when two representations coexist (`ageString` & `age`, `limitRaw` & `limit`) |
| `widget.NewWidget` | `widget.New` | Package name repetition (Go Decisions: Repetition) |
| `Project.ProjectName()` | `Project.Name()` | Type name repetition |
| `strName`, `bFlag` | `name`, meaningful boolean name | Systems Hungarian prohibited (.NET, MDN, Linux kernel) |
| `myCar`, `theUser` | `car`, `user` | Unnecessary articles/possessives (MDN) |
| `removeElement(member)` | `remove(member)` | Needless words (Swift: Omit needless words) |
- Meaning that the type system does not express (units, unvalidated/escaped status) may be encoded
  in the name (`timeout_ms`, `unsafe_html`), though expressing it via types (newtypes, branded
  types) is even stronger when practical.

## 3. Scale Length to Scope and Visibility
- Go Decisions: Name length should be "proportional to scope size and inversely proportional to
  frequency of use." C++ Core Guidelines NL.7, Google C++, and the Linux kernel guide share this
  principle.
| Scope | Guideline | Examples |
|---|---|---|
| Few-line loop / lambda | 1 letter or idiomatic short name ok | `i`, `j`, `x`, `y`, `k, v`, Go `r`/`w`, type param `T` |
| Within a function (~20 lines) | 1–2 words | `total`, `retryCount` |
| Cross-function / fields | 2–3 words conveying role | `pendingOrders`, `lastSyncedAt` |
| Exported / global | Self-explanatory without context | `DefaultRetryPolicy`, `max_upload_size_bytes` |
- Google TS allows short names for scopes of ~10 lines or fewer. Treat line counts as guidelines,
  not rigid cutoffs.
- Overly long names often signal context duplication (Section 2).

## 4. Abbreviations
- Never drop letters to form ad-hoc abbreviations: `cstmrId` → `customerId`, `calcTtl` →
  `calculateTotal`, `Sbx` → `Sandbox`, `acclmtr` → `accelerometer` (Google C++/TS, Go Decisions,
  MDN).
- Acceptable abbreviations: those widely known outside the domain (`id`, `url`, `html`, `http`,
  `db`, `io`, `max`, `min`), and established language idioms (`ctx`, `err`, `req`/`res` when standard
  in that language/project). Google C++'s rule of thumb: "well-known enough to be on Wikipedia."
- .NET is stricter: "Do not use abbreviations or contractions as part of identifier names"
  (`GetWindow`, not `GetWin`).

## 5. Consistency and Vocabulary (Glossary)
- Use one word per concept, and different words for different concepts (Clean Code: Avoid
  Disinformation / Make Meaningful Distinctions). If `fetchUser`, `getAccount`, and `loadCustomer`
  do the same thing, unify them.
- Use symmetric verb pairs: `open`/`close`, `start`/`stop`, `begin`/`end`, `add`/`remove`,
  `insert`/`delete`, `create`/`destroy`, `show`/`hide`, `acquire`/`release`, `push`/`pop`,
  `get`/`set`.
- Keep word order consistent (Rust C-WORD-ORDER: standardize on `ParseAddrError`-style ordering).
- Avoid meaningless distinctions like `data`/`info` or `Data1`/`Data2`.
- For domain terms, follow existing translations in the codebase; if none exist, propose a glossary
  (domain term, English identifier, description).

## 6. Unambiguous Names
| Situation | Recommended | Avoid |
|---|---|---|
| Upper / lower bounds | `max_items`, `min_age` | `limit` (ambiguous whether `<` or `<=`) |
| Inclusive range | `first`/`last` | Ambiguous `start`/`end` |
| Half-open range | `begin`/`end`, `start`/`stop` (like Python `range`) | — |
| Quantities, durations, sizes | `timeout_ms`, `size_bytes`, `max_chars`, `delay_secs` | `timeout`, `size`, `max_length` (bytes or chars?) |
| Booleans | Affirmative `use_ssl`, `isEnabled` | `disable_ssl`, `isNotEnabled` (causes double negatives) |
| Lookalikes | `L`, `count` | `l`, `O`, `I` (PEP 8); visually similar spellings like `rn`/`m` (NL.19) |
| Timestamps | Consistent suffix like `created_at` (timestamp) vs. `created_on` (date) | Ambiguous `date` (unclear type/timezone) |
- Sources: *The Art of Readable Code* (`max_`/`min_`, `first`/`last`, `begin`/`end`, units,
  negation), PEP 8, C++ Core Guidelines NL.19.
- Prefer inclusive terminology: `primary`/`replica`, `allowlist`/`denylist` (Google C++ Style).

## 7. Name–Behavior Alignment (Linguistic Antipatterns)
| What the Name Promises | Mismatch Example | Fix |
|---|---|---|
| `get`/`getX`: cheaply returns a value | DB writes, network I/O, state mutation | Rename to `load`/`fetch`/`compute`/`save` or separate side effects (Go: use `Fetch`/`Compute` when expensive) |
| `is`/`has`/`can`: returns bool | Returns non-bool or mutates state | Fix the name or the return value |
| `set`: sets value, returns nothing | Returns a value or mutates unrelated state | Rename or split |
| `validate`/`check`: inspects only | Normalizes or persists values | Split into `normalize` / `validate_and_save` |
| Singular name | Returns a collection | Make it plural |
| `toX`/`asX`: converts | Destructively mutates argument | Use `intoX` (Rust) or a distinct name |
- Source: Arnaoudova et al., *Linguistic Antipatterns* (EMSE 2016).

## 8. Low-Information Words
- Packages/modules: `util`, `utils`, `common`, `helper(s)`, `misc`, `base`, `model`, `types`,
  `interfaces`, `api` do not describe contents (Go Decisions / Code Review Comments). Name after
  what it provides (e.g., `textwrap` instead of `stringutil`).
- Classes: `Manager`, `Wrapper`, `Processor`, `Handler`, `Data`, `Info`, `Object` often signal
  unclear responsibility (Kotlin conventions specifically call out `Manager`/`Wrapper`). If you can
  state what it manages, use that word — except for established framework role names (`HttpHandler`,
  `EventHandler`).
- Do not append `Ex`, `2`, or `New` to revised versions (.NET).

## 9. Identifier Language
- Write identifiers in English (Ruby Style Guide: "Name identifiers in English"). Avoid romanized
  non-English words (e.g., `kingaku` instead of `amount`).
- For domain-specific terms without an obvious English equivalent, follow existing codebase usage.
  If none exists, propose English candidates and a glossary for the user to confirm (acknowledging
  that some teams intentionally use romanized or non-ASCII domain identifiers).
- Fix spelling errors (`recieve` → `receive`), as typos hinder English readers and code search.

## 10. Supporting Research
- Hofmeister et al. (SANER 2017 / EMSE 2019): Full-word identifiers lead to ~20% faster defect
  detection than abbreviations or single letters; meaning matters more than brevity.
- Feitelson et al. (2021): Two developers rarely pick the same name independently → aligning with a
  glossary and existing vocabulary has high payoff. (2023 reanalysis: wider-scope variables tend to
  have longer names.)
- Binkley et al. (2012), Sharif & Maletic (2010): No accuracy difference between `camelCase` and
  `snake_case` → choose casing purely by language convention and consistency.
