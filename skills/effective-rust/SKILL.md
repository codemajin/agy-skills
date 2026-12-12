---
name: effective-rust
description: >
  Applies the 35 guidelines from David Drysdale's "Effective Rust: 35 Specific Ways to Improve Your Rust Code" (O'Reilly, 2024)
  when designing, implementing, reviewing, or refactoring Rust code. Covers type-driven design, Option/Result combinators and ?,
  idiomatic Error types (thiserror/anyhow), conversions (From/Into/as), newtypes, builders, smart pointers, iterators,
  standard traits, RAII/Drop, generics vs. trait objects, lifetimes, borrow checker strategies, unsafe isolation, shared-state concurrency,
  panics vs. Results, reflection alternatives, avoiding over-optimization, semver, visibility, wildcard imports, re-exports,
  dependency graphs, Cargo features, doc comments, macros, Clippy, testing, tooling, CI, no_std, FFI, and bindgen.
  Use whenever writing, modifying, or reviewing .rs files, Cargo.toml, or build.rs, or making Rust-specific design decisions.
---

# effective-rust

This skill applies the 35 items from *Effective Rust* (David Drysdale, O'Reilly 2024 / free web edition at https://effective-rust.com/) as practical decision criteria for writing, modifying, and reviewing Rust code.

## Scope and Philosophy

- Following the tradition of *Effective C++*, this book presents **guidelines paired with their rationale**, not rigid rules. Understanding *why* a guideline exists lets you judge when an exception is warranted. When raising review findings or proposing changes, never stop at "violates Item N"—explain **why it is a problem** and **whether it applies in this context**.
- In Rust, things you truly must never do are forbidden by the compiler. As a result, the book has no "Never..." items; it focuses on code that **compiles, yet can be made more idiomatic, maintainable, and ergonomic**.
- The book covers synchronous Rust only; `async`-specific design is outside its scope. However, its guidance on type design, error handling, dependency management, and tooling still applies to async codebases.
- Language-agnostic design principles (SOLID / YAGNI / KISS / DRY) belong to a general coding-principles skill; combine both when applicable.

## How to Use This Skill

### When Writing or Modifying Code
1. Start from the **Six Core Attitudes** and the **Quick Decision Table** below.
2. Once written, scan the relevant chapters of the **35-Item Checklist**.
3. When uncertain about a trade-off, read the corresponding file in `references/` via `read_file` for details.

### When Reviewing Code
1. Inspect the code against the **35-Item Checklist**. Do not mechanically apply every item—focus on the items relevant to the code under review.
2. For each finding, consult the corresponding `references/` file as needed to verify the rationale.
3. Report findings using the **Review Output Format** below.

### When Advising on Design
1. If the question matches an entry in the **Quick Decision Table**, present that baseline criterion first.
2. Make context-dependent factors explicit (library vs. application, performance requirements, public vs. private API) and give a clear recommendation.

### Reference Map

| File | Contents | When to Read |
|---|---|---|
| [references/01-types.md](references/01-types.md) | Items 1–9: Data representation, behavior, `Option`/`Result`, `Error` types, conversions, newtypes, builders, references & smart pointers, iterators | Designing structs/enums, error handling, function signatures, loops |
| [references/02-traits.md](references/02-traits.md) | Items 10–13: Standard traits, `Drop` & RAII, generics vs. trait objects, default implementations | Choosing derives, trait design, operator overloading, resource management |
| [references/03-concepts.md](references/03-concepts.md) | Items 14–20: Lifetimes, borrow checker, `unsafe`, concurrency, panics, reflection, over-optimization | Resolving compiler errors, threading, evaluating `unwrap`, performance tuning |
| [references/04-dependencies.md](references/04-dependencies.md) | Items 21–26: Semver, visibility, wildcard imports, re-exports, dependency graph, features | Publishing libraries, editing `Cargo.toml`, evaluating API compatibility |
| [references/05-tooling.md](references/05-tooling.md) | Items 27–32: Documentation, macros, Clippy, testing, tooling ecosystem, CI | Doc comments, `macro_rules!`/proc macros, test layout, CI configuration |
| [references/06-beyond-std.md](references/06-beyond-std.md) | Items 33–35: `no_std`, FFI, `bindgen` | Embedded-friendly libraries, C/C++ interoperability |

## Six Core Attitudes

These principles run through the entire book. Return to them whenever an individual item feels ambiguous.

1. **Encode meaning in types and make invalid states unrepresentable** (Items 1, 2, 6)
   A comment saying "this field is only valid when X" is a sign to replace it with a data-carrying `enum`. Give meaning to bare `bool` parameters and raw `f64` values using `enum`s or newtypes.
2. **Represent failure in types and leave the policy to the caller** (Items 3, 4, 18)
   Fallible operations return `Result` and propagate errors with `?`. Deciding whether to `panic!` belongs to the code that owns `main`.
3. **Rely on machines, not human vigilance** (Items 11, 18, 29, 32, 35)
   Use RAII (`Drop`), Clippy, CI, and `bindgen`. Any plan that depends on "always being careful" eventually fails.
4. **Keep your options open** (Items 21, 22, 23, 24)
   Once something is public, you cannot retract it without a breaking change. Minimize visibility, avoid wildcard imports, and respect semver.
5. **Write straightforward code first; optimize only after measuring** (Items 9, 12, 14, 15, 20)
   Owned types, `.clone()`, and smart pointers are often simpler and far more maintainable than zero-copy designs tangled in lifetimes. Using `Rc<RefCell<T>>` or `Arc<Mutex<T>>` is not a defeat.
6. **Search for existing implementations before writing your own** (Items 4, 7, 16, 25, 35)
   Before writing `unsafe`, check `std` and crates.io (`thiserror`, `anyhow`, `derive_builder`, `bindgen`, `cxx`, etc.)—while keeping in mind that every dependency carries a cost.

## Quick Decision Table

Baseline answers for common either/or decisions. See the referenced items for nuances and exceptions.

| Decision | Guideline | Items |
|---|---|---|
| Error type (library) | Define an `enum` preserving underlying error types, implement `Error`, and provide `From` conversions from each sub-error. Generate boilerplate with `thiserror`. Do not expose `anyhow` in public APIs. | 4, 24 |
| Error type (application) | Use `anyhow::Error` to handle errors uniformly across many libraries. | 4 |
| `Option` vs. `Result` | Use `Result` when failure conveys useful diagnostic information. Use `Option` when absence is not an error (e.g., first element of an empty slice). | 3 |
| `match` vs. combinators | Use `map` / `and_then` / `ok_or` / `map_err` to shape values for `?`. Use `.as_ref()` for `&Option<T>`. | 3 |
| `Result` vs. `panic!` | Libraries return `Result`. Panicking is acceptable when you own `main`, on internal invariant violations (bugs), or as a documented panicking counterpart paired with a `Result`-returning API (document under `# Panics`). | 18 |
| When is `unwrap()` acceptable? | Tests, application-layer code close to `main`, mutex poisoning (`.lock().unwrap()`), or when an invariant guarantees success (prefer `expect("reason")`). | 3, 17, 18, 30 |
| `bool` vs. `enum` vs. newtype | Use a newtype if the concept will always be binary; use an `enum` if more variants may emerge. Avoid 2+ `bool` parameters. | 1, 6 |
| `type` alias vs. newtype | Use a newtype to prevent accidental mix-ups (`type` aliases are only documentation). | 6 |
| `From` vs. `Into` | Implement `From`; write `Into` in trait bounds. For fallible conversions, implement only `TryFrom`. | 5 |
| `as` vs. `from` / `into` | Prefer `from` / `into`. Use `as` only when exact C-like cast semantics are required. | 5 |
| Generics vs. trait objects | Default to generics. Choose trait objects for heterogeneous collections, when code size or compile time becomes an issue, or when types are unknown until runtime (dynamic loading). Measure before using performance as a reason. | 12 |
| Borrow vs. own in structs | Data structures should generally own their contents; storing references makes lifetimes infectious. | 14, 20 |
| Shared ownership / mutability | `Rc<RefCell<T>>` (single-threaded), `Arc<Mutex<T>>` (multi-threaded; `RwLock` if read-heavy). Use `Weak` for back-links. Consider indices for graph structures. | 8, 15, 20 |
| Loop vs. iterator | Use iterators for traversal, filtering, mapping, and aggregation. Keep explicit loops when the body is large, has multiple early returns, or feels forced as an iterator chain. | 9 |
| Macro vs. generics | Same code across multiple types → generics. Same *structure* repeated across multiple places → macro. | 28 |
| Thread coordination | Prefer channels (`std::sync::mpsc`) to avoid shared state. When sharing state, keep mutually consistent data under a single lock. | 17 |
| Implement `Copy`? | Consider implementing `Copy` if bitwise copying is valid and fast (e.g., fieldless enums). Otherwise do not. | 10, 20 |
| Clippy warning looks like a false positive | A small refactoring is usually cheaper than arguing with Clippy. If suppressing, record the reason. Keep warnings at zero either way. | 29 |

## 35-Item Checklist

Use this checklist after writing code or during code review. Details live in the corresponding `references/` files.

### Chapter 1: Types → [references/01-types.md](references/01-types.md)
- [ ] **Item 1**: Are invalid states unrepresentable in the type system? Are there comments saying "only valid when X", sentinel values (`-1`, empty string for "none"), or multiple `bool` parameters?
- [ ] **Item 2**: Do closure parameters use the most general `Fn*` trait possible (`FnOnce` if called at most once)? Are marker traits used for guarantees not expressible in method signatures?
- [ ] **Item 3**: Can verbose `match` expressions on `Option` / `Result` be replaced with combinators and `?`?
- [ ] **Item 4**: Do custom error types implement `std::error::Error`? Are `enum` + `thiserror` (libraries) and `anyhow` (applications) used appropriately instead of raw `String` errors?
- [ ] **Item 5**: Is `From` implemented rather than `Into`? Are fallible conversions implemented via `TryFrom`? Are unnecessary `as` casts eliminated?
- [ ] **Item 6**: Are values with the same underlying type but different units or semantics (e.g., meters vs. feet as `f64`) distinguished via newtypes? Can a newtype work around the orphan rule?
- [ ] **Item 7**: Do types with many optional fields provide `Default` or a builder?
- [ ] **Item 8**: Do functions accept `&[T]` / `&str` rather than `&Vec<T>` / `&String`? Does the chosen smart pointer match the required semantics (ownership, sharing, interior mutability, thread safety)?
- [ ] **Item 9**: Can simple traversal/transform/aggregation loops be expressed with iterators? Are iterators of `Result` collected via `collect::<Result<Vec<_>, _>>()`?

### Chapter 2: Traits → [references/02-traits.md](references/02-traits.md)
- [ ] **Item 10**: Do public types implement `Debug`? If `PartialEq` is implemented (without floats), is `Eq` also implemented, and are `Eq` and `Hash` consistent? Is `Display` user-facing and `Debug` programmer-facing? Are overloaded operators provided as a consistent set?
- [ ] **Item 11**: Are resources requiring cleanup (files, locks, FFI memory) managed with `Drop`? If cleanup can fail, is there a separate `Result`-returning `close`/`release` method? Are lock scopes tightly bounded with `{}`?
- [ ] **Item 12**: Is the choice between generics and trait objects justified? Are traits intended for `dyn` object-safe (using `where Self: Sized` where needed)?
- [ ] **Item 13**: Are required trait methods minimized, with convenience methods provided as default implementations?

### Chapter 3: Concepts → [references/03-concepts.md](references/03-concepts.md)
- [ ] **Item 14**: Are there structs with unnecessary lifetime parameters that could own their data instead? Are named lifetimes used where anonymous `'_` suffices?
- [ ] **Item 15**: Are there awkward `.clone()` calls or `unsafe` blocks solely to silence borrow checker errors when scope adjustments, indices, `std::mem::take`/`replace`, or smart pointers would solve the problem cleanly? Are self-referential structs being attempted?
- [ ] **Item 16**: Is `unsafe` truly necessary (nothing safe in `std` or crates.io)? If required, is it isolated in a thin safe wrapper, minimized in scope, documented with `// SAFETY:` comments explaining invariants, and checked with Miri?
- [ ] **Item 17**: Could channels replace shared state? Are closures called while holding a lock? Is a `MutexGuard` returned to callers? Is mutually consistent data split across separate locks?
- [ ] **Item 18**: Are `unwrap()`, `expect()`, `panic!()`, `unreachable!()`, fallible `slice[i]`, or divisions by zero justified in library code? Do panicking public functions have a `# Panics` doc section? Are panics prevented from unwinding across FFI boundaries?
- [ ] **Item 19**: Is `Any` / `TypeId` / `type_name` used for runtime type branching where traits or derive macros would be cleaner?
- [ ] **Item 20**: Is unmeasured optimization (complex zero-copy lifetimes, awkward pass-by-reference for non-`Copy` types) sacrificing ergonomics and maintainability?

### Chapter 4: Dependencies → [references/04-dependencies.md](references/04-dependencies.md)
- [ ] **Item 21**: Do public API changes follow semver (adding enum variants, adding trait methods without defaults, narrowing visibility, incompatible behavior changes)? Is `#[non_exhaustive]` applied where appropriate?
- [ ] **Item 22**: Is `pub` truly needed, or is `pub(crate)` enough? Are struct fields private?
- [ ] **Item 23**: Are there wildcard imports (`use foo::*`) from external crates (other than preludes and `use super::*` in unit tests)?
- [ ] **Item 24**: If types from a dependency appear in the public API, is that dependency (or those types) re-exported with `pub use`?
- [ ] **Item 25**: Are dependency versions specified as semver-compatible ranges (e.g., `"1.4"`) rather than `"*"` or `"=1.2.3"`? Is each dependency worth its cost? Do applications commit `Cargo.lock`?
- [ ] **Item 26**: Are Cargo features additive (no subtractive features like `no_std`)? Are public struct fields or trait methods gated behind features? Do feature names avoid colliding with dependency names?

### Chapter 5: Tooling → [references/05-tooling.md](references/05-tooling.md)
- [ ] **Item 27**: Do public APIs have doc comments with `# Panics`, `# Errors`, `# Safety`, and `# Examples` where relevant? Do comments avoid restating what is obvious from the code, and use intra-doc links on identifiers?
- [ ] **Item 28**: Could a macro be replaced by generics or functions? Do macros avoid hidden `return`s, implicit reference insertion, and multiple argument evaluation?
- [ ] **Item 29**: Does `cargo clippy` pass with zero warnings? Are any suppressions justified?
- [ ] **Item 30**: Beyond unit tests, are integration tests, doc tests, and examples present? Do examples use `?` instead of `unwrap()`? Are fuzz tests (for untrusted input) and benchmarks (for performance-critical code) included? Do bug fixes include regression tests?
- [ ] **Item 31**: Are ecosystem tools (`cargo fmt`, `cargo clippy`, `cargo doc`, `cargo deny`, `cargo udeps`, Miri) used where valuable?
- [ ] **Item 32**: Does CI pin the toolchain (`rust-toolchain.toml`) and verify builds, all test types, Clippy (`-Dwarnings`), `fmt --check`, docs, feature combinations, MSRV, and `no_std` builds? Is CI kept green at all times?

### Chapter 6: Beyond Standard Rust → [references/06-beyond-std.md](references/06-beyond-std.md)
- [ ] **Item 33**: Can library code support `no_std` (optionally with `alloc`)? If so, does it use an additive `std` feature and verify `no_std` builds in CI?
- [ ] **Item 34**: Is `unsafe` FFI code encapsulated in safe wrappers? Does it use `#[repr(C)]`, fixed-size integer types, and `CString`/`CStr`? Do allocation and deallocation happen on the same side of the boundary? Are panics caught before crossing FFI? Are exported symbols prefixed?
- [ ] **Item 35**: Are non-trivial C bindings generated with `bindgen` rather than hand-written? For C++, has `cxx` been considered?

## Review Output Format

Report findings in descending order of severity using the template below. Omit items that do not apply.

```markdown
### [Severity: High/Medium/Low] Brief summary of the finding (Item N: Item Title)
- **Location**: `path/to/file.rs:line`
- **Issue**: What is happening and why it is a problem (rationale from the book)
- **Suggestion**: Concrete fix with a code example
- **Exception Check**: Any context-specific reason why breaking the guideline might be acceptable here
```

Severity guidelines:
- **High**: Correctness or safety (library panics, undocumented `unsafe` invariants, panics crossing FFI, lock designs that risk data inconsistency or deadlock, semver breakage).
- **Medium**: API ergonomics or maintainability (error type design, `bool` parameters, excessive `pub`, wildcard imports, Clippy warnings).
- **Low**: Idioms and style (replacing `match` with combinators, loops with iterators, improving doc comments).

Conclude by noting what the code already does well (where it aligns with the book's recommendations) so the author knows what to preserve.

## Post-Publication Rust Updates

The book targets rustc 1.70 / Rust 2018 edition (published April 2024). Check the project's edition and MSRV and prefer these newer idioms when available:

- **Rust 2024 edition (1.85)**: `unsafe_op_in_unsafe_fn` warns by default (standardizing Item 16's recommendation). `extern` blocks require `unsafe extern "C" { ... }`, and exports use `#[unsafe(no_mangle)]` (Item 34).
- **`core::error::Error` (1.81)**: The `Error` trait is available in `no_std` (superseding the note in Items 4 and 33 that `Error` is `std`-only).
- **`std::sync::OnceLock` (1.70) and `std::sync::LazyLock` / `std::cell::LazyCell` (1.80)**: Standard library types eliminate most needs for `once_cell` or `lazy_static` (Items 16, 25).
- **Trait upcasting (1.86)**: `&dyn Sub` can be upcast to `&dyn Super` (anticipated in Item 19). Item 19's core point—that `Any` cannot query arbitrary implemented traits—remains unchanged.
- **`#[expect(lint)]` (1.81)**: Prefer `#[expect]` over `#[allow]` when suppressing lints so obsolete suppressions trigger a warning (Item 29).
- **Cargo `dep:` syntax (1.60)**: Prevents optional dependencies from implicitly creating features of the same name (Item 26).
- **MSRV-aware resolver (`resolver = "3"`, default in 2024 edition)**: Prefers dependency versions compatible with `rust-version` (Items 21, 25).
