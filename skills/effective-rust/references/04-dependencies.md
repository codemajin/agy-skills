# Chapter 4: Dependencies — Items 21–26

Cargo and crates.io make adding dependencies effortless, which introduces subtle pitfalls around semver, visibility, dependency graphs, and features.

---

## Item 21: Understand What Semantic Versioning Promises

**Key Points**

### Semver Basics
- `MAJOR.MINOR.PATCH`: breaking API changes → `MAJOR`; backward-compatible additions → `MINOR`; backward-compatible bug fixes → `PATCH`.
- **`0.y.z` is initial development** where anything may change. Cargo treats the `y` in `0.y.z` as the effective major version.

### For Crate Authors
- Examples of breaking changes: removing or renaming public items, narrowing visibility, adding a public field to a struct whose fields are all public, **adding a variant to an exhaustive public `enum`**, adding a trait method without a default implementation, adding or tightening generic bounds.
  - Mitigations: `#[non_exhaustive]`, keeping at least one private field, providing default trait method implementations (Item 13).
- **Never make a backward-incompatible behavioral change without changing the API.** Bump the major version (and change types if appropriate) so users cannot accidentally pull in incompatible behavior.
- Hyrum's Law: With enough users, every observable behavior—even accidental ones—will be depended on by somebody.
- Changing the license is a breaking change; **treat the license as part of the API**.
- **The default feature set is also part of the API.**
- Raising MSRV (Minimum Supported Rust Version) is treated as non-breaking by many crates, but decide explicitly whether your crate treats MSRV as part of its API contract.
- Catch subtle changes (MSRV, licenses) in CI (`cargo-deny`, etc.), and use `cargo-semver-checks` to detect semver violations.
- **Do not fear `1.0.0`**—it signals that your API has stabilized.

### For Crate Consumers
- Patch and minor updates should "just work." Once you use a new API introduced in a minor release, you cannot downgrade.
- On major updates, verify that API preconditions and behavioral assumptions haven't changed even if the code still compiles.
- Specify semver-compatible ranges (`"1.4.3"`, `"0.7"`). **Avoid full wildcards (`"*"`, `"0.*"`).**
- Track updates with Dependabot or similar automation.

---

## Item 22: Minimize Visibility

**Key Points**
- Syntax: private by default (visible to the current module and its descendants), `pub`, `pub(crate)` (ideal for crate-internal helpers), `pub(super)`, `pub(in path)`.
- Struct fields have individual visibility.
- Enum variants and trait methods inherit the visibility of their `enum` or `trait`.
- `dead_code` warnings can signal that an item's visibility is too narrow to be reachable from outside.
- **Why minimize visibility**:
  1. **Visibility changes are asymmetric**: making a `pub` item private is a breaking change (major bump), while making a private item `pub` is a minor bump.
  2. **Preserves future options**: every exposed detail is a commitment. Exposing internals turns algorithmic improvements into breaking changes.
- "Nothing is more permanent than a temporary solution"—make minimal visibility a habit.
- Aligns with the Rust API Guidelines ("struct fields should be private"), *Effective Java*, and *Effective C++*.

---

## Item 23: Avoid Wildcard Imports

**Key Points**
- `use somecrate::module::*` pulls every public symbol from that module into the local namespace.
- Problem: **A backward-compatible minor release of a dependency can add a new symbol or trait that collides with your local names or makes method resolution ambiguous, breaking your build.**
- **Avoid wildcard imports from crates you do not control.**
- Exceptions:
  - Internal modules within your own crate.
  - `use super::*` inside unit test modules.
  - Modules explicitly designed as preludes (e.g., `use rayon::prelude::*`).
- If you must wildcard-import an external module, pin that dependency to an exact version (Item 21).

---

## Item 24: Re-Export Dependencies Whose Types Appear in Your API

