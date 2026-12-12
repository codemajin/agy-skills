# Boundaries and Design Patterns

Source: *Clean Architecture* (2017), Chapters 17–28.

## Where to Draw Boundaries
- Between **policy** (business rules) and **details** (GUI, DB, frameworks, external services).
- **Axes of change**: Between things that change for different reasons or at different rates (SRP applied at the architectural level).
- GUI and DB are plugins to business rules; dependency arrows point toward business rules.
- Premature decisions (locking in a DB schema or framework first and shaping the entire system around it) create coupling. A good architect defers decisions about details to keep options open.
  Example: FitNesse kept deferring MySQL integration and ultimately discovered file-based persistence was enough.

## Anatomy of Boundaries (Ascending Cost and Isolation)
| Form | Example | Communication Cost |
|---|---|---|
| Source-level | Modules inside a monolith; function calls + polymorphism | Lowest |
| Deployment-level | JAR / DLL / shared library / crate in the same process | Low |
| Local process | Separate processes via sockets, shared memory, or pipes | Medium |
| Service | Over the network | Highest |

- Dependency direction (lower level → higher level) obeys the same rule in every form. Physical separation is meaningless if logical coupling remains.
- Good architecture lets you change the separation mode later (monolith ⇔ services).

## Humble Object Pattern
- Split behavior into a hard-to-test part and an easy-to-test part, making the hard-to-test part as simple as possible.
- Examples:
  | Hard to Test (Humble) | Easy to Test (Logic) |
  |---|---|
  | View (screen rendering) | Presenter (formatting dates/currency, computing button enable/disable flags → View Model) |
  | DB Gateway implementation (SQL execution) | Interactor (accesses data via Gateway interface) |
  | ORM / Data Mapper | — (ORMs belong in the DB layer; an "ORM" returns data structures, not true domain objects) |
  | Service Listener (receiving & deserializing) | Handler / Use Case |
- Humble Objects naturally appear at architectural boundaries.

## Partial Boundaries (Avoiding Full Boundary Cost)
A full boundary requires bidirectional interfaces, input/output data structures, and independent build components—which is expensive.

| Strategy | Description | Pros | Cons |
|---|---|---|---|
| Skip the last step | Design a full boundary, but build and deploy in the same component | Easy to split later | Nearly the same design effort; degrades over time without discipline |
| One-dimensional boundary (Strategy) | Place an interface on the higher-level side and inject the implementation | Inexpensive; swappable in tests | Nothing prevents reverse dependencies (relies on discipline) |
| Facade | A single class wraps calls to a subsystem | Cheapest | No DIP; callers transitively depend on the subsystem |

- Recommendation: Watch where boundaries are likely to be needed, start with a Partial Boundary, and upgrade to a full boundary when pain signals appear (rippling changes, testing friction, team conflicts).

## Layers and Boundaries (The *Hunt the Wumpus* Example)
- Language (English/Spanish), delivery mechanism (console/SMS/Web), game rules, data persistence—each is its own axis of change.
- Finding more than four circles of boundaries is normal, but making every one a full boundary is too expensive.
- Architects continuously weigh the cost of adding a boundary now against the cost of adding it later as the system evolves.

## The Main Component
- `main` is the lowest-level policy and the **dirtiest component** in the system.
- It creates all Factories, Strategies, and global configuration, wires DI, and hands control to the high-level abstract portion of the app.
- `main` itself is a plugin. You can have different `main` components per environment (dev, test, prod, country, customer).
- Never scatter `new ConcreteImpl()` or DI container lookups (Service Locator) outside `main`.

### One `main` per Entry Point
- Treat the web server, batch jobs (cron / Kubernetes CronJob / scheduler), CLI, queue consumers, and tests as separate `main` components—all in the outermost circle.
- Extract shared wiring into `main/wiring.py` (or `composition.ts`, etc.), and have each entry point call it and add only its own Adapter (HTTP router, CLI arg parser, scheduler registration).
- Write batch jobs as Use Cases too (e.g., `NotifyOverdueLoans.execute()`). That way, an admin web endpoint for manual re-runs can invoke the exact same Use Case.

