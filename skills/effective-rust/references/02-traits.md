# Chapter 2: Traits — Items 10–13

Traits describe most of the behavior of the Rust compiler and standard library. This chapter covers standard traits and how to design and use trait-based abstractions.

---

## Item 10: Familiarize Yourself with Standard Traits

**Key Points**

### Major Derivable Traits

| Trait | Meaning | Implementation Guidelines |
|---|---|---|
| `Clone` | Explicit duplication via `.clone()`; never called implicitly by the compiler | Implement manually when field-wise copying is insufficient (e.g., tracking live instance counts). Do not implement for types representing unique resources (RAII types) or sensitive data like cryptographic keys. |
| `Copy` | Bitwise copy produces a valid value; switches from move to copy semantics | Do not implement if bitwise copying is invalid (usually true when `Clone` is manually implemented). Conversely, consider implementing when bitwise copying is valid and fast (e.g., fieldless enums). |
| `Default` | Produces a default value | Derive when all fields implement `Default`. On enums, mark the default variant with `#[default]`. Pairs well with struct update syntax (`..Default::default()`). |
| `PartialEq` / `Eq` | Equality comparison; `Eq` guarantees reflexivity (`x == x`) | Implement `Eq` whenever you implement `PartialEq`, unless floating-point values prevent it. Implement manually if some fields (e.g., caches) do not participate in identity. `HashMap` keys require `Eq + Hash`. |
| `PartialOrd` / `Ord` | Ordering comparison; `Ord` is a total order | Keep `Ord` consistent with `PartialOrd` and `Eq`. Be cautious when implementing `PartialOrd` alone, as it can yield counterintuitive results. |
| `Hash` | Computes a hash value | **Invariant: `x == y` must imply `hash(x) == hash(y)`.** If you implement `Eq` manually, also implement `Hash` manually. |
| `Debug` | Programmer-facing formatting via `{:?}` | **Implement on virtually every public type** (see `missing_debug_implementations` lint). |
| `Display` | User-facing formatting via `{}` | Must be implemented manually. Rule of thumb: if the output would need translation during localization, it belongs in `Display`; otherwise `Debug`. |

- `Debug` is derivable and rarely fails—attach it to almost all public types.
- If a type implements both `Clone` and `Copy`, `Clone` must behave identically to a bitwise copy.

### Standard Traits Covered in Other Items
- `Fn` / `FnOnce` / `FnMut` (Item 2), `Error` (Item 4), `From` / `TryFrom` (Item 5), `Deref[Mut]` / `AsRef` / `Borrow` / `ToOwned` (Item 8), `Iterator` / `IntoIterator` / `FromIterator` (Item 9), `Drop` (Item 11), `Sized` (Item 12), `Send` / `Sync` (Item 17), `Any` (Item 19).

### Operator Overloading
- Defined via traits in `std::ops` (`Add`, `Sub`, `Mul`, `Neg`, `Index`, `AddAssign`, etc.).
- **Avoid overloading operators for unrelated types** (e.g., `x + y` silently triggering an $O(N)$ operation).
- **Principle of Least Astonishment**: Implement operators as a consistent set. If you implement `Add` and `Neg`, also implement `Sub` such that `x - y == x + (-y)`.
- Consider supporting value and reference combinations (`T + T`, `T + &T`, `&T + T`, `&T + &T`).

### Summary Table (from Table 2-1)

| Trait | Compiler Integration | Bounds | Method |
|---|---|---|---|
| `Clone` | | | `clone` |
| `Copy` | `let y = x;` | `Clone` | Marker |
| `Default` | | | `default` |
| `PartialEq` | `x == y` | | `eq` |
| `Eq` | `x == y` | `PartialEq` | Marker |
| `PartialOrd` | `x < y`, etc. | `PartialEq` | `partial_cmp` |
| `Ord` | `x < y`, etc. | `Eq + PartialOrd` | `cmp` |
| `Hash` | | | `hash` |
| `Debug` | `format!("{:?}", x)` | | `fmt` |
| `Display` | `format!("{}", x)` | | `fmt` |

