# Packaging and Dependency Enforcement

Source: *"Screaming Architecture"* (2011 blog post), *Clean Architecture* Chapter 21, and Chapter 34 (Simon Brown, *"The Missing Chapter"*).

## Screaming Architecture
- Top-level structure should **scream the purpose of the system** (its use cases and domain)—not the framework or technical layers.
- *"Frameworks are tools to be used, not architectures to be conformed to."*
- Litmus test: Can a new team member look at the top-level directories and immediately tell what the system does?

## Four Packaging Strategies (Simon Brown)
| Strategy | Layout | Assessment |
|---|---|---|
| Package by Layer | `web/ service/ repository/` | Easy to start, hides the domain, cannot stop Controller → Repository direct calls |
| Package by Feature | `orders/ customers/` containing all layers | Screams the domain, but if everything is `public`, boundaries are unenforced |
| Ports and Adapters | `domain/` (including ports) and `infrastructure/` | Makes inward dependency direction explicit |
| Package by Component | Groups business logic + persistence per feature, exposing only a public interface | Brown's recommendation; easiest for the compiler to enforce boundaries |

**The devil is in the implementation details**: Making every type `public` turns packages into mere folders rather than encapsulation boundaries—the architecture on the diagram stops existing in code. Enforce boundaries with access modifiers and module visibility.

## Level 0 and Level 1 Layouts
At Levels 0–1, do not create directories for each circle. The only rule is to gather business decisions into files that import neither frameworks nor databases.

### Level 0 (e.g., small Python web app)
```text
app/
├── inventory/
│   ├── rules.py        # Pure functions: validation, state checks, calculations; stdlib only
│   ├── repository.py   # SQL / ORM lives only here
│   └── routes.py       # Input translation → rules → repository; no business decisions
└── main.py
```
- Never read the clock inside `rules.py`; pass `today` as an argument.
- Do not create ports (`Protocol`) or DI wiring—`routes.py` may import `repository.py` directly.

### Level 1 (Two Zones: `core` vs. Everything Else)
```text
app/
├── inventory/
│   ├── core/           # Entities + Use Cases + Ports (stdlib only)
│   │   ├── item.py
│   │   ├── lend_item.py
│   │   └── ports.py    # ItemRepository, Clock
│   └── infra/          # Adapters: repository implementation, HTTP router
└── main.py             # Composition root
```

## Next.js (App Router) + TypeScript
Because Next.js mandates `app/` for routing, keep `app/` thin as a delivery layer and place purpose-screaming feature directories directly under `src/`.

### Levels 0–1
```text
src/
├── app/                           # Delivery layer: page.tsx / route.ts / calling Server Actions only
│   └── inquiries/{page.tsx, new/page.tsx, [id]/edit/page.tsx}
├── inquiries/                     # Feature (screams purpose)
│   ├── rules.ts                   # Pure functions (no next / react / DB imports)
│   ├── schema.ts                  # zod: FormData → input type (input boundary)
│   ├── actions.ts                 # "use server": validate → rules → repository → revalidatePath
│   └── repository.ts              # SQL / Prisma / Drizzle lives only here
└── db/client.ts
```
When leveling up to Level 1, split into `inquiries/core/` (Entities, Use Cases, `InquiryRepository` interface) and `inquiries/infra/` (Drizzle implementation), and wire them in `src/composition.ts`.

### Level 2
```text
src/
├── app/                           # Next.js (Frameworks & Drivers + Controller role)
│   └── loans/actions.ts           # Calls getBorrowItem().execute(...) and maps result for UI
├── lending/
│   ├── domain/                    # Entities (pure TS)
│   ├── application/               # Use Cases, Ports, Input/Output types
│   └── adapters/                  # drizzle-loan-repository.ts, mailer.ts
├── shared-kernel/                 # ID types, Clock
└── composition.ts                 # import "server-only"; concrete wiring (= main)
```

## Mixed-Level Layout (Core Feature at Level 2, Supporting Features at Level 1)
```text
src/library/
├── lending/                 # Level 2: domain / application / adapters
├── membership/              # Level 1: core / infra
│   └── core/queries.py      # Public API for other features (everything else treated as private)
├── catalog/                 # Level 1: core / infra
├── shared_kernel/           # Clock, ID types (default location; for a single feature, application/ports is fine)
└── main/{settings.py, wiring.py, web.py, batch_*.py}
```
In `import-linter`, split `layers` contracts by level (one contract for `lending`, and a second contract with `containers = membership, catalog` and `layers = infra, core`). Align `ignore_imports` paths with the actual public API (e.g., `library.membership.core.queries`).

## Recommended Directory Layouts (Level 2: Feature × Circle)
Slice by feature (use-case group) first, then by circle inside each feature. For small apps, omit the feature level.

