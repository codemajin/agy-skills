# Rust Naming (Rust API Guidelines / RFC 430)

Sources: https://rust-lang.github.io/api-guidelines/naming.html / rustc lint: https://doc.rust-lang.org/stable/nightly-rustc/rustc_lint/nonstandard_style/static.NON_SNAKE_CASE.html

## Casing (C-CASE)
| Kind | Form | Examples |
|---|---|---|
| Type, trait, enum variant, type param | UpperCamelCase | `HashMap`, `Iterator`, `Some`, `T` |
| Module, function, method, local variable, macro | snake_case | `read_to_string`, `vec!` |
| `static`, `const` | SCREAMING_SNAKE_CASE | `MAX_SIZE` |
| Lifetime | Short lowercase | `'a`, `'de`, `'src` |
| Crate | Convention is "unclear"; do not suffix with `-rs` or `-rust` | |

## Acronyms
- Treat as a single word in `UpperCamelCase`: `Uuid` (not `UUID`), `Usize`, `Stdin` (not `StdIn`).
- Lowercase in `snake_case`: `is_xid_start`. Single-letter words appear only at the end: `btree_map`
  (not `b_tree_map`), `PI_2` (not `PI2`).

## Conversions (C-CONV)
| Prefix | Cost | Ownership | Examples |
|---|---|---|---|
| `as_` | Free | Borrowed → Borrowed | `str::as_bytes()` |
| `to_` | Expensive | Borrowed → Borrowed/Owned, or `Copy` Owned → Owned | `str::to_lowercase()`, `f64::to_radians()` |
| `into_` | Variable | Owned → Owned (consumes) | `String::into_bytes()`, `BufReader::into_inner()` |
- `as_` and `into_` decrease abstraction level; `to_` stays at the same abstraction level. Using
  `as_` for an expensive conversion (calling `Path::to_str` `as_str`) or `into_` when not consuming
  is wrong.
- Place `mut` matching the return type's word order: `as_mut_slice` (not `as_slice_mut`). Wrappers
  return their inner value via `into_inner()`.

## Getters (C-GETTER)
- Omit `get_`: `first()` / `first_mut()` (not `get_first`). Use `get` only when there is a single
  obvious item (`Cell::get`). Variants skipping runtime checks use `_unchecked` (`get_unchecked`).
- The line between getter and conversion (e.g., `TempDir::path`) can be subtle — follow stdlib
  precedent.

## Iterators (C-ITER, C-ITER-TY)
- Collection methods are `iter`, `iter_mut`, `into_iter`; their return types are `Iter`, `IterMut`,
  `IntoIter`. Match the iterator type name to its producing method (`keys` → `Keys`).

## Other Rules
- Do not prefix feature names with `use-` or `with-` (`std`, not `use-std`). Keep features additive
  (avoid `no-abc`) (C-FEATURE).
- Keep word order consistent (C-WORD-ORDER): error types use Verb-Object-Error (`ParseIntError`,
  `ParseAddrError`).
- Constructors use `new`; alternate constructors use `with_capacity`, etc. (stdlib convention).
- Unused variables: `_` or `_name`.

## Tooling
- rustc lints `non_snake_case` (variables, functions, methods, lifetimes, modules),
  `non_camel_case_types` (types, variants, traits, type params), and `non_upper_case_globals` warn
  by default.
