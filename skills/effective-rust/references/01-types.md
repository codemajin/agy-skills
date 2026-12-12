# Chapter 1: Types — Items 1–9

Rust's type system is far more expressive than most mainstream languages, closer to OCaml or Haskell. Encoding behavior and invariants in types rejects invalid states at compile time rather than runtime, reducing defensive checks and error-handling boilerplate.

---

## Item 1: Use the Type System to Express Your Data Structures

**Key Points**
- There are no implicit integer conversions: both `i32` → `i16` and `i16` → `i32` must be explicit.
- `char` (Unicode scalar value), `u32`, UTF-8 byte sequences, and arbitrary byte slices are all distinct types—be explicit about which one you mean.
- Tuples with indistinguishable element types (e.g., `(i32, i32, &'static str, bool)`) should be replaced with structs with named fields.
- **Prefer `enum` over `bool` parameters**: `print_page(Sides::Both, Output::BlackAndWhite)` beats `print_page(true, false)`; swapping arguments becomes a compile error.
  - Use a newtype (Item 6) if the concept will always be binary; use an `enum` if more variants may appear later.
- `match` enforces exhaustiveness.
- **Use data-carrying enums (algebraic data types) to encode invariants and make invalid states unrepresentable.**
  - A comment saying "this field is only valid when X" is a clear signal to refactor into a data-carrying enum.
- Always use `Option<T>` when a value may be absent—never sentinel values (`-1`, null pointers, empty strings).
  - Use `Option<Vec<T>>` only when you genuinely need to distinguish "no collection" from "an empty collection."
- Always use `Result<T, E>` for operations that can fail.
- Adding a variant to a public `enum` is a breaking change (Item 21). Consider `#[non_exhaustive]` for C-like or extensible enums.

```rust
// Bad: validity condition explained only in a comment
pub struct DisplayProps {
    pub x: u32,
    pub y: u32,
    pub monochrome: bool,
    // When `monochrome` is true, this color must be (0, 0, 0)
    pub fg_color: RgbColor,
}

// Good: only valid combinations can be represented
pub enum Color {
    Monochrome,
    Foreground(RgbColor),
}

pub struct DisplayProps {
    pub x: u32,
    pub y: u32,
    pub color: Color,
}
```

---

## Item 2: Use the Type System to Express Common Behavior

**Key Points**
- Express method intent through the receiver: `&self` (read-only), `&mut self` (mutating), `self` (consuming).
- Methods can be defined on `enum`s as well as structs.
- Function pointers (`fn(i32) -> i32`) cannot capture environment state; use closures when capture is needed.
- `Fn*` trait hierarchy: `Fn` ⊂ `FnMut` ⊂ `FnOnce` (every `Fn` also implements `FnMut` and `FnOnce`):
  - `FnOnce`: moves captured values out (callable at most once).
  - `FnMut`: captures via `&mut`.
  - `Fn`: captures via `&` only.
- **When accepting a closure, specify the most general `Fn*` trait bound that works** (`FnOnce` if called once). Prefer `Fn*` trait bounds over bare `fn` pointers.
- Accept traits rather than concrete types when future flexibility is anticipated.
- **Use marker traits to distinguish behavioral guarantees that cannot be expressed in signatures** (e.g., `pub trait StableSort: Sort {}`).
- Traits are used in two ways: trait bounds (compile-time monomorphization) and trait objects (runtime dynamic dispatch).
- Only object-safe traits can become trait objects (no methods returning `Self`, no generic methods).

```rust
pub fn modify_all<F>(data: &mut [u32], mut mutator: F)
where
    F: FnMut(u32) -> u32,
{
    for value in data {
        *value = mutator(*value);
    }
}
```

---

## Item 3: Prefer `Option` and `Result` Transforms Over Explicit `match` Expressions

**Key Points**
- Use `if let` when you only care about the present/`Ok` case.
- Use `unwrap()` / `expect()` only when failure should be fatal—that is equivalent to choosing `panic!` (Item 18).
- When delegating the decision to the caller (especially in libraries), return `Result` and propagate with `?`.
- **Prefer `Result` over `Option` for errors.** If failure carries useful diagnostic information, use `Result`. Reserve `Option` for non-error absence (like `slice.first()` on an empty slice).
- `Result` is `#[must_use]`; ignoring it produces a compiler warning.
- Replace manual error-mapping `match` blocks with `.map_err()`, or rely on `?` with `From` implementations.
- **The `?` operator is a big hammer; use transform combinators to shape values into nails it can hit.**
- Combinators are `#[inline]` generic functions, so they are zero-cost.
- Use `.as_ref()` to turn `&Option<T>` into `Option<&T>` (distinct from the `AsRef` trait).

**Things to Remember**
- Familiarize yourself with `Option` and `Result` transforms, favoring `Result` over `Option`; use `.as_ref()` when references are involved.
- Prefer these transforms over explicit `match` expressions.
- In particular, use them to transform values into a shape that `?` can act on.

