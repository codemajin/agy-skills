# Chapter 3: Concepts — Items 14–20

Core concepts of Rust's design: lifetimes, the borrow checker, `unsafe`, concurrency, panics, reflection, and optimization. Although more foundational than Chapters 1 and 2, they are placed later so readers approach them with confidence. Designing your code to work *with* these concepts pays off dramatically.

---

## Item 14: Understand Lifetimes

**Key Points**
- Lifetimes exist to guarantee that no reference outlives the value it points to.
- You cannot specify a concrete range like "lines 17 to 32." **All a lifetime parameter can express is sameness—repeating a label means two lifetimes are related.** An output lifetime `'a` matching an input lifetime `'a` means the input must live at least as long as the output.
- **Lifetime elision rules**:
  1. Each input reference gets its own distinct lifetime.
  2. If there is exactly one input lifetime, it is assigned to all output references.
  3. If `&self` or `&mut self` is present, its lifetime is assigned to all output references.
  - Elided lifetimes still exist; annotate explicitly when the default rules do not match your intent.
- **`'static`**: Valid for the entire program—`static` variables (fixed address), promoted `const`s, or heap values intentionally leaked via `Box::leak`. Leaking memory is memory-safe, though the memory is never reclaimed.
- Every heap value still has an owner; tracing ownership upward always leads to a stack variable or a `static`.
- **Data structures containing references inherit lifetime parameters, which are infectious. Prefer owning data structures** unless advanced optimization genuinely requires borrowing (Item 20).
- Use the anonymous lifetime `'_` when a specific name is unnecessary (`impl Trait for Thing<'_>`, `fn f(&self) -> Wrapper<'_>`).

**Things to Remember**
- Every reference has a lifetime (e.g., `'a`). Lifetimes in function arguments and return types can often be elided, but they still exist.
- Data structures that (even indirectly) contain references carry lifetime parameters; owning data structures are often much easier to work with.
- `'static` is for references to values guaranteed never to go out of scope (global data or explicitly leaked heap values).
- Lifetime labels only express sameness: the output lifetime is contained within the input lifetime.
- The anonymous lifetime `'_` can be used where a named label is unnecessary.

---

## Item 15: Understand the Borrow Checker

**Key Points**
- Properties of Rust references: never null, always explicit (`&`), mutability always explicit (`&mut`). `f(value)` moves (or copies if `Copy`), `f(&value)` cannot mutate, and only `f(&mut value)` can mutate.
- **Borrowing rules**:
  1. A reference's lifetime cannot exceed that of its referent.
  2. Either any number of shared references (`&T`) or one exclusive mutable reference (`&mut T`)—never both simultaneously.
- NLL (Non-Lexical Lifetimes): A reference's lifetime ends at its last use, not at the end of the lexical block.
- You cannot move a value out of `&mut T` directly—use `std::mem::take`, `std::mem::replace`, `std::mem::swap`, or `Option::take`.
- **Strategies for working with the borrow checker**:
  - **Local refactoring**: Add `{ ... }` blocks to shorten lifetimes; introduce named local variables to extend lifetimes; temporarily split expressions into local variables to pinpoint the conflict. If you repeatedly add helper blocks, extract a method.
  - **Data structure design**: Graphs more complex than trees do not fit single ownership. Representing edges with **indices** into a `Vec` hides relationships from the borrow checker (at the trade-off of index invalidation on deletion).
  - **Smart pointers**: Use `Rc<RefCell<T>>` for shared ownership and interior mutability, `Weak` for back-links, and `Cow` when ownership is conditional.
  - **Self-referential data structures**: Inherently difficult in Rust because moving invalidates internal pointers. Use offsets/indices or crates such as `ouroboros`. `std::pin::Pin` guarantees a value will not move in memory, enabling self-referential types (Item 16).
  - Before resorting to `unsafe`, search `std` and crates.io for a safe abstraction (Item 16).

**Things to Remember**
- Rust references are *borrows* and cannot be held forever.
- The borrow checker allows either multiple immutable references or one mutable reference, never both. With NLL, borrows end at their last use rather than the end of the scope.
- When resolving borrow checker errors:
  - Add `{ ... }` scopes to shorten lifetimes.
  - Add named local variables to extend lifetimes to the end of the scope.
  - Temporarily add local variables to isolate the exact cause.
- Smart pointers provide an escape hatch from static borrow rules and help with interconnected data structures.
- Self-referential data structures remain tricky.

---

## Item 16: Avoid Writing `unsafe` Code

**Key Points**
- `unsafe` unlocks operations like dereferencing raw pointers and shifts responsibility for memory safety onto the programmer.
- **The emphasis is on *writing* it.** Most `unsafe` code you need has already been written and audited:
  - Standard library: `Rc` / `RefCell` / `Arc`, `Mutex` / `RwLock`, `Pin`, `std::sync::atomic`, `std::mem::{take, swap, replace}` (and `OnceLock` / `LazyLock`).
  - crates.io: `once_cell`, `rand`, `byteorder`, `cxx`.