- Everything except `Display` can be derived. Operator overloading traits cannot be derived.
- Types that should not implement `Clone`: types representing unique resource ownership (RAII types, Item 11) and types whose duplication should be restricted (e.g., cryptographic keys). Types containing `&mut T`, `MutexGuard`, or `Mutex` cannot implement `Clone`.
- Types containing floating-point fields cannot implement `Eq` or `Ord` (because of `NaN`); floating-point equality itself is inherently fragile.

---

## Item 11: Implement the `Drop` Trait for RAII Patterns

**Key Points**
- RAII (Resource Acquisition Is Initialization) ties a resource's lifecycle to a value's lifetime: acquired on construction, released on destruction.
- Benefit: Even if control flow changes later (e.g., early returns or `?`), the resource is reliably released.
- Memory is already managed by Rust's ownership system, so RAII shines for non-memory resources. **Implement `Drop` for types holding resources that require cleanup**:
  - OS resources (file descriptors, sockets)
  - Synchronization resources (file locks, database locks)
  - Raw memory (`unsafe` types, FFI allocations)
- Classic std example: `Mutex::lock()` returns a `MutexGuard` (both an RAII lock guard and a proxy to the protected data).
- **Use `{ ... }` blocks to tightly bound RAII scopes**, especially to avoid holding locks longer than necessary (Item 17).
- `Drop::drop` takes `&mut self` and cannot be called explicitly. Use `std::mem::drop(item)` to drop a value early.
- **`drop` cannot return an error. If cleanup can fail, provide a separate `Result`-returning `release` / `close` method.**

```rust
impl ThreadSafeInt {
    fn add_with_extras(&self, delta: i32) {
        // ... work that does not need the lock
        {
            let mut v = self.value.lock().unwrap();
            *v += delta;
        } // lock released here
        // ... work that does not need the lock
    }
}
```

---

## Item 12: Understand the Trade-Offs Between Generics and Trait Objects

**Key Points**

### Generics (Trait Bounds)
- `fn on_screen<T: Draw>(draw: &T)` or `fn on_screen(draw: &impl Draw)`.
- Monomorphized at compile time: generates specialized code per concrete type, enabling static dispatch and inlining.
- Drawbacks: Larger binary size and longer compile times.
- Supports combining multiple trait bounds (`T: Draw + Debug`) and passing bounded values to other generic functions.
- Supports conditional method implementations (`impl<T: Debug> Container<T> { ... }`).

### Trait Objects
- `fn on_screen(draw: &dyn Draw)` or `Box<dyn Draw>`.
- Dynamic dispatch via vtable; only one copy of the function code is generated.
- Always behind a pointer (fat pointer).
- **Object safety**: Traits with methods returning `Self` or generic methods cannot be made into trait objects (`Clone` is not object-safe).
  - Workaround: Add `where Self: Sized` to offending methods so the trait remains object-safe (those methods simply cannot be called on `dyn Trait`).
- Erases the underlying concrete type.

### Choosing Between Them
- **Default to generics**—they are more expressive (multiple bounds, forwarding to other generic functions).
- Performance differences are usually negligible. Use performance as a tiebreaker only after profiling shows a real speed bottleneck or code-bloat problem.
- **Choose trait objects when**:
  - Code size or compile time becomes a real issue.
  - **You need a heterogeneous collection of different concrete types** (`Vec<Box<dyn Shape>>`).
  - Concrete types are unknown at compile time (e.g., dynamically loaded plugins via `dlopen`).

---

## Item 13: Use Default Implementations to Minimize Required Trait Methods

**Key Points**
- A trait author serves two audiences:
  - **Implementors**, who want as few required methods as possible.
  - **Callers**, who want a rich set of convenient methods.
- **Resolve this tension with a minimal set of required methods and many convenience methods built on top of them via default implementations.**
  - Example: `ExactSizeIterator::is_empty()` has a default implementation using `len()`.
  - Best example: `Iterator` requires only `next()` yet provides over 50 methods.
- Implementors can still override default implementations when a more efficient specialization exists.
- Individual methods can carry extra trait bounds (e.g., `Iterator::cloned()` requires `Item: Clone`).
- **Adding a method with a default implementation after release is backward-compatible** (provided its name does not collide with another trait's method).
- Inherent methods take precedence over trait methods of the same name; disambiguate with `<Concrete as Trait>::method()`.
