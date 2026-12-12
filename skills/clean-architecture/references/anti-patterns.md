# Anti-Patterns and Detection Signals

## Detection Signals (Grep During Reviews)
Search inside inner-circle directories (`domain` / `entities` / `usecase` / `application`). Matches are generally violations.
Always classify inner vs. outer by actual role rather than directory name (if `api/` makes outbound HTTP calls, it is an Adapter).

Patterns below use extended regular expressions (`grep -E`), where `|` means OR. For calls with parentheses like `now()`, search as a fixed string (`grep -F 'datetime.now()'`) or escape the parentheses (`grep -E 'datetime\.now\(\)'`).
Example: `grep -rnE '^(from|import) (fastapi|sqlalchemy)' src/*/domain src/*/application`

| Language | Example Search Patterns |
|---|---|
| Python | `^(from\|import) (fastapi\|flask\|django\|sqlalchemy\|pydantic\|requests\|httpx\|boto3)`, `HTTPException`, `Session`, `datetime.now()`, `uuid4()`, `os.environ` |
| TS/JS | `from ['"](express\|@nestjs\|typeorm\|prisma\|@prisma\|axios\|next)`, `Request`, `Response`, `Date.now()`, `process.env` |
| Go | `"net/http"`, `"database/sql"`, `gorm.io`, `github.com/gin-gonic`, `time.Now()`, `os.Getenv` |
| Java/Kotlin | `import (org.springframework\|javax.persistence\|jakarta.persistence\|org.hibernate)`, `@Entity`, `@Autowired`, `LocalDateTime.now()` |
| C# | `using (Microsoft.AspNetCore\|Microsoft.EntityFrameworkCore)`, `[Key]`, `DbContext`, `DateTime.Now` |
| Rust | `use (axum\|actix_web\|sqlx\|diesel\|reqwest)`, `#[derive(.*sqlx::FromRow`, `Utc::now()` |

Validation libraries like `pydantic` are a violation inside Entities, and "worth reviewing" inside Use Case Input Data (acceptable at Level 1).
Imports from outer (`adapters`) to inner are normal. Between inner circles, Entity → Use Case imports are violations.
Direct calls to clock, randomness, UUID generation, and environment variables are treated as **testability issues (Severity: Medium)** rather than Dependency Rule violations (matching *Severity Criteria* in `SKILL.md`).

## Anti-Pattern Catalog
| # | Anti-Pattern | Symptom | Fix |
|---|---|---|---|
| 1 | Infrastructure leaking into Domain | Entities inherit ORM base classes or carry ORM/framework validation annotations | Separate persistence models in Adapters and map between them; enforce invariants in Entity constructors/methods |
| 2 | Use Cases using frameworks directly | Use Cases touch DB sessions, HTTP exceptions, or Request objects | Introduce Repository/UoW ports; define inner exceptions and map them to HTTP statuses in Controllers |
| 3 | Returning Entities across boundaries | Controllers serialize Entities or ORM models straight to JSON | Define Output Data (DTOs); format in Presenter/Controller |
| 4 | Anemic Domain Model | Entities have only getters/setters; rules are scattered across services | Move rules into Entity methods (e.g., `loan.return_book(today)` checks overdue status) |
| 5 | Fat Use Cases / Fat Controllers | Business calculations written inline in Use Cases or Controllers | Keep Use Cases focused on orchestrating load → Entity operation → save → output |
| 6 | Interface for everything | Every class has a single-implementation interface with no reason to swap | Limit abstractions to system boundaries (DB, external APIs, messaging, clock, randomness, files) |
| 7 | Mapping hell | Identical DTOs cloned across every layer with boilerplate mappers | Convert only at boundaries where semantics change; project read-only queries directly |
| 8 | Full Clean Architecture on simple CRUD | 4 layers, Ports, and Presenters on a thin CRUD app | Drop to Level 0–1; Vertical Slice or a single module is enough |
| 9 | Cross-layer cyclic dependencies | `application` imports `infrastructure` | Move ports inward; keep implementations outward (ADP) |
| 10 | Layer-only top-level directories | Only `controllers/ services/ repositories/`; domain purpose is invisible | Slice top-level by feature/use case (Screaming Architecture) |
| 11 | Everything `public` | Code is split into packages, yet anything can import anything | Enforce via access modifiers, module boundaries, and architecture tests |
| 12 | Scattered Service Locator | Use Cases pull dependencies from a DI container internally | Use constructor injection; consolidate wiring in `main` |
| 13 | Fake microservices via shared DB | Multiple services read and write the same tables | Decoupling fallacy; assign single-service data ownership, and clean up boundaries inside a monolith first |
| 14 | Structure-coupled fragile tests | Tests coupled 1-to-1 to UI selectors, DB schemas, or internal class structure | Test behavior through a Testing API (Input Port) with port fakes |
| 15 | Unenforced architecture | Rules live only in docs and erode under deadline pressure | Add architecture tests to CI |

## Common Misconceptions
- **"Creating four directories is Clean Architecture"** → The essence is the Dependency Rule.
- **"Entity = ORM entity"** → Clean Architecture Entities encapsulate business rules, distinct from persistence models.
- **"Presenter and Output Port are mandatory"** → In Web APIs, returning Output Data directly from the Use Case is often sufficient (dependency direction is still respected).
- **"Microservices guarantee loose coupling"** → Services are a deployment choice; shared data structures still couple them tightly.
- **"Clean Architecture should be applied to every project"** → Its main payoff is long-term maintainability; it is overkill for short-lived or trivial apps.