### When the Framework Owns the Entry Point (Next.js, Rails, Django, Spring Boot, Laravel, etc.)
- When you cannot write your own `if __name__ == "__main__"` or `main()`, the **framework's startup hook or configuration module** acts as the composition root:
  - **Spring Boot**: `@Bean` methods in `@Configuration` classes
  - **Django**: `ready()` in `apps.py`, or a `container.py` wired from `settings`
  - **Rails**: `config/initializers/*.rb`
  - **FastAPI**: Call `build(settings)` in `main/web.py` to assemble use cases and pass them into router factories such as `make_router(borrow_book)` (closures). If using `Depends()`, restrict it to calling a `main`-provided `get_borrow_book()` provider—the use case itself never knows about `Depends`.
  - **Next.js (App Router)**: Create `src/composition.ts` (marked with `import "server-only"`) imported by Route Handlers, Server Actions, and Server Components. Instantiate and cache concrete objects at module scope and expose getters like `getBorrowBook()`.
- Framework handlers (Route Handlers, Server Actions, Controllers) belong to Interface Adapters: they only translate input into Input Data and call the use case, with no business decisions.
- Keep framework-mandated directories (`app/`, `app/controllers`) thin as a delivery layer, and place purpose-screaming feature directories (e.g., `src/lending/`) alongside them.

## Cross-Feature Dependencies
In a "feature × circle" layout, Feature A's use case will inevitably need data from Feature B (e.g., `lending` needs to know if a `membership` account is suspended).

- **Never import another feature's internals directly.** If A's Use Case imports B's Entity or Repository, the two features collapse into one monolith.
- **Define a port in A, and have A's Adapter call B's public API** (Partial Boundary: Strategy). B explicitly exposes public queries or use cases (e.g., `membership.application.queries`) and treats everything else as private. Translate the result into the shape A needs (e.g., `is_active: bool`).
- **Keep dependencies unidirectional** (ADP). Mutual dependency is a sign of a misplaced boundary or a missing shared concept.
- **Shared Kernel**: Small, stable primitives used across all features—such as ID types, `Clock`, or `Money` value objects—may live in a shared module. Because it is hard to change (low instability `I`), keep it small and abstract (SAP). Never let business rules accumulate there.
- **Table ownership**: Even when sharing one database in a monolith, assign exactly one owning feature per table. Only the owner writes to that table; other features read through the owner's public API or a read-only view. Violating this reproduces the decoupling fallacy inside a monolith.
- **Cross-feature transactions**: Within a single DB, one use case may coordinate multiple features' Repositories inside the same Unit of Work (up to Level 2), provided one feature clearly owns the use case. When stronger feature independence is needed (Level 3 or future service extraction), move to domain events and eventual consistency.

## Services (Microservices)
- Services are **not an architecture**—they are a decoupling mechanism (the most expensive boundary).
- **The Decoupling Fallacy**: Services sharing data structures (DB schemas, message formats) remain tightly coupled despite running in separate processes.
- **The Fallacy of Independent Development and Deployment**: Cross-cutting feature changes still force coordinated changes across services.
- **The Kitty Problem**: Adding "kitten delivery" to a ride-hailing system forces changes across every functionally split service.
  Fix: Structure each service internally with clean component boundaries (OCP, Strategy/Template Method, plugins) so new features can be added as new components.
- Handle cross-cutting concerns via internal component boundaries rather than service boundaries.

## The Test Boundary
- Tests sit in the outermost circle of the system. Production code never depends on tests.
- **The Fragile Tests Problem**: Tests coupled to GUI selectors, DB schemas, or HTTP formats break en masse on unrelated changes and end up ignored.
- Countermeasures:
  - **Testing API**: Expose a clean way to drive business rules directly (e.g., calling Use Case Input Ports from tests), bypassing security, DB, and UI.
  - Do not mirror production structure 1-to-1 in tests (one test per class/method). Test behavior instead.
  - Substitute ports with in-memory implementations / fakes (state-based fakes are more resilient than heavy mocking).
- Design for testability from the start.

## Testing Layers by Boundary
| Target | Test Type | Dependencies |
|---|---|---|
| Entity | Unit test | None |
| Use Case | Unit test | Port fakes |
| Gateway implementation | Integration test | Real DB (e.g., container) |
| Controller / Presenter | Unit or lightweight integration | Use Case fakes |
| Whole system | E2E (few) | Everything |