**Key Points**
- Cargo allows multiple semver-incompatible major versions of the same crate in a single build (e.g., a binary uses `rand 0.8` while a library `dep-lib` uses `rand 0.7`).
- Problem: **If a library's public API exposes types from a dependency, callers may be unable to construct matching types, leading to baffling errors** (e.g., "`ThreadRng` does not implement `rand::Rng`" because `RngCore` v0.8 ≠ v0.7).
- Solution: Re-export the exposed types—or the entire dependency crate—using `pub use rand;`. Callers can then reference `dep_lib::rand::thread_rng()` directly.
- Conversely, avoid leaking internal dependencies into your public API (`thiserror` is a good model: none of its types appear in the generated API).

---

## Item 25: Manage Your Dependency Graph

**Key Points**
- crates.io crate names share a **single flat namespace** (also shared with feature names). Names are first-come, first-served; hyphens become underscores in Rust code.
- **Multiple versions of a crate can coexist only if they are semver-incompatible.** Crates wrapping C libraries via FFI (sharing global C symbols) can collide; declare the `links` key in `Cargo.toml` to catch this.
- **`Cargo.lock`**:
  - Commit `Cargo.lock` for applications and binaries (reproducible builds).
  - Published library crates ignore `Cargo.lock` when consumed downstream, though committing it can still stabilize CI builds (if you do, keep it updated with Dependabot).
- **Feature unification**: Enabled features across the dependency graph are unioned together (Item 26).
- **Version requirements**:
  - Avoid overly strict pins (`"=1.2.3"`), which block security patches and shrink version overlap with other crates.
  - Avoid overly loose wildcards (`"*"`).
  - **Allow semver-compatible ranges**: `"1"` or a minimum version like `"1.4.23"`.
- **Tools**:
  - `cargo tree` (visualize graph; `--duplicates` for duplicate versions, `--invert` for reverse lookup)
  - `cargo udeps` (unused dependencies)
  - `cargo deny` (licenses, duplicates, security advisories, allowed sources)
  - Run these regularly in CI (Item 32).
- **Evaluating dependencies**: Dependencies save engineering effort, but they are not free (compile time, binary size, maintenance burden, supply-chain risk like typosquatting or compromised maintainers). **Any dependency can execute arbitrary code at build time via `build.rs` or proc macros.** Weigh whether trivial cosmetic dependencies are worth it—though usually relying on mature crates is the right call.

**Things to Remember**
- crates.io crate names form a single flat namespace (shared with feature names).
- Crate names may contain hyphens, which become underscores in code.
- Cargo allows multiple versions of a crate in a dependency graph only when they are semver-incompatible; FFI crates can still clash.
- Allow semver-compatible versions (`"1"` or `"1.4.23"`).
- Use `Cargo.lock` for reproducible builds, noting that published crates do not ship it.
- Use tools (`cargo tree`, `cargo deny`, `cargo udeps`) to detect and fix dependency issues.
- Dependencies save effort, but they are never free.

---

## Item 26: Be Wary of Feature Creep

**Key Points**
- Conditional compilation: `#[cfg(...)]` (`target_os`, `test`, `debug_assertions`, `feature = "..."`) and the `cfg!()` macro.
- Cargo features are defined under `[features]`; `default` is special.
- **Optional dependencies implicitly create a feature of the same name**, sharing the namespace with crate names. Use `dep:` syntax to avoid creating an implicit feature.
- **Choose feature names carefully** so they do not collide with crate names you might depend on later.
- **Feature unification**: The active features for a crate are the union of all features requested anywhere in the dependency graph. Consequently:
  - **Features must be additive.** Mutually exclusive features break when two dependencies enable both.
  - Use additive features like `std` instead of subtractive features like `no_std` (Item 33).
- **Never feature-gate public struct fields or public trait methods**:
  - Fields: callers cannot know whether a field must be populated if another dependency toggles the feature.
  - Trait methods: external implementors cannot know whether a method must be implemented.
  - A rare exception is a trait method with a default implementation that external code has no reason to override.
- **$N$ independent features create $2^N$ build configurations.** CI should build and test every valid combination across all test types (tip: `cargo-hack --feature-powerset` helps).

**Things to Remember**
- Feature names share a namespace with dependency names.
- Pick feature names carefully to avoid colliding with future dependencies.
- Features must be additive.
- Do not feature-gate public struct fields or trait methods.
- Many independent features cause a combinatorial explosion of build configurations.
