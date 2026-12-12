# Chapter 5: Tooling — Items 27–32

Tools beyond the compiler that keep a Rust codebase healthy: documentation, macros, Clippy, testing, ecosystem tools, and CI.

---

## Item 27: Document Public Interfaces

**Key Points**
- `///` documents the following item; `//!` documents the enclosing item (crate or module). Written in Markdown and rendered to HTML by `rustdoc`.
- **Document all public API items.** Enable `#![warn(missing_docs)]` to catch omissions.
- Conventional sections:
  - `# Examples`: Show non-obvious usage (compiled and run as doc tests, Item 30).
  - `# Panics`: Conditions that cause a panic and how to avoid them.
  - `# Errors`: What error variants are returned and why.
  - `# Safety`: Invariants the caller must uphold when calling an `unsafe` function.
- **Wrap identifiers in backticks and use intra-doc links (`[`SomeType`]`)** for effortless navigation.
- Tooling:
  - Inspect rendered output with `cargo doc --open` (`--no-deps` for your crate only).
  - Enable `rustdoc::broken_intra_doc_links` and related lints.
  - Check doc generation and broken links in CI.
- Additional documentation venues: `examples/`, module-level overviews, and `README.md`. Published crates are hosted automatically on docs.rs.
- **What NOT to write**: **Do not repeat what is obvious from the code, signature, or types.** Assume the reader knows Rust; redundant prose drifts out of sync during refactoring.
- **What TO write**: **Non-obvious details**—preconditions, invariants, panics, error conditions, and anything that might surprise a caller. If you cannot obey the Principle of Least Astonishment, at least document the surprise.
- "Program in the future tense": leave breadcrumbs for future maintainers (e.g., TODOs linked to issues).

**Things to Remember**
- Add doc comments to public API elements.
- Document aspects not obvious from the code itself (such as panic and safety conditions).
- Do not restate what is already obvious from the code.
- Add cross-references and highlight identifiers for easy navigation.

---

## Item 28: Use Macros Judiciously

**Key Points**

