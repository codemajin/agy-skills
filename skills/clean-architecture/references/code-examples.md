# Code Examples: Borrowing a Book (`BorrowBook`)

The same use case implemented across languages (roughly Level 2). Key points:
- The Entity (`Borrower`) owns business rules (cannot borrow while overdue, loan limit, due-date calculation).
- Policy values (max loans, loan duration) are changed by operations staff, so they live in `LendingPolicy`, instantiated from config in `main` and injected.
- The Use Case operates on the Entity through ports (`BorrowerRepository`, `Clock`) and returns Output Data.
- Ports are owned by the Use Case layer, implemented by Adapters, and wired in `main`.
- Because this is a Web API, Output Port + Presenter are simplified to returning Output Data directly (see *Practical Judgment Guidelines* in `SKILL.md`).
- Naming: From the lending feature's perspective, the member is `Borrower` (a separate Entity from `Member` in the membership feature, because different actors drive changes to each).

Table of Contents: Python (including UoW & post-commit notification) / TypeScript (Node.js) / Go / Java / Rust / Level 0 example (Next.js). Read only the section for your target language.
Place `Clock` in `application/ports` when there is a single feature, or in `shared_kernel` when shared across multiple features (default).

## Python
```python
# lending/domain/borrower.py — Entities: stdlib only
from dataclasses import dataclass, field
from datetime import date, timedelta

class LendingRuleViolation(Exception): ...

@dataclass(frozen=True)
class LendingPolicy:            # Policy values changed by operations
    max_loans: int = 5
    loan_days: int = 14

@dataclass
class Loan:
    book_id: str
    due: date

@dataclass
class Borrower:
    id: str
    loans: list[Loan] = field(default_factory=list)

    def borrow(self, book_id: str, today: date, policy: LendingPolicy) -> Loan:
        if any(l.due < today for l in self.loans):
            raise LendingRuleViolation("Borrower has an overdue book")
        if len(self.loans) >= policy.max_loans:
            raise LendingRuleViolation("Loan limit reached")
        loan = Loan(book_id, today + timedelta(days=policy.loan_days))
        self.loans.append(loan)
        return loan
```
```python
# lending/application/ports.py — Ports are owned by the inner circle and named in its vocabulary
from typing import Protocol
from datetime import date
from lending.domain.borrower import Borrower

class BorrowerRepository(Protocol):
    def get(self, borrower_id: str) -> Borrower | None: ...
    def save(self, borrower: Borrower) -> None: ...

class Clock(Protocol):
    def today(self) -> date: ...
```
```python
# lending/application/borrow_book.py — Use Case
from dataclasses import dataclass
from datetime import date
from lending.application.ports import BorrowerRepository, Clock
from lending.domain.borrower import LendingPolicy

class BorrowerNotFound(Exception): ...

@dataclass(frozen=True)
class BorrowBookInput:
    borrower_id: str
    book_id: str

@dataclass(frozen=True)
class BorrowBookOutput:          # Never return the Entity directly
    book_id: str
    due: date

class BorrowBook:
    def __init__(self, borrowers: BorrowerRepository, clock: Clock, policy: LendingPolicy) -> None:
        self._borrowers, self._clock, self._policy = borrowers, clock, policy

    def execute(self, inp: BorrowBookInput) -> BorrowBookOutput:
        borrower = self._borrowers.get(inp.borrower_id)
        if borrower is None:
            raise BorrowerNotFound(inp.borrower_id)
        loan = borrower.borrow(inp.book_id, self._clock.today(), self._policy)
        self._borrowers.save(borrower)
        return BorrowBookOutput(loan.book_id, loan.due)
```
```python
# Handling transactions and side effects: Unit of Work port + post-commit notification
class LendingUnitOfWork(Protocol):          # lending/application/ports.py
    borrowers: BorrowerRepository
    def __enter__(self) -> "LendingUnitOfWork": ...
    def __exit__(self, *exc: object) -> None: ...   # Roll back if not committed
    def commit(self) -> None: ...

class ReturnBook:                            # lending/application/return_book.py
    def __init__(self, uow: Callable[[], LendingUnitOfWork], notifier: LendingNotifier, clock: Clock) -> None:
        self._uow, self._notifier, self._clock = uow, notifier, clock

    def execute(self, inp: ReturnBookInput) -> ReturnBookOutput:
        with self._uow() as uow:             # Fresh UoW per request
            borrower = uow.borrowers.get(inp.borrower_id)
            result = borrower.return_book(inp.book_id, self._clock.today())
            uow.borrowers.save(borrower)
            uow.commit()
        if result.next_reserver_id:          # Notify after commit (avoid false alerts on rollback)
            self._notifier.send_hold_ready(result.next_reserver_id, inp.book_id)
        return ReturnBookOutput(inp.book_id, result.overdue_days)
```
```python
# lending/adapters/http_router.py — Controller (Humble: translation only; Pydantic stays at input boundary)
from datetime import date
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from lending.application.borrow_book import BorrowBook, BorrowBookInput, BorrowerNotFound
from lending.domain.borrower import LendingRuleViolation

class BorrowRequest(BaseModel):
    book_id: str

class LoanResponse(BaseModel):
    book_id: str
    due: date

def make_router(borrow_book: BorrowBook) -> APIRouter:
    router = APIRouter()

    @router.post("/borrowers/{borrower_id}/loans", response_model=LoanResponse, status_code=201)
    def borrow(borrower_id: str, req: BorrowRequest) -> LoanResponse:
        try:
            out = borrow_book.execute(BorrowBookInput(borrower_id, req.book_id))
        except BorrowerNotFound:
            raise HTTPException(404)
        except LendingRuleViolation as e:
            raise HTTPException(409, str(e))
        return LoanResponse(book_id=out.book_id, due=out.due)
    return router
```
```python
# main.py — Composition root (only place that knows all concretes and reads env vars)
settings = Settings()
app = FastAPI()
borrow_book = BorrowBook(
    SqlAlchemyBorrowerRepository(sessionmaker(create_engine(settings.database_url))),
    SystemClock(),
    LendingPolicy(max_loans=settings.max_loans, loan_days=settings.loan_days),
)
app.include_router(make_router(borrow_book))
```
```python
# tests/test_borrow_book.py — No DB or web server needed
class InMemoryBorrowers:
    def __init__(self, *bs): self.d = {b.id: b for b in bs}
    def get(self, i): return self.d.get(i)
    def save(self, b): self.d[b.id] = b

class FixedClock:
    def __init__(self, d): self.d = d
    def today(self): return self.d

def test_overdue_borrower_cannot_borrow():
    b = Borrower("m1", [Loan("b0", date(2026, 1, 1))])
    uc = BorrowBook(InMemoryBorrowers(b), FixedClock(date(2026, 2, 1)), LendingPolicy())
    with pytest.raises(LendingRuleViolation):
        uc.execute(BorrowBookInput("m1", "b1"))
```