- When you hit Rust's constraints (Items 14, 15), search `std` first, then crates.io.
- If `unsafe` is truly unavoidable (e.g., FFI in Item 34):
  - **Encapsulate `unsafe` inside a thin wrapper layer** so the rest of the codebase uses only safe APIs (and any safety bug has an obvious first suspect).
  - **Write `// SAFETY:` comments** documenting preconditions and invariants (enforced by Clippy's `undocumented_unsafe_blocks`).
  - **Minimize `unsafe` blocks** to limit blast radius. Enable `unsafe_op_in_unsafe_fn` (default-warn in Rust 2024) so `unsafe fn` bodies still require explicit `unsafe` blocks.
  - Write more thorough tests than usual.
  - Verify with **Miri** and similar diagnostic tools (Item 31).
  - Read the Rustonomicon.

---

## Item 17: Be Wary of Shared-State Parallelism

**Key Points**
- The two classic concurrency bugs are data races and deadlocks—both are nondeterministic, surface under load, and slip past tests into production.
- **Data races**: Prevented at compile time by Rust's aliasing rules (multiple readers or one writer). Sharing across threads requires `Arc<Mutex<T>>` or similar.
- Mutex poisoning (a thread panicking while holding the lock) is rare, so `.lock().unwrap()` is idiomatic (an exception to Item 18).
- **Marker traits**:
  - `Send`: Safe to transfer ownership to another thread.
  - `Sync`: Safe to access concurrently via `&T` from multiple threads (`&T: Send` ⇔ `T: Sync`).
  - `Rc` is `!Send` and `!Sync`; `RefCell` and `Cell` are `!Sync`.
- **Rust does not prevent deadlocks**, which occur when multiple locks are acquired in inconsistent orders.
- Even without deadlocks, guarding mutually dependent structures with separate locks invites state inconsistency.

**Advice**
- **Best defense: avoid shared-state concurrency.** "Do not communicate by sharing memory; instead, share memory by communicating" → `std::sync::mpsc::channel()`.
- When shared state is unavoidable:
  - **Put data structures that must remain mutually consistent under a single lock.**
  - Keep lock scopes small and clear; use helper methods that get/set under the lock.
  - **Never invoke a caller-supplied closure while holding a lock.**
  - **Never return a `MutexGuard` to callers** (from a deadlock standpoint, that is handing out a loaded gun).
  - Run deadlock detectors (`no_deadlocks`, ThreadSanitizer, `parking_lot::deadlock`) in CI.
  - As a last resort, design, document, test, and enforce a strict lock acquisition hierarchy.
- Prefer code that is "so simple there are obviously no deficiencies" over complex code where "there are no obvious deficiencies."

---

## Item 18: Don't Panic

**Key Points**
- A more precise title: "Prefer returning `Result` over calling `panic!`."
- `panic!` is for unrecoverable bugs. Never use `catch_unwind` to emulate exceptions:
  - Under `panic = "abort"` or WebAssembly, unwinding does not occur.
  - Exception safety: panicking mid-operation can leave data structures inconsistent.
  - Unwinding across FFI is UB. **Do** use `catch_unwind` at FFI boundaries specifically to prevent panics from escaping (Item 34).
- **Library code should return `Result` and let the caller decide** (Item 4).
- **Code that owns `main` may `panic!` / `unwrap()` / `expect()`** because there is no higher caller to delegate to.
- Legitimate panics in library code:
  - Internal invariant violations (corrupted internal state, not bad user input).
  - Errors so rare that forcing every caller to `.unwrap()` would be noisy.
  - **Offering paired APIs**: an infallible-looking panicking variant alongside a `Result`-returning variant, with `# Panics` documented on the panicking one (Item 27).
- Easy-to-miss panic sources: `unwrap()`, `unwrap_err()`, `expect()`, `expect_err()`, `unreachable!()`, out-of-bounds `slice[index]`, integer division by zero `x / y`.
- **Plans relying on human vigilance fail; rely on automated checks**: add CI checks for panicking paths (grep, Clippy `unwrap_used`/`expect_used`/`panic`, or the `no_panic` crate).

---

## Item 19: Avoid Reflection

**Key Points**
- Rust has neither runtime reflection (Java/Go) nor C++ RTTI (`typeid`, `dynamic_cast`).
- `std::any` provides limited capabilities:
  - `std::any::type_name::<T>()`: Best-effort diagnostic string—**never parse it**.
  - `TypeId`: Unique per `'static` type; prefer `Any` over using `TypeId` directly.
  - `Any` trait: Supports `downcast_ref::<T>()` back to a concrete type.
- Limitations: You cannot inspect which traits an `Any` implements or cast it to another trait object (different vtables).
  - Trait upcasting (`dyn Shape` → `dyn Draw` when `Draw` is a supertrait) was stabilized in Rust 1.86, but `Any` has no supertraits, so it does not expand what `Any` can do.
- **Alternatives**:
  - **Define a trait** (paralleling *Effective Java*'s "Prefer interfaces to reflection"), using marker traits for behavioral contracts not in the signature.
  - Use trait objects for dynamically loaded code.
  - Cargo natively handles multiple versions of the same library (Item 25).
  - **Use `derive` macros to generate helper code at compile time**—faster and type-safe compared to runtime inspection (e.g., `serde`).

---

## Item 20: Resist the Temptation to Over-Optimize

> "Just because Rust allows you to safely write zero-allocation, zero-copy algorithms doesn't mean every algorithm you write should be one." — trentj

**Key Points**
- Chasing maximum efficiency in Rust often sacrifices ergonomics and maintainability.
- **Data structures and allocation**: Zero-copy structs borrowing input (e.g., `Tlv<'a> { value: &'a [u8] }`) are fast, but infectious lifetimes make them hard to store or hold across scopes. **An owning variant (`Vec<u8>`) is usually far easier to use.**
- **Do not fear copying**:
  - Extra copies and allocations from owning types rarely matter in practice. Profile and benchmark before optimizing (Item 30).
  - **Do not implement `Copy` unless bitwise copying is valid and fast.** Conversely, **do consider `Copy` when it is valid and fast** (e.g., fieldless enums).
- **References and smart pointers**: Using `.clone()` or `Arc` is not a failure. Smart pointers (`Rc<RefCell<T>>`, `Arc<Mutex<T>>`) often yield simpler, cleaner, more maintainable designs than intricate lifetime webs. Do not treat them as a last resort.