```rust
// Bad
let r = match std::fs::File::open(path) {
    Ok(f) => f,
    Err(e) => return Err(format!("Failed to open: {e:?}")),
};

// Good
let r = std::fs::File::open(path).map_err(|e| format!("Failed to open: {e:?}"))?;

// Extracting &[u8] from &Option<Vec<u8>>
let encrypted = self.payload.as_ref().map(|p| encrypt(p));
```

Common combinators: `map`, `and_then`, `ok_or`, `ok_or_else`, `ok`, `err`, `unwrap_or`, `unwrap_or_else`, `unwrap_or_default`, `filter`, `or`, `or_else`, `transpose`, `as_ref`, `as_mut`, `as_deref`, `take`, `replace`, `zip`.

---

## Item 4: Prefer Idiomatic `Error` Types

**Key Points**
- `std::error::Error` has minimal requirements (`Debug` + `Display`, plus an optional `source()`). Always implement it for custom error types.
- `String` does not implement `Error`, and the orphan rule forbids implementing it yourself; a `type` alias does not help—wrap it in a newtype.
- Implementing `From<...>` enables automatic conversion with `?`.
- **Nested errors**: When preserving underlying error types matters, define an `enum` with a variant per sub-error, implement `Display`, override `source()`, and implement `From` for each sub-error.
  - Because callers cannot add `From` implementations due to the orphan rule, the library must provide them.
  - Generate the boilerplate with **`thiserror`** (`thiserror` types do not appear in the generated public API, avoiding Item 24 issues).
- **Trait-object errors**: Rolling your own is surprisingly tricky because of coherence rules (conflicts with the reflexive `impl<T> From<T> for T`)—use **`anyhow`** instead.
- **Library vs. application**:
  - **Libraries**: Callers' environments are unknown; return concrete, structured error enums (with `thiserror`). Do not expose `anyhow` in public APIs.
  - **Applications**: Errors are mostly logged or displayed to users; use dynamic error types (`anyhow::Error`) to unify errors from many libraries.
- In `no_std` environments, `std::error::Error` may not be available (see Item 33; note `core::error::Error` was stabilized in Rust 1.81).

**Things to Remember**
- The standard `Error` trait has light requirements; implement it for your own error types.
- When handling heterogeneous underlying errors, decide whether their types must be preserved:
  - If not, consider wrapping them with `anyhow` in application code.
  - If so, encode them in an `enum` with conversions, and consider using `thiserror`.
- Consider `anyhow` for application code.
- Whichever you choose, encode it in the type system (Item 1).

```rust
#[derive(Debug, thiserror::Error)]
pub enum MyError {
    #[error("IO error: {0}")]
    Io(#[from] std::io::Error),
    #[error("UTF-8 error: {0}")]
    Utf8(#[from] std::string::FromUtf8Error),
    #[error("{0}")]
    General(String),
}
```

---

## Item 5: Understand Type Conversions

**Key Points**
- Three categories of conversion: manual (`From` / `Into` / `TryFrom` / `TryInto`), semi-automatic (`as` casts), and automatic (coercions).
- There are no automatic numeric conversions.
- **For fallible conversions, implement only `TryFrom` / `TryInto`.** Leave the decision to `unwrap()` to the caller.
- **Implement `From`** (`Into` is provided automatically via a blanket implementation).
- **Use `Into` in trait bounds** so types that only implement `From` also satisfy the bound.
- Because of the reflexive `impl<T> From<T> for T`, a function taking `impl Into<MyType>` also accepts `MyType` directly.
- The standard library provides `From` for widening conversions (`From<u32> for u64`) and `TryFrom` for narrowing conversions (`TryFrom<u64> for u32`).
- **Prefer `from` / `into` over `as`.** `as` silently truncates or alters values. Restrict `as` to C interop or cases needing exact cast semantics. Clippy offers opt-in lints for `as` casts.
- Coercion examples: `&mut T` → `&T`, references → raw pointers, non-capturing closures → `fn`, arrays → slices, concrete types → trait objects, longer lifetimes → shorter lifetimes.
- Only two coercions involve user-defined types: `Deref` / `DerefMut` (smart pointers) and unsized coercions to trait objects (fat pointers).

```rust
pub fn is_iana_reserved<T>(s: T) -> bool
where
    T: Into<IanaAllocated>,
{
    let s = s.into();
    s.0 == 0 || s.0 == 65535
}
```

---

## Item 6: Embrace the Newtype Pattern

**Key Points**
- A single-field tuple struct (`struct NewtonSeconds(pub f64);`) creates a distinct type carrying domain semantics such as units.
  - A `type` alias is merely documentation and cannot prevent mix-ups (as in the Mars Climate Orbiter failure).
- Make unit conversions explicit via `From`.
- Newtypes also disambiguate `bool` parameters: `struct DoubleSided(pub bool);`.
- Add `#[repr(transparent)]` if memory layout or ABI compatibility matters.
- **Orphan rule workaround**: You cannot implement an external trait for an external type, but you can wrap the type in a newtype and implement the trait on the wrapper (e.g., `impl fmt::Display for MyRng(rand::rngs::StdRng)`).
- **Limitations**: Trait implementations on the inner type are not inherited; you must derive or forward them explicitly, and access the inner value via `.0`.