### Declarative Macros (`macro_rules!`)
- Unlike the C preprocessor, Rust macros operate on token trees and are hygienic.
- Scoping differs from regular items (must be defined before use; `#[macro_export]` hoists to the crate root).
- Watch out: macros splice code directly at the call site. A macro like `square!(x)` that implicitly takes `&mut`, evaluates arguments multiple times, or hides a `return` (non-local control flow) violates normal Rust intuition.
- **Prefer macros that behave like ordinary Rust** (unless unusual control flow is the macro's explicit purpose).
- Formatting macros (`format!`, `println!`, `write!`) are type-checked at compile time. **If you write a similar macro, match standard format syntax** (as the `log` crate does).

### Procedural Macros (Proc Macros)
- Three kinds: function-like (`my_macro!(...)`), attribute (`#[my_attr]`), and derive (`#[derive(MyTrait)]`). Must live in a separate crate.
- Commonly built with `syn` (parsing) and `quote` (code generation).
- Derive macros only *add* code alongside a type definition; they do not modify it. They can accept helper attributes.

### When to Use Macros
- **Primary reason: eliminating repetition**, especially repetition that would otherwise have to be kept in sync manually.
  - **Same logic across multiple types → generics with trait bounds.**
  - **Same *structure* repeated across multiple places → macro.**
- Keep related definitions in one place instead of scattered across files (e.g., HTTP status code tables).
- Things functions cannot do: variadic arguments, call-site metadata (`file!()`, `line!()`), compile-time string concatenation (`concat!`).

### Drawbacks of Macros
- Harder to read; weaker IDE completion and analysis; compiler errors can be obscure (inspect expansions with `cargo-expand`).
- Code bloat (duplicated at each expansion site).
- Proc macros execute arbitrary code at build time (Item 25).

### Advice
- **Make macro syntax either look just like ordinary Rust or look unmistakably different**—avoid confusing middle ground.
- **Avoid implicitly inserting references**: prefer `my_macro!(&list)` over `my_macro!(list)`.
- **Avoid hidden non-local control flow** (`return`, `break`, etc.).
- When generating code per struct field or enum variant, **prefer a derive macro over a proc macro that generates the type itself**—it is more idiomatic and readable.

---

## Item 29: Listen to Clippy

**Key Points**
- `cargo clippy` checks correctness, idioms/style, complexity, performance, and readability.
- Every warning links to an explanation page—**read the rationale and decide whether it applies to your code**.
- Genuine false positives can be silenced with `#[allow(clippy::lint_name)]` (or `#[expect(...)]` on Rust 1.81+) at the item or crate level. However, **a small refactoring is usually cheaper than debating a false positive**.
- **Whether by fixing or suppressing, keep Clippy warnings at zero** so new warnings from code changes or Clippy upgrades stand out immediately.
- **Enforce Clippy in CI** (`cargo clippy -- -Dwarnings`).
- Especially valuable while learning Rust idioms and pitfalls.
- Many items in this book have corresponding Clippy lints:
  - Item 1: multiple `bool` parameters or struct fields (`fn_params_excessive_bools`, `struct_excessive_bools`).
  - Item 3: unnecessary `Result` → `Option` conversions, opportunities for `unwrap_or_default`, missed error propagation.
  - Item 5: implementing `Into` instead of `From` (`from_over_into`); opt-in `as` cast lints (replaceable with `from`, truncation, wrapping, precision loss, sign loss, general `as` usage).
  - Item 8: redundant indirection (boxing heap collections, collections of `Box`, references to `Box`).
  - Item 9: vast set of lints simplifying iterator chains.
  - Item 10: `Ord`/`PartialOrd` consistency, redundant `PartialEq::ne`, `Hash`/`Eq` consistency, `Copy`/`Clone` consistency.
  - Item 18: opt-in panic lints (`unwrap_used`, `expect_used`, `panic`).
  - Item 21: wildcard version dependencies (`wildcard_dependencies`).
  - Item 23: wildcard imports (`wildcard_imports`).
  - Items 24 / 25: duplicate crate versions in dependency graph (`multiple_crate_versions`).
  - Item 26: negative feature names like `"no_std"` (`negative_feature_names`), redundant feature names duplicating optional dependencies (`redundant_feature_names`).
  - Item 27: missing `# Panics` or `# Safety` doc sections (`missing_panics_doc`, `missing_safety_doc`).
- Reading through opt-in lint groups (`pedantic`, `restriction`, `nursery`) is a great learning exercise.

---

## Item 30: Write More Than Unit Tests

**Key Points**

| Test Type | Location | Purpose | Command |
|---|---|---|---|
| Unit tests | `#[cfg(test)] mod tests` in the same file | Thorough testing including private internals | `cargo test` |
| Integration tests | `tests/` directory | Testing the public API as an external crate | `cargo test` |
| Doc tests | Code blocks in doc comments | Illustrating individual public API items | `cargo test` |
| Examples | `examples/` directory | End-to-end programs showcasing the public API | `cargo test --examples` / `cargo run --example <name>` |
| Benchmarks | `benches/` directory | Measuring and tracking performance | `cargo bench` (use `criterion` on stable) |
| Fuzzing | Separate crate created by `cargo fuzz` | Resilience against untrusted inputs | `cargo fuzz` (run continuously) |

- Unit tests: `use super::*` is an accepted exception to Item 23. Panicking via `unwrap()` / `expect()` / `assert_eq!` is fine in tests (Item 18 does not apply to tests). Use `#[should_panic]` to test expected panics.
- Integration tests exercise only the public API, doubling as an ergonomics check from a user's perspective.
- Running doc tests in CI keeps documentation examples synchronized with the real API.
- **Write examples differently from tests because users copy-paste them**: avoid `unwrap()`, have `main()` return `Result<(), Box<dyn Error>>`, and use `?`.
- Benchmarks: optimizers can eliminate unused computations and produce misleadingly fast results—use `std::hint::black_box` and inspect generated assembly with Godbolt.
- Fuzzing: **if your code processes attacker-controlled input, fuzz it.** Because fuzzing is compute-intensive, decide when and how long to run it (e.g., time-boxed runs, pre-release, or dedicated continuous fuzzing).

**General Testing Advice**
- Run all test types (except fuzzing) on every change in CI.
- **When fixing a bug, write a failing reproduction test first.**
- Test all valid feature combinations (Item 26).
- Test platform-specific code (`#[cfg(target_os = "windows")]`, etc.) on every target platform.
- Exclude bulky test fixtures from published crates (`exclude` in `Cargo.toml` or a separate test crate).

**Things to Remember**
- Write unit tests for thorough coverage including internals (`cargo test`).
- Write integration tests to verify the public API (`cargo test`).
- Write doc tests to demonstrate individual public API items (`cargo test`).
- Write example programs to show how the public API fits together (`cargo test --examples` / `cargo run --example <name>`).
- Write benchmarks when performance matters (`cargo bench`).
- Write fuzz tests if exposed to untrusted input (`cargo fuzz`).

---

## Item 31: Take Advantage of the Tooling Ecosystem

**Key Points**
- Essentials: `cargo`, `rustup`, IDE / `rust-analyzer`, Rust Playground, standard library docs.
- Built-in Cargo subcommands:
  - `cargo fmt` (formatting), `cargo check` (fast type-check without codegen), `cargo clippy` (linting, Item 29), `cargo doc` (Item 27), `cargo bench` (Item 30), `cargo update` (update within semver ranges, Item 21), `cargo tree` (Item 25), `cargo metadata` (foundation for other tools).
- Third-party tools:
  - `cargo-udeps` (unused dependencies), `cargo-deny` (licenses, duplicates, advisories), `cargo-semver-checks` (semver breakage detection), `cargo-expand` (macro expansion), `cargo-fuzz` (fuzzing), `criterion` (benchmarking), `cargo-tarpaulin` (coverage), `bindgen` (FFI, Item 35), Miri (`unsafe` UB detection, Item 16), Godbolt Compiler Explorer (generated assembly), Dependabot (dependency updates).
- Any specific tool list is subjective and ages quickly—what matters is **actively exploring the ecosystem**.
- **Integrate continuously useful tools into CI** (Item 32).

---

## Item 32: Set Up a CI System

**Key Points**

### CI Steps
- Core: build and test—must be **clean, fast, deterministic, and free of false positives**.
- **Pin the toolchain version with `rust-toolchain.toml`** (floating channels like `stable` cause unexpected breakage on new releases). Treat toolchain upgrades as deliberate, separate changes.
- Builds:
  - Build all valid feature combinations (Item 26).
  - Cross-build for a `no_std` target (e.g., `thumbv6m-none-eabi`) if applicable (Item 33).
  - Build and test against your declared MSRV (Item 21).
- Tests: run every test category (explicitly include examples and other targets omitted by plain `cargo test`, Item 30).
- Quality checks:
  - `cargo clippy -- -Dwarnings` (Item 29)
  - `cargo doc` to verify docs build with no broken links (Item 27)
  - `cargo-udeps`, `cargo-deny` (Item 25)
  - `cargo fmt --check` (Item 31)
- Metrics: coverage (`cargo-tarpaulin`), binary size, benchmarks.
- **Include a step that builds without `Cargo.lock`** to verify compatibility with the latest semver-compatible dependencies.
- If the project handles credentials or keys, add a secret-scanning step.
- Simple shell scripts outside Cargo are also effective for enforcing project-specific conventions.
- Study CI configs from mature open-source Rust projects.

### CI Principles
- **First principle: do not waste humans' time.** Slow or flaky CI drives developers to work around it.
- Make CI checks easy to run locally so reviewers never see issues CI can catch; integrate formatting/linting into editors so unformatted code never hits disk.
- **Never tolerate "that test always fails."** Once broken tests are normalized, real regressions hide in the noise. Invest the effort to stay 100% green.
- Add a reproduction test for every bug fix and run it in CI (Item 30).

### Public CI
- Open-source repositories can use free CI such as GitHub Actions.
- Reusable CI scripts double as verified onboarding instructions for fresh environments.
- Mitigate abuse and supply-chain attacks (cryptomining, token theft):
  - Restrict automatic runs to known collaborators; require manual approval for first-time contributors.
  - Pin external actions/scripts to specific versions, ideally full commit hashes.
  - Carefully audit any step requiring write or elevated permissions.
