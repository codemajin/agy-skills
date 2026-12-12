---
name: clean-architecture
description: >
  Designs, implements, reviews, and refactors application layer and module/package architectures
  using Robert C. Martin's Clean Architecture (Dependency Rule, concentric circles of Entities,
  Use Cases, Interface Adapters, and Frameworks & Drivers, Input/Output Ports, Humble Object,
  Partial Boundaries, Main Component, Test Boundary, Component Principles REP/CCP/CRP/ADP/SDP/SAP,
  Screaming Architecture, and packaging/enforcement strategies). Use when decoupling business logic
  from databases, web frameworks, UIs, or external APIs; improving testability of logic coupled to
  I/O; resolving cyclic module dependencies; preparing for framework or database migrations;
  evaluating service boundaries; or reviewing overall application structure in any language
  (Python, TypeScript, Go, Java, Kotlin, C#, Rust, embedded C/C++). Pair with coding-principles
  for class-level SOLID/YAGNI decisions.
---

# clean-architecture

Use Clean Architecture not as a ritual of creating four layers, but as a **decision framework for managing dependency direction to lower the cost of change**.

## Core Stance

- The goal of architecture is to minimize the human resources required to build and maintain a system. Layers and interfaces are only means to that end.
- There is only one true essence: the **Dependency Rule**. The number of circles, their names, and directory names are secondary (Uncle Bob himself states that *"the circles are schematic"*).
- **Policy** (business rules) is the value of the system; databases, the web, frameworks, and UIs are **details**. Make details plugins to policy.
- Boundaries have real costs. The book itself acknowledges the trade-off with YAGNI via **Partial Boundaries**. **Choose the right adoption level for the project's scale, and strengthen boundaries only when needed.** Preventing over-engineering is just as much a responsibility of this skill as enforcing clean boundaries.

## Core Rules

### 1. The Dependency Rule
> Source code dependencies can only point inwards.

Nothing in an inner circle can know **anything at all** about something declared in an outer circle. Specifically, any of the following inside an inner circle is a violation:

- `import` / `using` / `use` statements pointing to outer modules
- Types, base classes, or annotations/decorators from frameworks, ORMs, HTTP libraries, or DB drivers
- Outer exception types (e.g., `HTTPException`, `SQLAlchemyError`), or direct reads of outer configuration / environment variables
- Framework-generated data formats (ORM row objects, HTTP `Request` objects)

### 2. The Four Circles

| Circle (Inner → Outer) | What Belongs Here | What Does Not Belong Here |
|---|---|---|
| **Entities** | Critical business rules and data that would exist even without a computer (e.g., interest calculation, inventory allocation invariants) | Persistence, presentation, application-specific workflows |
| **Use Cases** | Application-specific workflows (input → Entity operations → output). Also owns Input Port, Output Port, and Gateway interfaces | UI appearance, SQL, HTTP |
| **Interface Adapters** | Controllers, Presenters, View Models, Gateway/Repository implementations. Format translation only | Business decisions |
| **Frameworks & Drivers** | Web frameworks, databases, external SDKs, `main` (wiring) | Business rules |

You are not restricted to four circles. Add more if there are more axes of change, or merge Adapters and Frameworks in small apps. What you must preserve is the direction of dependencies.

### 3. Crossing Boundaries
- Control flows outward → inward → outward (Controller → Use Case → Presenter/Gateway), yet source code dependencies always point inward. Where control points outward, invert the source dependency via **Dependency Inversion**: the inner circle (Use Case layer) defines an interface (port), and the outer circle implements it.
- **Ports are owned by the consumer (inner circle) and named in the inner circle's vocabulary** (`OrderRepository.save(order)` ✓ / `PostgresClient.execute(sql)` ✗).
- Data crossing boundaries must be **simple data structures** (DTOs, structs, plain arguments). Never pass Entities, ORM rows, or HTTP Requests across boundaries. Shape the data in the form **most convenient for the inner circle**.

### 4. Humble Object
At every boundary, make the hard-to-test part (View, SQL execution, message listener) as thin (*humble*) as possible, and push logic to the easy-to-test side (Presenter, Use Case). Keep business logic out of Controllers, Gateways, and Views.

### 5. `main` Is the Dirtiest Detail
Gather all concrete instantiation and wiring (DI) into `main` (the composition root). Only `main` is allowed to know about every concrete implementation. Having multiple `main` components (e.g., production, test, batch) is completely normal.

For details, see [references/layers-and-dependency-rule.md](references/layers-and-dependency-rule.md) and [references/boundaries-and-patterns.md](references/boundaries-and-patterns.md).

## Choosing the Adoption Level (Always Do This First)

Before designing or reviewing, decide and state the adoption level for the target. When in doubt, start lower.

| Level | Typical Target | What to Do |
|---|---|---|
| **0: Awareness Only** | Throwaway scripts, PoCs, CRUD with almost no logic | No layer splitting. Simply avoid embedding business decisions in HTTP handlers or SQL; pass clock and external APIs as arguments |
| **1: Lightweight** | Small-to-medium apps, partial logic, single team | Split into 2 zones: domain/use cases vs. everything else. Put ports only around external I/O (DB, external APIs, clock, randomness, files). Use Partial Boundaries (Strategy / skipping the last step) |
| **2: Standard** | Domain logic is core, multi-year lifespan | Separate the 4 circles. Define Input/Output data structures. Package by use case (Screaming Architecture). Enforce dependency direction via linter or architecture tests |
| **3: Strict** | Large scale, long-lived, multiple teams, high testability or independent deployment needs | Separate circles/components into build units (modules/packages/crates/assemblies) enforced by the compiler. Manage the dependency graph with component principles and metrics |

### Selection Rules
- **Priority of decision factors**: (1) Volume and complexity of domain logic → (2) Expected lifespan → (3) Number of teams / need for independent deployment → (4) Need to swap external dependencies or testability requirements. If logic is thin, cap at Level 1 even if the lifespan is long. Reserve Level 3 for multi-team projects or independent release requirements (a single team rarely needs more than Level 2 even for a long-lived app).
- **Level 0 vs. Level 1 boundary**: If there is even one business decision beyond "validate input, save, and display" (state transitions, limits, deadlines, calculations, multi-entity invariants), choose Level 1. Single-field format/required checks and simple cross-field checks like `return_date >= borrow_date` count as input validation, not business decisions. As a lifespan guideline, under 1 year can use Level 0; 1 year or more warrants Level 1+.
- **Level 1 vs. Level 2 boundary**: If there are multiple business decisions involving state transitions or multi-entity invariants, they are expected to grow (a core evolving domain), and the system will run for 1+ years, choose Level 2. If decisions are few and unlikely to grow, choose Level 1.
- **Vary levels per feature**: It is completely normal to use Level 2 for the core domain and Level 1 for surrounding CRUD features.
- **When information is missing**: Do not stall by asking unnecessary questions; make reasonable assumptions and state them explicitly under *Assumptions*. Only add a brief note on what would change if an assumption turned out differently when that change would shift the adoption level.
- **Interpreting "build it properly with Clean Architecture"**: Treat this first as a request for high-quality, maintainable code, and respond at the appropriate adoption level. Do not force full Level 2 ceremony unless the user explicitly asks for all four circles.
- **When the user's request disagrees with the recommended level**: If a user asks for "full Clean Architecture" on a simple CRUD app, present the assessed level as your recommendation and explain why. Then clearly show the delta (what extra components the higher level requires) and the signals for leveling up later. If the user explicitly chooses the higher level with a reason (e.g., learning), follow their choice—never silently ignore their request.
- Never recommend Level 2+ for simple CRUD.

## Workflows

### A. New Architecture Design
The "Level" column shows which adoption levels require each step. For out-of-scope levels, skip the step and write a single line `None (<reason>)` in the corresponding output section.

| # | Step | Level |
|---|---|---|
| 1 | **State assumptions and choose the adoption level** (using the table and rules above). State any assumptions explicitly. Decide here if levels vary per feature | All |
| 2 | **Identify actors and use cases**. Here, *actor* follows the SRP definition (a group of people who request changes). Often matches system users, but also includes non-operating actors such as operations staff who set policy rules. Separate use cases per actor | All (Level 0: list only) |
| 3 | **Identify business rules**. Place rules and data that would exist without a computer in Entities, and app-specific workflows in Use Cases. At Level 0, gathering them into a single file of pure functions that imports no frameworks is enough | All |
| 4 | **List external I/O and decide which become ports**. DB, external APIs, email, queues, clock, randomness, ID generation, files, config. Make something a port if you want to swap it in tests or may replace it later. Do not abstract pure internal logic. At Level 0, simply pass clock etc. as arguments | 1+ |
| 5 | **Decide boundary strength**. Full boundary vs. Partial Boundary (skipping the last step, Strategy, Facade). When multiple features exist, also decide how they communicate (see *Cross-Feature Dependencies* in [references/boundaries-and-patterns.md](references/boundaries-and-patterns.md)) | 1+ |
| 6 | **Design the package structure**. Top-level directories should scream the system's purpose—avoid a bare `controllers/ services/` layout. If the framework dictates a directory (Next.js `app/`, Rails, Django), keep it as a thin delivery layer and place screaming feature directories alongside it. Read [references/packaging-and-enforcement.md](references/packaging-and-enforcement.md) | All |
| 7 | **Design `main` (wiring)**. Manual DI vs. DI container (manual is enough for small apps). Create a separate `main` per entry point (Web, batch, CLI). When the framework owns the entry point, see *Main Component* in [references/boundaries-and-patterns.md](references/boundaries-and-patterns.md) | 1+ |
| 8 | **Define the testing strategy**. Unit-test Entities and Use Cases without frameworks (substituting ports with in-memory fakes); integration-test Adapters. Do not couple tests to UI or DB structure (Test Boundary) | All |
| 9 | **Choose dependency enforcement**. Mandatory for Level 2+. For Levels 0–1, noting a lightweight optional safeguard (e.g., a single `no-restricted-imports` rule) is sufficient | All (0–1 optional) |

When side effects (e.g., sending email) interact with transactions, async I/O, or batch entry points, read [references/details.md](references/details.md).

### B. Reviewing Existing Code
1. **State assumptions and determine the adoption level**. Note any files outside the review scope as *Unverified* under Assumptions. Evaluate strictly against that level (do not fault Level 0 code for lacking a Use Case layer).
2. **Classify each module by its actual role, not its directory name**. For example, if `api/` calls an external HTTP API, it is an outbound Gateway/Adapter, not an inbound Controller.
3. **Build the dependency graph**. Collect imports, trace arrows, and look for inward-to-outward references or inner references to frameworks, ORMs, or HTTP types. Use the detection signals in [references/anti-patterns.md](references/anti-patterns.md) (for small codebases, reading files directly is fine).
4. **Inspect data crossing boundaries**. Check whether Entities, ORM models, or HTTP Requests are passed or returned directly.
5. **Check where logic lives**. Look for business decisions inside Controllers or Gateways, or anemic Entities (getters/setters only) with rules scattered across use cases.
6. **Check testability**. Can use cases be tested without a DB or web server? Are clock or randomness called directly?
7. **Check for cyclic dependencies** (ADP). Compute I / A / D metrics ([references/component-principles.md](references/component-principles.md)) only when there are 5+ independent components (packages/modules) or when the user asks; for smaller codebases, cycle detection alone is enough.
8. **Check for over-engineering**. Look for single-implementation interfaces with no reason to swap, identical DTOs duplicated across layers, or pass-through use cases everywhere. If none, explicitly write `None`.
9. **When one root cause triggers multiple findings** (e.g., a single import causes both a Dependency Rule violation and a cycle), list them as separate rows and note `Resolved by fixing #n` in the dependent finding's fix.
10. **Out-of-scope observations** (bugs, transaction bugs, security issues) go in a brief section at the end rather than mixed into Clean Architecture findings.
11. Report using the **Review Output Format** below.

### C. Refactoring (Incremental Migration)
Never do a big-bang rewrite; keep the system working at every step.
1. Add outer characterization tests for critical untested behavior.
2. **Extract external I/O behind ports** (hide DB access behind a Repository interface; replace `now()` with a `Clock`).
3. **Extract use cases from handlers**. Strip HTTP/framework types and define Input/Output data structures.
4. **Move business rules into Entities** (resolve anemic domain models).
5. **Enforce dependency direction** (linter, architecture tests, or module boundaries).
6. Run tests after every step. Building new features in the new structure first (Strangler Fig) is also effective.

## Practical Judgment Guidelines

- **Purity vs. Pragmatism**: Never compromise dependency direction. You may, however, reduce the number of layers, DTOs, and interfaces to fit real demand.
- **Simplified Presenter / Output Port**: In Web APIs, having a Use Case `return` Output Data and letting the Controller (or a presenter function) map it to an HTTP response is usually enough—dependency direction is still preserved. Use a strict Output Port + Presenter when there are multiple output destinations or the use case must control presentation flow.
- **Mapping overhead**: Converting types at boundaries is the principle, but duplicating identical DTOs across three layers is excessive. Reduce boilerplate by reusing an input Command directly as Use Case Input Data, or projecting read-only queries directly from the DB into Output Data (CQRS-style read simplification).
- **Sharing Entities and ORM models**: Acceptable at Levels 0–1, provided framework base classes or annotations do not distort Entity rules. At Level 2+, separate them and map inside the Gateway implementation.
- **Pass-through use cases**: Omitting empty read-only use cases causes little harm. Write-side use cases are still worth keeping as the home for app-specific rules (authorization, transactions, notifications).
- **Policy values (loan limits, due-day windows, maintenance hours)**: Since business or operations staff change these, do not hardcode them in Entities or Use Cases. Wrap them in a value object (e.g., `Policy`) created from configuration in `main` and injected. Business policy values belong to Entities; operational policy values (e.g., service hours) belong to Use Cases.
- **Concurrency and invariants**: For invariants that can be broken under concurrent execution (e.g., loan limits, double-lending), place the **decision** in the Entity and have the Adapter **enforce** it with DB constraints, locks, or optimistic locking (see [references/details.md](references/details.md)).
- **Cross-feature dependencies**: Never import another feature's internals directly from inside a feature. Fetch needed data through a port calling the other feature's public API. See [references/boundaries-and-patterns.md](references/boundaries-and-patterns.md).
- **Microservices**: Service splitting is a deployment mechanism, not an architecture. Services coupled by shared data structures are not decoupled (*the decoupling fallacy*). Establish clean boundaries inside a single deployable unit first.
- **Do not marry frameworks**: Keep framework types in outer circles. Consciously depending on the language's standard library is fine.
- **Division of labor with `coding-principles`**: This skill operates at the module, layer, and component level. Consult `coding-principles` only when you face class-level decisions such as splitting a single class's responsibilities or judging an individual abstraction (YAGNI)—no need to load it every time.

## Severity Criteria (Reviews)

| Severity | Examples |
|---|---|
| **High** | Dependency Rule violations (inner code referencing outer circles, frameworks, ORMs, HTTP types, or outer modules), cross-layer cyclic dependencies, direct external I/O (DB / HTTP / email) inside inner circles |
| **Medium** | Direct calls to clock, randomness, ID generation, or environment variables (testability issues), leaky boundary data (returning Entities or ORM rows directly), misplaced logic (fat Controllers, anemic domain models), missing `main` composition root |
| **Low** | Naming or structure (non-screaming layout), missing automated enforcement, over-engineering |

Fixing **High** findings often resolves **Medium** findings as a side effect. Document the recommended sequence under *Recommended Fix Order*.

## Review Checklist

- [ ] Inner circles (Entities / Use Cases) do not import frameworks, ORMs, HTTP libraries, DB drivers, or outer modules
- [ ] Ports (interfaces) are defined inside the inner circle and named in its vocabulary
- [ ] Data crossing boundaries uses simple structures—no Entities, ORM rows, or Request/Response objects leak across
- [ ] Controllers, Gateways, and Views contain no business decisions (Humble Object)
- [ ] Entities hold business rules and enforce invariants in constructors/methods
- [ ] Use Cases can be unit-tested without a DB or web server (clock, randomness, ID generation are injectable)
- [ ] Concrete instantiation and wiring are consolidated in `main` (composition root)
- [ ] No cyclic dependencies exist between modules/components
- [ ] Top-level layout communicates the system's purpose (use cases / domain)
- [ ] Dependency rules are enforced by compiler, linter, or architecture tests (Level 2+)
- [ ] No excessive abstractions, layers, or DTOs relative to the adoption level

## Output Formats

For Level 1+, use the templates below and do not delete sections that do not apply—write a single line `None (<reason>)` so the reader knows which decisions were intentionally omitted.

### Design Proposal (Level 0)
```markdown
## Assumptions
## Adoption Level: 0 — <reason> (if it differs from user request, state the delta and signals to level up)
## Directory Structure
## Guardrails (where business decisions live and what that file must not import)
## Key Code Sketches (pure functions and the handler calling them)
## Testing Strategy
## Signals to Level Up to Level 1 and Required Changes
```

### Design Proposal (Levels 1–3)
```markdown
## Assumptions
## Adoption Level: <1–3> (per-feature if mixed) — <reason>
(If it differs from user request: delta vs. requested level and signals to level up)
## Actors and Use Cases
## Business Rules / Entities
## Port Inventory (Name / Owning Layer / Implementing Adapter / Reason to Abstract)
## Boundary Strength and Cross-Feature Communication
## Directory Structure
## Dependency Diagram (all arrows pointing inward)
## Key Code Sketches (Entity, Use Case, Port, Adapter, main)
## main (Wiring) and Entry Points (list of entry points, DI strategy; put code in Key Code Sketches)
## Testing Strategy
## Boundary Enforcement and Future Tightening/Relaxing Points
```

### Code Review
```markdown
## Assumptions (review scope, unverified files, assumptions)
## Assessed Adoption Level: <0–3> — <reason> (how the level shifts if assumptions change)
## Dependency Graph (derived from imports; highlight violating arrows)
## Findings
| # | Severity | Location | Violation / Issue | Basis (Rule) | Fix |
(Use the Severity Criteria table above)
## Over-Engineering (or "None")
## Strengths
## Recommended Fix Order
## Out-of-Scope Observations (if any: bugs, transactions, security)
```

## References (When to Read)

| File | When to Read |
|---|---|
| [references/layers-and-dependency-rule.md](references/layers-and-dependency-rule.md) | Designing or reviewing at Level 2+, or when you need details on each circle's responsibilities, Input/Output Ports, and boundary data structures |
| [references/boundaries-and-patterns.md](references/boundaries-and-patterns.md) | Deciding boundary strength, cross-feature dependencies, Humble Object, Partial Boundaries, `main` (including framework-owned entry points and batch jobs), service splitting, or test boundaries |
| [references/component-principles.md](references/component-principles.md) | Working with multiple independent components, cyclic dependencies, or stability/abstractness metrics |
| [references/details.md](references/details.md) | Decoupling databases, the web, frameworks, or embedded hardware (HAL/OSAL); handling side effects with transactions, concurrency, and async |
| [references/packaging-and-enforcement.md](references/packaging-and-enforcement.md) | Always read for new designs, and during reviews when commenting on layout or enforcement. Covers per-level, per-language, and mixed-level layouts plus automated enforcement |
| [references/anti-patterns.md](references/anti-patterns.md) | Always read during code reviews. Covers grep detection signals, common anti-patterns, fixes, and misconceptions |
| [references/code-examples.md](references/code-examples.md) | When writing code sketches. Read only the target language section from its table of contents (Python / UoW / TypeScript / Go / Java / Rust / Level 0) |
