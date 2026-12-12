# Language-Specific Guidance: Class-Based OOP Languages

Targets: Python, Java, C#, Ruby, C++

These languages provide classes, inheritance, and interfaces (or abstract classes) as first-class features, so SOLID principles map directly onto class design. Apply the priority framework in `SKILL.md` (KISS/YAGNI → DRY → SRP → OCP/LSP/ISP/DIP → CQS) while accounting for each language's idioms below.

## SRP

- **Python**: Responsibilities can be separated at the module (file) level, not just with classes. Before packing logic into a class, consider whether plain functions and module boundaries are enough.
- **Java / C#**: With one class per file as the norm, mixed responsibilities tend to show up as bloated files. Check whether the class name clearly reflects the single reason the class changes.
- **Ruby**: Modules (mixins) can separate cross-cutting concerns. Keep the primary responsibility on the class itself and consider extracting logging, validation, etc., into modules.
- **C++**: Separating headers from source files and organizing with namespaces also serve as tools for separating responsibilities.

## OCP

- Use abstract base types (Python `ABC`, Java/C# `interface`, C++ pure virtual functions) so new behavior is added via new subclasses or implementations rather than by growing branches in existing classes.
- Do not reflexively replace every type-based `switch`/`if` with polymorphism. Unless there is a concrete expectation that branches will grow, a straightforward `switch` is often easier to read (remember YAGNI comes first).

## LSP

- Once you inherit, derived classes must honor the base class contract: do not strengthen preconditions (never reject inputs the base class accepts), do not weaken postconditions (never relax guarantees on return values), and do not throw new exception types the base class does not declare or expect.
- **C++**: Watch out for object slicing when passing by value, which discards derived-class state and behavior. Handle polymorphic objects via pointers, references, or smart pointers.
- **Ruby / Python**: Without static type checking, LSP violations often surface only at runtime. Pay special attention to duck-typing traps where a derived method shares a name with the base method but expects different preconditions.
- **Java / C#**: The compiler catches signature mismatches in parameters and return types, but cannot catch semantic contract violations (stronger preconditions or weaker postconditions). Document contracts explicitly and verify them with tests.

## ISP

- **Java**: Prefer small, role-focused interfaces over monolithic ones (e.g., split `Readable` and `Writable` so read-only consumers are not forced to implement write methods).
- **C#**: Explicit interface implementation lets a single class satisfy multiple narrow interfaces while exposing only the relevant surface to each consumer.
- **Python**: `typing.Protocol` defines structural subtypes, allowing you to satisfy ISP without introducing inheritance hierarchies.
- **Ruby**: Include small, focused modules per use case rather than building one giant module.

## DIP

- Make high-level modules (business logic) depend on abstractions (interfaces, abstract classes, `Protocol`) rather than concrete classes, and inject concrete implementations from the outside (constructor parameters, DI containers, factory functions, etc.).
- **Java / C#**: DI containers (Spring, .NET DI, etc.) are well established, but avoid pulling in an entire framework for small codebases (KISS comes first).
- **Python / Ruby**: Duck typing enables lightweight DIP naturally—any object with matching methods can be substituted without explicit interface declarations. Test mocking is often the primary driver.
- **C++**: Achieve DIP via abstract classes + factory functions, or via templates (compile-time polymorphism). When runtime swapping is unnecessary, templates avoid runtime dispatch overhead.