### Python
```text
src/library/
├── lending/                    # Feature (screams purpose)
│   ├── domain/                 # Entities (stdlib only)
│   │   └── loan.py
│   ├── application/            # Use Cases + Ports + Input/Output Data
│   │   ├── ports.py            # LoanRepository(Protocol), Clock(Protocol)
│   │   └── borrow_book.py
│   └── adapters/               # Interface Adapters
│       ├── sqlalchemy_loan_repository.py
│       └── http_router.py      # FastAPI router (Controller)
└── main.py                     # Composition root
```
Enforcement: `import-linter` (`layers` / `forbidden` contracts), `pytest-archon`, `tach`.

### TypeScript (Node.js / Express / NestJS)
```text
src/
├── lending/
│   ├── domain/            # member.ts, loan.ts, policy.ts
│   ├── application/       # ports.ts, borrow-book.ts (including Input/Output types)
│   └── adapters/          # http/router.ts, persistence/prisma-member-repository.ts
├── shared-kernel/
└── main.ts                # Wire and listen
```
In NestJS, `@Module` `providers` serve as wiring. Keep `@Injectable()` decorators in Adapters and wiring, leaving Use Cases as plain classes constructed via `useFactory`.
Enforcement: `dependency-cruiser` (`forbidden` rules), `eslint-plugin-boundaries`, ESLint `no-restricted-imports`, TypeScript project references (`references`) per layer.
```js
// .dependency-cruiser.js (excerpt)
forbidden: [
  { name: "domain-is-pure", from: { path: "^src/[^/]+/domain" },
    to: { path: "^src/[^/]+/(application|adapters)|node_modules/(next|react|express|@prisma|drizzle-orm)" } },
  { name: "application-not-adapters", from: { path: "^src/[^/]+/application" },
    to: { path: "^src/[^/]+/adapters|node_modules/(next|express|@prisma|drizzle-orm)" } },
]
```

### Go
```text
internal/lending/domain/        # package domain
internal/lending/usecase/       # Port interfaces defined on the consumer side (usecase)
internal/lending/adapter/postgres/ adapter/http/
cmd/server/main.go              # Wiring
```
Enforcement: `internal/` visibility, `go-arch-lint`, `depguard` (`golangci-lint`). Go's idiom of defining interfaces in the **consumer package** naturally implements DIP.

### Java / Kotlin
```text
lending/domain, lending/application, lending/adapter/{web,persistence}, Main/Application
```
Enforcement: Gradle/Maven multi-module builds (`domain` module has zero dependencies), JPMS `module-info.java` `exports`, `ArchUnit` (`layeredArchitecture()` / `onionArchitecture()`), Kotlin `internal`.

### C# / .NET
```text
Library.Domain / Library.Application / Library.Infrastructure / Library.Web (separate csproj)
```
Enforcement: Project reference direction (`Domain` references nothing), `internal` + `InternalsVisibleTo`, `NetArchTest`, `ArchUnitNET`.

### Rust
```text
crates/domain  crates/application  crates/adapters  crates/app (bin, main.rs)
```
For smaller apps that do not need a workspace, use `mod domain; mod application; mod adapters;` with `pub(crate)`.
Enforcement: Workspace crate separation (zero external dependencies in `domain/Cargo.toml`). Ports are `trait`s; choose static dispatch (generics) vs. `dyn Trait` (`Box`/`Arc`) based on swap frequency.

### C (Embedded)
```text
app/ (business logic, *.h interfaces)  hal/ (HAL headers & impl)  osal/  platform/<board>/  test/ (off-target fakes)
```
Enforcement: Restrict include paths (hide `platform/` headers from `app/`), link-time implementation substitution.

## Architecture Test Examples (ArchUnit / import-linter)
```java
@ArchTest
static final ArchRule clean = onionArchitecture()
    .domainModels("..domain..")
    .applicationServices("..application..")
    .adapter("web", "..adapter.web..")
    .adapter("persistence", "..adapter.persistence..");
```
```ini
# .importlinter (import-linter 2.x)
[importlinter]
root_package = library
include_external_packages = True    # Needed to include external packages like fastapi in contracts

[importlinter:contract:circles]
name = Feature circles point inward only
type = layers
containers =
    library.lending
    library.membership
layers =
    adapters
    application
    domain

[importlinter:contract:pure-core]
name = Inner circles know nothing about frameworks
type = forbidden
source_modules =
    library.lending.domain
    library.lending.application
    library.membership.domain
    library.membership.application
forbidden_modules =
    fastapi
    pydantic
    sqlalchemy
    requests
    library.main

[importlinter:contract:features]
name = Features remain independent
type = independence
modules =
    library.lending
    library.membership
ignore_imports =
    library.lending.adapters.membership_gateway -> library.membership.application.queries
```
Run these in CI and fail the build on violations.
