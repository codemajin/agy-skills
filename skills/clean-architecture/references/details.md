# Decoupling Details (DB / Web / Frameworks / Embedded)

Source: *Clean Architecture* (2017), Chapters 29–32.

## The Database Is a Detail
- The **data model** (structure and relationships of business data) is architecturally significant. **Database technology** (RDBMS, NoSQL, files, in-memory) is a detail.
- RDBMS tables, indexes, and caches evolved to work around slow rotating disks—business rules should not care about them.
- What to do:
  - Define Repository/Gateway interfaces in the Use Case layer using Entity vocabulary (e.g., `findOverdueLoans(asOf)`, never `query(sql)`).
  - Place implementations in the Adapter layer. Confine ORM models, sessions, and SQL there, translating to and from Entities.
  - Define transaction boundaries per use case, but access the transaction API through an abstraction (such as a Unit of Work port).
  - Translate DB-specific exceptions in the Adapter into inner-circle exceptions (e.g., `OrderNotFound`).
- Performance matters, but it is a low-level concern confined to the data store layer. Heavy read-only queries may project directly from the Adapter into Output Data through a query port in the Use Case layer.

## Side Effects and Transactions
Side effects such as sending emails, calling external APIs, or publishing messages must be ordered carefully relative to DB transactions.

| Approach | How It Works | When to Use |
|---|---|---|
| Send after commit | The use case calls the notification port after `uow.commit()`. If sending fails, the business state is already committed | Default for Levels 1–2 when best-effort notifications are acceptable |
| Outbox | Write the pending message to an `outbox` table inside the same transaction; a separate worker dispatches it | When dropped messages are unacceptable. Switching requires swapping only the notification port implementation and `main` |
| Domain Events | Entities record events; the use case (or UoW) dispatches them after commit | When side effects multiply or when decoupling cross-feature reactions |

- Never dispatch external side effects before commit (a rollback would notify the outside world about something that never happened).
- Whether a notification failure returns HTTP 500 is a business decision owned by the Use Case—never let the Adapter silently swallow it.

## Concurrency and Invariants
- Entities own the **decision** for invariants such as *"do not exceed the loan limit"* or *"do not lend the same copy twice."*
- Under concurrent requests, Entity checks alone can be bypassed (both requests read "4 active loans"). The Adapter **enforces** the invariant using database mechanisms: unique constraints / partial unique indexes, row or advisory locks, or optimistic locking via a version column.
- The Adapter translates DB constraint exceptions (`IntegrityError`, `StaleDataError`, etc.) into inner-circle exceptions (`CopyNotAvailable`, `ConcurrentUpdate`). The use case never knows which DB mechanism was used.

## Async and Concurrency
- Decide whether use cases are `async` based on the language and framework's I/O model, and keep port signatures consistent (e.g., all `async def` or all synchronous in Python).
- **Python + FastAPI**: Synchronous use cases with `def` endpoints (executed in a thread pool) are simple and sufficient for Levels 1–2. When high concurrency is required, align ports and use cases on `async def` and confine async drivers (e.g., `asyncpg`) to Adapters—do not mix both styles.
- **TypeScript / Rust (tokio)**: Defining ports with `Promise` / `async fn` from the start is idiomatic.
- **Go**: Write synchronous use cases taking `context.Context` as the first parameter and forwarding it to Adapters. Handle concurrency in callers or inside Adapters.
- Sync or async, the Dependency Rule never changes: never bring event loops or runtime types (such as `asyncio.Task`) into Entities.

## The Web Is a Detail
- Computing history oscillates between centralized and distributed models. The Web is just one era's **delivery mechanism**.
- Describe Use Cases purely as input data → processing → output data, with zero awareness of HTTP, JSON, sessions, or cookies.
- Keep Controllers (web handlers) as thin Adapters that only convert HTTP Request → Input Data and Output Data → HTTP Response.
- A good litmus test: can the same Use Case be reused from a CLI, gRPC handler, queue consumer, or batch job?
- Verify authentication at the outer boundary and pass simple data inward (authenticated user ID / roles). When authorization ("who is allowed to do what") is a business rule, evaluate it inside the Use Case or Entity.

## Frameworks Are Details
- Framework authors do not know your specific problem. The relationship is an **asymmetric marriage**: you commit deeply to them, while they promise you nothing.
- Risks: base-class inheritance or annotations bleeding into Entities; framework constraints fighting your domain as it grows; framework pivots, abandonment, or breaking upgrades.
- Countermeasures: **Do not marry the framework.**
  - Keep frameworks in outer circles (Frameworks & Drivers and Adapters).
  - Never inherit framework base classes or attach framework annotations to Entities.
  - Confine DI container configuration and injection annotations (`@Autowired`, `Depends()`, etc.) to `main` and Adapters; Use Cases simply accept dependencies via constructor arguments.
  - Use framework-specific validators (e.g., Pydantic, Bean Validation) at the input-boundary Adapter, while Entities enforce business invariants themselves.
- Exception: It is fine to "marry" the language's standard library or de facto standard extensions (C++ STL, Java standard library, etc.)—just make that decision consciously.

## Clean Embedded Architecture
- *"Although software does not wear out, firmware can be made obsolete by hardware."* Separate software from firmware.
- **Target-hardware bottleneck**: Code that can only be tested on physical hardware slows development to a crawl.
- Layering: Software → OSAL → OS → HAL → Firmware → Hardware
  - **HAL (Hardware Abstraction Layer)**: Abstract in terms of services the application needs—e.g., `Indicate_LowBattery()` instead of `Led_TurnOn(5)`.
  - **OSAL (OS Abstraction Layer)**: Isolate RTOS dependencies so OS migrations stay localized.
  - Confine processor-specific headers, register names, and compiler extensions to the HAL/firmware side.
- In C, achieve polymorphism via headers (interfaces), link-time implementation swapping, and structs of function pointers.
- Enable off-target testing by substituting implementations through interfaces rather than littering code with conditional compilation (`#ifdef`).