## TypeScript (Node.js)
```ts
// lending/domain/borrower.ts — Pure TS
export class LendingRuleViolation extends Error {}
export type LendingPolicy = { maxLoans: number; loanDays: number };
export type Loan = { bookId: string; due: Date };

export class Borrower {
  constructor(readonly id: string, private readonly loans: Loan[] = []) {}
  borrow(bookId: string, today: Date, policy: LendingPolicy): Loan {
    if (this.loans.some((l) => l.due < today)) throw new LendingRuleViolation("Borrower has an overdue book");
    if (this.loans.length >= policy.maxLoans) throw new LendingRuleViolation("Loan limit reached");
    const due = new Date(today); due.setDate(due.getDate() + policy.loanDays);
    const loan = { bookId, due };
    this.loans.push(loan);
    return loan;
  }
  get currentLoans(): readonly Loan[] { return this.loans; }
}
```
```ts
// lending/application/ports.ts
export interface BorrowerRepository { get(id: string): Promise<Borrower | null>; save(b: Borrower): Promise<void>; }
export interface Clock { today(): Date; }

// lending/application/borrow-book.ts
export type BorrowBookInput = { borrowerId: string; bookId: string };
export type BorrowBookOutput = { bookId: string; due: Date };
export class BorrowerNotFound extends Error {}

export class BorrowBook {
  constructor(private borrowers: BorrowerRepository, private clock: Clock, private policy: LendingPolicy) {}
  async execute(input: BorrowBookInput): Promise<BorrowBookOutput> {
    const borrower = await this.borrowers.get(input.borrowerId);
    if (!borrower) throw new BorrowerNotFound(input.borrowerId);
    const loan = borrower.borrow(input.bookId, this.clock.today(), this.policy); // Rules live in Entity
    await this.borrowers.save(borrower);
    return { bookId: loan.bookId, due: loan.due };
  }
}
```
```ts
// lending/adapters/persistence/drizzle-borrower-repository.ts — ORM ↔ Entity mapping lives only here
export class DrizzleBorrowerRepository implements BorrowerRepository {
  constructor(private db: BetterSQLite3Database) {}
  async get(id: string) {
    const rows = this.db.select().from(loans).where(and(eq(loans.borrowerId, id), isNull(loans.returnedOn))).all();
    const exists = this.db.select().from(borrowers).where(eq(borrowers.id, id)).get();
    return exists ? new Borrower(id, rows.map((r) => ({ bookId: r.bookId, due: new Date(r.due) }))) : null;
  }
  async save(b: Borrower) { /* Insert new loans */ }
}

// lending/adapters/http/router.ts — Express handler (translation only)
export const makeRouter = (borrowBook: BorrowBook) => Router().post("/borrowers/:id/loans", async (req, res) => {
  const body = BorrowRequest.parse(req.body);            // zod stays at the input boundary
  try {
    const out = await borrowBook.execute({ borrowerId: req.params.id, bookId: body.bookId });
    res.status(201).json({ bookId: out.bookId, due: out.due.toISOString().slice(0, 10) });
  } catch (e) {
    if (e instanceof BorrowerNotFound) return res.sendStatus(404);
    if (e instanceof LendingRuleViolation) return res.status(409).json({ message: e.message });
    throw e;
  }
});

// main.ts — Composition root
const db = drizzle(new Database(process.env.DB_PATH!));
const borrowBook = new BorrowBook(new DrizzleBorrowerRepository(db), { today: () => new Date() },
  { maxLoans: Number(process.env.MAX_LOANS ?? 5), loanDays: 14 });
express().use(express.json()).use(makeRouter(borrowBook)).listen(3000);
```
```ts
// lending/application/borrow-book.test.ts — Vitest, no DB
test("overdue borrower cannot borrow", async () => {
  const repo = new InMemoryBorrowerRepository([new Borrower("m1", [{ bookId: "b0", due: new Date("2026-01-01") }])]);
  const uc = new BorrowBook(repo, { today: () => new Date("2026-02-01") }, { maxLoans: 5, loanDays: 14 });
  await expect(uc.execute({ borrowerId: "m1", bookId: "b1" })).rejects.toThrow(LendingRuleViolation);
});
```
In Next.js (Level 2), replace `main.ts` with `src/composition.ts` (`import "server-only"`) for the same wiring, and call `getBorrowBook().execute(...)` from Server Actions.