---

## Item 7: Use Builders for Complex Types

**Key Points**
- Rust requires every struct field to be initialized. Many optional fields lead to verbose call sites and cascading edits whenever a field is added.
- First, consider deriving `Default` and using struct update syntax (`..Default::default()`).
- When some fields have no sensible default (e.g., a date of birth), use the builder pattern.
- **Consuming builder** (`fn with_x(mut self, ..) -> Self`): Ergonomic fluent chaining; conditional/stepwise construction requires reassigning `builder = builder.with_x(..)`; `build(self)` can only be called once.
- **Mutable-reference builder** (`fn with_x(&mut self, ..) -> &mut Self`): No reassignment needed and `build(&self)` can build multiple instances (cloning from a template); however, chaining directly off `new()` hits temporary lifetime issues, so bind the builder to a `let` variable first.
- Boilerplate stays localized in the builder. To reduce it further, consider the `derive_builder` crate.

```rust
let also_bob = DetailsBuilder::new("Robert", "Builder", date_of_birth)
    .middle_name("the")
    .preferred_name("Bob")
    .just_born()
    .build();
```

---

## Item 8: Familiarize Yourself with Reference and Pointer Types

**Key Points**
- Rust references (`&T`, `&mut T`) are compiler-verified pointers guaranteed to be non-null, properly aligned, valid for their lifetime, and compliant with aliasing rules.
- Avoid raw pointers (`*const T`, `*mut T`) in safe Rust (Item 16).
- **Pointer-related traits**:
  - `Deref` / `DerefMut`: Enables smart-pointer behavior, automatic dereferencing, and deref coercion. `Target` is an associated type (one target per type).
  - `AsRef` / `AsMut`: Explicit cheap reference conversions; a type can implement `AsRef` for multiple target types.
  - `Borrow` / `BorrowMut`: Used for lookups (e.g., `HashMap::get`), accepting both `T` and `&T`. Requires consistent `Eq`, `Ord`, and `Hash`.
  - `ToOwned`: Creates an owned value from a borrowed one (`str` → `String`).
- **Fat pointers**: Slices `&[T]` (pointer + length) and trait objects `&dyn Trait` (pointer + vtable).
- Accept `&[T]` instead of `&Vec<T>`, and `&str` instead of `&String` in function parameters.
- **Smart pointers**:
  - `Box<T>`: Single ownership on the heap.
  - `Rc<T>`: Reference-counted shared ownership (single-threaded). Pair with `Weak<T>` to break reference cycles.
  - `RefCell<T>`: Interior mutability with runtime borrow checking (`borrow_mut` panics on violation; `try_borrow_mut` returns `Result`).
  - `Cell<T>`: Low-cost interior mutability for `Copy` types.
  - `Arc<T>`: Thread-safe `Rc` (atomic reference count).
  - `Mutex<T>` / `RwLock<T>`: Thread-safe interior mutability (`RwLock` for read-heavy workloads).
  - Common pairings: `Rc<RefCell<T>>` (single-threaded) and `Arc<Mutex<T>>` (multi-threaded).
- Understanding each smart pointer's semantics is faster than trial-and-error with compiler suggestions.

---

## Item 9: Consider Using Iterator Transforms Instead of Explicit Loops

**Key Points**
- Any `for` loop that traverses, filters, transforms, or aggregates a collection can usually be written with iterator combinators.
- Three iterator forms: `iter()` (`&T`), `iter_mut()` (`&mut T`), and `into_iter()` (`T`, consuming the collection).
- **Adapters (transforms)**: `take`, `skip`, `step_by`, `chain`, `cycle`, `rev`, `map`, `cloned`, `copied`, `enumerate`, `zip`, `filter`, `take_while`, `skip_while`, `flatten`, `flat_map`, `filter_map`, `peekable`, `inspect`, `scan`.
- **Consumers**: `sum`, `product`, `min`, `max`, `min_by_key`, `max_by`, `reduce`, `fold`, `count`, `last`, `nth`, `any`, `all`, `find`, `position`, `for_each`, `try_for_each`, `try_fold`, `collect`, `unzip`, `partition`.
- **Collecting `Result`s**: Collect an iterator of `Result<T, E>` directly into `Result<Vec<T>, E>` (rather than `Vec<Result<T, E>>`) so you can immediately apply `?`.
- Iterators can eliminate bounds checks and sometimes outperform explicit indexed loops.
- **When explicit loops are better**:
  - The loop body is large or has multiple responsibilities.
  - The body has early returns on errors (`try_*` helpers only go so far).
  - When performance is critical, benchmark both (and inspect with Godbolt).
- **Never force an awkward iterator chain** just to avoid a `for` loop.

```rust
let result: Vec<u8> = inputs
    .into_iter()
    .map(|v| <u8>::try_from(v))
    .collect::<Result<Vec<_>, _>>()?;

let even_sum_squares: u64 = values
    .iter()
    .take(5)
    .filter(|x| *x % 2 == 0)
    .map(|x| x * x)
    .sum();
```
