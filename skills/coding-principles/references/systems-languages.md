# Language-Specific Guidance: Non-Inheritance Languages

Targets: C, Go, Rust

These languages do not have class-based inheritance (Go has struct embedding, Rust has traits, and C has no inheritance feature at all). As a result, SOLID principles—especially LSP and OCP—map to different mechanisms. Apply the priority framework in `SKILL.md` while accounting for the idioms below.

## C

- **SRP**: Without classes, the units of responsibility are functions and files (translation units). Ask whether a function or `.c` file has a single reason to change, and watch for unrelated features accumulating in the same `.c` file.
- **OCP / DIP**: Create extension points using function pointers (or a manual vtable struct grouping related function pointers). Instead of continually adding `case` arms to an existing `switch`, consider registering a new entry in a function-pointer table. However, function pointers do not outrank YAGNI/KISS: if the `switch` is unlikely to grow, keep the plain `switch`.
- **LSP**: Not directly applicable without class inheritance, but when multiple callbacks share a function-pointer signature and are swapped interchangeably, every implementation must preserve the caller's assumptions (parameter semantics, return value ranges, error conventions)—which acts as de facto LSP.
- **CQS**: Returning an error code while mutating state through pointer parameters technically mixes command and query. In C, this is the idiomatic error-handling pattern and should not be treated as a CQS violation to eliminate.

## Go

- **SRP**: The primary units of responsibility are structs and packages. Check whether each package groups code that changes for a single reason.
- **ISP**: Go interfaces are satisfied implicitly (structural typing), making ISP especially natural. The standard Go idiom—defining small interfaces on the consumer side—is ISP in practice. Never pre-define large interfaces up front.
- **OCP**: Adding a new struct that satisfies an interface extends behavior without modifying existing code. Avoid premature abstraction when only one implementation exists; the Go maxim *"don't design with interfaces, discover them"* aligns directly with YAGNI.
- **LSP**: Struct embedding is delegation, not inheritance, so classic inheritance-based LSP violations (like overriding a method with stricter preconditions) generally do not occur. Still, be mindful that an embedded method invoked in a different context may not match the contract callers expect.
- **DIP**: Pay attention to Go's inversion of ownership: the consumer (caller) defines the interface, while the provider simply exposes a concrete struct and its methods without knowing about the interface. Having the high-level module own the interface aligns directly with DIP.

## Rust

- **SRP**: The units of responsibility are structs and modules (`mod`). Check whether a struct packs unrelated responsibilities into its fields and methods. Designing ownership (who owns what data) ties directly into SRP.
- **OCP / DIP**: Create extension points with traits plus generics (static dispatch) or `dyn Trait` (dynamic dispatch). Prefer generics when runtime swapping is unnecessary (zero dispatch overhead); use `dyn Trait` when runtime substitution is needed (plugin architectures, test mocks).
- **LSP**: Without class inheritance, LSP translates to the behavioral contract of trait implementations. When a trait has multiple implementations, all of them must honor the same assumptions (method semantics, error conditions, no-panic guarantees, etc.).
- **Alternative pattern (the expression problem)**: Choose your representation based on whether you expect to add new *data variants* or new *operations*. If the set of variants is fixed and you want to add new operations easily, use `enum` + `match` (closed data, open functions). If you want to add new variants easily, use traits (open data). Decide which axis needs to be open for extension before applying OCP.
- **CQS**: Rust's ownership model reinforces CQS naturally: methods taking `&self` are queries, while methods taking `&mut self` are commands, largely enforced by the borrow checker. When returning a value while mutating state (such as `Vec::pop`), follow the practical exceptions established by the Rust standard library.
