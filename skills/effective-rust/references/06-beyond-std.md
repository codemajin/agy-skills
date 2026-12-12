# Chapter 6: Beyond Standard Rust — Items 33–35

Guidance for working outside Rust's standard safe environment: `no_std` (embedded, kernels) and FFI (interoperating with C/C++ and other languages).

---

## Item 33: Consider Making Library Code `no_std` Compatible

**Key Points**
- Placing `#![no_std]` at the top of `src/lib.rs` removes the dependency on `std`, making the crate usable in constrained environments such as embedded systems, bootloaders, and kernels.
- The standard library has three layers:
  - **`core`**: OS- and heap-independent foundation (`Option`, `Result`, `Iterator`, core traits, slices, `str`, etc.).
  - **`alloc`**: Heap-allocated types (`Box`, `Vec`, `String`, `Rc`, `Arc`, `BTreeMap`, `format!`, etc.), enabled with `extern crate alloc;`.
  - **`std`**: OS-dependent functionality (files, networking, threads, `HashMap` / `HashSet` due to random seeding, and historically `Error`—now in `core::error::Error` since Rust 1.81).
- **Much of `std` is simply re-exported from `core` and `alloc`**, so supporting `no_std` is often easier than expected:
  - Replace `std::` paths with `core::` / `alloc::` (there is no `alloc` prelude, so import explicitly).
  - Replace `HashMap` / `HashSet` with `BTreeMap` / `BTreeSet`.
- Every dependency must also support `no_std` for the crate to be truly `no_std`.
- **The compiler will NOT warn if a `no_std` crate pulls in a `std`-dependent crate**—**verify `no_std` compatibility in CI by cross-building for a `no_std` target (e.g., `thumbv6m-none-eabi`).**
- If only a small part needs `std`, gate it behind an additive feature:
  - Conventional names: **`std`** (enables `std`-specific functionality) and **`alloc`** (enables `alloc`-based functionality).
  - **Never create a subtractive `no_std` feature**—features must be additive (Item 26).
- **Fallible allocation**: `alloc` assumes heap allocation does not fail (panicking/aborting on OOM). Tools like `Vec::try_reserve` exist, but library support for severely heap-constrained environments remains limited.

**Things to Remember**
- Many items in `std` actually come from `core` or `alloc`.
- Making library code `no_std` compatible may be easier than you think.
- Verify in CI that `no_std` code remains `no_std` compatible.
- Be aware that library support for heap-constrained environments is still limited.

---

## Item 34: Control What Crosses the FFI Boundary

**Key Points**
- Cross-language interop uses the C ABI as the lowest common denominator. FFI is inherently `unsafe` (an unavoidable exception to Item 16). Consult the Rustonomicon's FFI chapter as well.

### Calling C Functions from Rust
- Declare external functions with `extern "C" { fn add(x: i32, y: i32) -> i32; }` (or `unsafe extern "C"` in Rust 2024); definitions are resolved at link time.
- Linking: `#[link(name = "...")]`, `cargo:rustc-link-lib` / `cargo:rustc-link-search` from `build.rs`, or the `cc` crate to compile C sources.
- **Use fixed-width integer types across FFI** (`<stdint.h>` `uint32_t`, etc., in C). For existing C APIs using `int` / `long` / `size_t`, use `std::os::raw::c_int`, `c_long`, etc.
- **The toolchain does not catch signature mismatches** because C symbols carry no type metadata. Keeping declarations in sync by hand is error-prone—use `bindgen` (Item 35).
- Name mangling: Rust mangles symbol names by default; annotate functions called from C with `#[no_mangle]` (`#[unsafe(no_mangle)]` in Rust 2024).

### Handling C Data in Rust
- **Use `#[repr(C)]` for C-compatible memory layout** (Rust is otherwise free to reorder struct fields).
- Strings: **use `CString` for owned strings and `CStr` for borrowed strings** (NUL-terminated).
- Pointers crossing FFI are raw pointers with no compiler-enforced lifetimes.

### Lifetimes and Memory
- **Allocate and free memory on the same side of the FFI boundary** (`malloc`/`free` on the C side; Rust allocator on the Rust side), because allocators may differ.
- **Wrap C-allocated memory in an RAII struct implementing `Drop`** (Item 11) to prevent leaks and keep `unsafe` out of the rest of the application.
- **Encapsulate all `unsafe` FFI calls inside safe Rust wrappers.**

### Calling Rust from C
- Export with `#[no_mangle] pub extern "C" fn ...`.
- Because all C symbols share one global namespace, **prefix exported symbol names** (e.g., `mylib_...`).
- Return heap-allocated pointers, never stack pointers: transfer ownership with `Box::into_raw` and provide a matching Rust deallocation function that calls `Box::from_raw`.
- **Never let a `panic!` unwind across an FFI boundary** (always undefined behavior); catch panics with `std::panic::catch_unwind` (Item 18).
- For standard C library functions, use the `libc` crate instead of writing declarations yourself.

**Things to Remember**
- Interoperating with other languages uses C as the lowest common denominator, placing all symbols in a single global namespace.
- To minimize FFI hazards:
  - Wrap `unsafe` FFI code in safe Rust wrappers.
  - Allocate and free memory consistently on the same side of the boundary.
  - Use C-compatible data layouts (`#[repr(C)]`).
  - Use fixed-size integer types.
  - Use the standard library's FFI helpers (`CString`, `CStr`, etc.).
  - Prevent `panic!` from unwinding out of Rust.

---

## Item 35: Prefer `bindgen` to Manual FFI Mappings

**Key Points**
- Keeping C and Rust declarations synchronized should be automated. **`bindgen` parses C headers and generates matching Rust declarations.**
- Can be run manually or from `build.rs`, pulling the output in with `include!(concat!(env!("OUT_DIR"), "/bindings.rs"))`.
- **Use `bindgen` for anything beyond trivial FFI declarations.** If a C definition changes, the C compiler catches mismatches with C headers, but nothing catches drift in hand-written Rust declarations. Code generation keeps them in sync.
- **If generated bindings are checked into version control, add a CI step that regenerates them and fails on any diff.**
- Particularly valuable for large C APIs with huge headers.
- Do not expose raw `bindgen` output directly—**isolate the `unsafe` bindings in a dedicated layer (such as a `-sys` crate) and build a safe idiomatic Rust wrapper on top**, letting the rest of the program follow Item 16.
- **C++ interop**: `bindgen` supports only a subset of C++. For safer (though scoped) C++ integration, consider the **`cxx` crate**.

---

## From the Afterword

- The goal of these guidelines is to help you become a fluent, productive Rust programmer.
- When depending on an existing non-Rust library, "Rewrite it in Rust" (RiiR) is always an option—just do not underestimate the effort required to reproduce a mature, battle-tested codebase.