## Go
```go
// internal/lending/usecase/borrow_book.go
package usecase

// Ports defined in the consumer package (idiomatic Go = DIP)
type BorrowerRepository interface {
	Get(ctx context.Context, id string) (*domain.Borrower, error)
	Save(ctx context.Context, b *domain.Borrower) error
}
type Clock interface{ Today() time.Time }

type BorrowBookInput struct{ BorrowerID, BookID string }
type BorrowBookOutput struct {
	BookID string
	Due    time.Time
}

type BorrowBook struct {
	Borrowers BorrowerRepository
	Clock     Clock
	Policy    domain.LendingPolicy
}

func (uc BorrowBook) Execute(ctx context.Context, in BorrowBookInput) (BorrowBookOutput, error) {
	b, err := uc.Borrowers.Get(ctx, in.BorrowerID)
	if err != nil {
		return BorrowBookOutput{}, err // Adapter translates sql.ErrNoRows to domain.ErrBorrowerNotFound
	}
	loan, err := b.Borrow(in.BookID, uc.Clock.Today(), uc.Policy)
	if err != nil {
		return BorrowBookOutput{}, err
	}
	if err := uc.Borrowers.Save(ctx, b); err != nil {
		return BorrowBookOutput{}, err
	}
	return BorrowBookOutput{BookID: loan.BookID, Due: loan.Due}, nil
}
// cmd/server/main.go wires postgres.NewBorrowerRepository(db) with usecase.BorrowBook and passes it to the HTTP handler
// cmd/batch/main.go reuses the same usecase from a separate entry point
```

## Java
```java
// lending/application/port/BorrowerRepository.java
public interface BorrowerRepository {
    Optional<Borrower> findById(BorrowerId id);
    void save(Borrower borrower);
}
// lending/application/BorrowBook.java — No Spring annotations
public final class BorrowBook {
    private final BorrowerRepository borrowers;
    private final Clock clock;               // java.time.Clock (standard library — safe to depend on)
    private final LendingPolicy policy;
    public BorrowBook(BorrowerRepository borrowers, Clock clock, LendingPolicy policy) {
        this.borrowers = borrowers; this.clock = clock; this.policy = policy;
    }

    public BorrowBookOutput execute(BorrowBookInput in) {
        Borrower b = borrowers.findById(in.borrowerId()).orElseThrow(() -> new BorrowerNotFound(in.borrowerId()));
        Loan loan = b.borrow(in.bookId(), LocalDate.now(clock), policy);
        borrowers.save(b);
        return new BorrowBookOutput(loan.bookId(), loan.due());
    }
}
// adapter/persistence/JpaBorrowerRepository implements BorrowerRepository — maps @Entity LoanJpaEntity ↔ Borrower
// Wiring lives in a @Configuration class (= main): @Bean BorrowBook borrowBook(...) { return new BorrowBook(...); }
```

## Rust
```rust
// application/src/borrow_book.rs
pub trait BorrowerRepository {
    fn get(&self, id: &BorrowerId) -> Result<Option<Borrower>, RepoError>;
    fn save(&self, b: &Borrower) -> Result<(), RepoError>;
}
pub trait Clock { fn today(&self) -> NaiveDate; }

pub struct BorrowBookInput { pub borrower_id: BorrowerId, pub book_id: BookId }
pub struct BorrowBookOutput { pub book_id: BookId, pub due: NaiveDate }

#[derive(Debug, thiserror::Error)]
pub enum BorrowBookError {
    #[error("borrower not found")] BorrowerNotFound,
    #[error(transparent)] Rule(#[from] LendingRuleViolation), // domain error
    #[error(transparent)] Repo(#[from] RepoError),
}

pub struct BorrowBook<R: BorrowerRepository, C: Clock> { borrowers: R, clock: C, policy: LendingPolicy } // Static dispatch

impl<R: BorrowerRepository, C: Clock> BorrowBook<R, C> {
    pub fn execute(&self, input: BorrowBookInput) -> Result<BorrowBookOutput, BorrowBookError> {
        let mut b = self.borrowers.get(&input.borrower_id)?.ok_or(BorrowBookError::BorrowerNotFound)?;
        let loan = b.borrow(input.book_id, self.clock.today(), &self.policy)?;
        self.borrowers.save(&b)?;
        Ok(BorrowBookOutput { book_id: loan.book_id, due: loan.due })
    }
}
// domain crate depends only on minimal libs like chrono; sqlx/axum stay inside the adapters crate
```

## Level 0 Example: Next.js (App Router) + SQLite Inquiry CRUD
No layers or ports. Only two rules: keep business decisions in pure functions, and pass the current date as an argument.
```ts
// src/inquiries/rules.ts — Never imports next / react / DB
export type InquiryInput = { title: string; status: "open" | "closed"; closedOn: string | null };
export class InquiryRuleError extends Error {}
export function assertValidInquiry(input: InquiryInput): void {
  if (input.status === "closed" && !input.closedOn) throw new InquiryRuleError("closedOn is required");
}
export const isStale = (i: { status: string; createdOn: string }, today: string) =>
  i.status === "open" && daysBetween(i.createdOn, today) > 30;   // today passed as an argument
```
```ts
// src/inquiries/actions.ts — Server Action (translation and orchestration only)
"use server";
import { revalidatePath } from "next/cache";
import { inquirySchema } from "./schema";            // zod: FormData → InquiryInput
import { assertValidInquiry } from "./rules";
import { inquiryRepository } from "./repository";    // SQL lives only here; no port interface

export async function createInquiry(formData: FormData) {
  const input = inquirySchema.parse(Object.fromEntries(formData));
  assertValidInquiry(input);
  inquiryRepository.create(input);
  revalidatePath("/inquiries");
}
```
Signals to level up to Level 1: growing state transitions or assignment rules, added external I/O such as notifications, longer expected lifespan, or more maintainers. When leveling up, evolve `rules.ts` into Entities and Use Cases under `core/`, and introduce a repository interface in front of `repository.ts`.
