# Assigning Web API Responsibilities to Layers

For overall layer structure (directories, ports, DI, component principles), follow the `clean-architecture` skill. This reference focuses on where API-specific responsibilities belong, with minimal code examples.

## Contents
1. Responsibility Placement
2. Three-Tier Authorization
3. Centralized Error Mapping
4. Code Example: Python (FastAPI)
5. Code Example: TypeScript (Express)
6. Code Example: Go (`net/http`)
7. Omitting Layers in Small APIs

## 1. Responsibility Placement

| Responsibility | Layer | Rationale |
|---|---|---|
| Routing, `Content-Type`, payload size, and syntax validation (types, required fields, lengths) | Handler / middleware | HTTP concerns shared across all use cases |
| Authentication (token verification) and extracting `Principal` | Middleware | Once at the outer boundary; pass verified `Principal` into use cases |
| Scope / role checks (coarse-grained permissions) | Default: declared on route definitions (dependencies/decorators). Also check at use case entry if called from non-HTTP entry points (jobs/queues) | Declarative and easy to audit across the route table |
| Request DTO -> use case input (allowlisted fields only) | Handler | Mass assignment (API3) protection; never bind directly to ORM/domain models |
| Resource-level authorization (owner / tenant) | Use case / domain | Requires loading the target; applies equally to non-HTTP entry points (jobs/queues) |
| Business validation and state transitions | Domain | Business rules |
| Transaction boundaries | Use case (Unit of Work) | Business operation boundary |
| Persistence, owner/tenant-scoped queries, version-checked conditional updates | Infrastructure (repository) | Embeds authorization predicates directly in queries to prevent leaks |
| Domain error -> HTTP status + Problem Details | Single outer-layer location (exception handler / presenter) | Keeps HTTP out of inner layers; guarantees consistent error format |
| Use case output -> response DTO (restricted fields) | Handler / presenter | Prevents excessive data exposure (API3) |
| Parsing `ETag` / `If-Match` headers | Handler (pass expected version into use case) | Atomic check happens in repository conditional update |
| Idempotency keys | Middleware (header parsing + replay) + repository (storage); persist result in the same transaction as business logic | See `reliability.md` Section 2 |
| Rate limiting | Gateway or middleware; business quotas (e.g., daily order cap) belong in domain | Separates technical throttling from business rules |

Use case inputs and outputs must be plain types (`dataclass`, `interface`, `struct`) with no dependency on HTTP frameworks or ORMs.

## 2. Three-Tier Authorization

1. **Is the caller authenticated?** (Middleware): If invalid -> `401`.
2. **Is this principal allowed to invoke this operation?** (Scope / role): If not -> `403`.
3. **Is this principal allowed to act on this specific object?** (Use case / domain): Check owner, tenant, and state. If not visible -> raise `NotFound` (-> `404`).

For tenant-scoped APIs (data isolated per partner), tier 3 is often `order.tenant_id == principal.tenant_id`, satisfied directly by the repository query predicate. Add user-level checks inside the use case/domain only when further per-user restriction is required.

Putting tier 3 in the handler causes it to be bypassed whenever the same use case is invoked from another entry point. Implement tier 3 as a combination of repository query predicates (`WHERE id = ? AND tenant_id = ?`) and domain methods (`order.can_be_cancelled_by(principal)`).

## 3. Centralized Error Mapping

- Use cases and domain return HTTP-agnostic errors (exceptions or `Result` types).
- A single outer-layer handler maps domain error types to HTTP status codes and Problem Details (see `errors-and-status.md` Section 6).
- Even if controllers catch and map errors individually (as in some `clean-architecture` examples), sharing a single mapping table and never exposing `str(e)` for unexpected exceptions achieves the same goal. For new code, prefer a single centralized exception handler.
- Map unexpected exceptions to `500` + a generic message; log full details (stack trace, SQL) server-side and return a correlation ID.

## 4. Code Example: Python (FastAPI)

```python
# orders/domain.py — standard library only
from dataclasses import dataclass
from enum import Enum

class OrderStatus(str, Enum):
    PAID = "PAID"; SHIPPED = "SHIPPED"; CANCELLED = "CANCELLED"

class NotFound(Exception): ...
class InvalidState(Exception): ...
class PreconditionFailed(Exception): ...

@dataclass
class Order:
    id: str
    tenant_id: str
    customer_id: str
    status: OrderStatus
    version: int

    def cancel(self) -> None:
        if self.status is not OrderStatus.PAID:
            raise InvalidState(f"Order is already {self.status.value}.")
        self.status = OrderStatus.CANCELLED
```
```python
# orders/application.py — use case; knows neither HTTP nor ORM
from dataclasses import dataclass
from typing import Protocol
from .domain import Order, NotFound, PreconditionFailed

@dataclass(frozen=True)
class Principal:
    subject: str
    tenant_id: str
    roles: frozenset[str]

class OrderRepository(Protocol):
    def find_visible(self, order_id: str, tenant_id: str) -> Order | None: ...
    def save_if_version(self, order: Order, expected_version: int) -> bool: ...

class CancelOrder:
    def __init__(self, repo: OrderRepository) -> None:
        self._repo = repo

    def __call__(self, principal: Principal, order_id: str, expected_version: int | None) -> Order:
        # Tenant predicate lives in the query (other tenants' orders "do not exist")
        order = self._repo.find_visible(order_id, principal.tenant_id)
        # Object-level authorization: owner or support role; hide existence otherwise
        if order is None or (order.customer_id != principal.subject and "support" not in principal.roles):
            raise NotFound()
        if expected_version is not None and expected_version != order.version:
            raise PreconditionFailed()
        order.cancel()                                              # state transition rules in domain
        if not self._repo.save_if_version(order, order.version):    # atomic conditional update
            raise PreconditionFailed()
        return order
```
```python
# orders/http.py — Humble handler: translation only
from fastapi import APIRouter, Depends, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from .application import CancelOrder, Principal
from .domain import NotFound, InvalidState, PreconditionFailed

router = APIRouter(prefix="/v1")

class CancelRequest(BaseModel):              # allowlisted input fields only
    model_config = ConfigDict(extra="forbid")
    reason: str | None = Field(default=None, max_length=500)

class OrderResponse(BaseModel):              # allowlisted output fields only
    id: str
    status: str

def etag_to_version(if_match: str | None) -> int | None:
    return int(if_match.strip('"').removeprefix("v")) if if_match else None

@router.post("/orders/{order_id}:cancel", response_model=OrderResponse)
def cancel_order(
    order_id: str,
    body: CancelRequest,
    principal: Principal = Depends(require_scope("orders.write")),   # auth + scope (in middleware)
    use_case: CancelOrder = Depends(get_cancel_order),                # wired at composition root
    if_match: str | None = Header(default=None),
):
    order = use_case(principal, order_id, etag_to_version(if_match))
    return JSONResponse(
        OrderResponse(id=order.id, status=order.status.value).model_dump(by_alias=True),  # by_alias needed when using per-version aliases
        headers={"ETag": f'"v{order.version}"'},
    )

# Centralized error mapping (registered at app startup)
PROBLEMS = {
    NotFound: (404, "about:blank", "Not Found"),
    InvalidState: (409, "https://api.example.com/problems/invalid-state", "Invalid state transition"),
    PreconditionFailed: (412, "about:blank", "Precondition Failed"),
}

def register_error_handlers(app) -> None:
    for exc_type, (status, type_, title) in PROBLEMS.items():
        def handler(request: Request, exc: Exception, status=status, type_=type_, title=title):
            body = {"type": type_, "title": title, "status": status}
            if status == 409:
                body["detail"] = str(exc)    # safe, consumer-facing message authored by domain
            return JSONResponse(body, status_code=status, media_type="application/problem+json")
        app.add_exception_handler(exc_type, handler)
```
- Place `require_scope` and `get_cancel_order` in the middleware layer and composition root (see `secure-coding` for token verification).
- Register a fallback handler for unexpected exceptions returning `500` + `about:blank` without `str(exc)`.
- Register a handler for validation errors (FastAPI's `RequestValidationError`) that formats them as Problem Details `errors[{pointer, detail}]`.

## 5. Code Example: TypeScript (Express)

```ts
// orders/application.ts
export class NotFound extends Error {}
export class InvalidState extends Error {}

export interface Principal { subject: string; tenantId: string; roles: ReadonlySet<string> }
export interface Order { id: string; tenantId: string; customerId: string; status: "PAID" | "SHIPPED" | "CANCELLED"; version: number }
export interface OrderRepository {
  findVisible(id: string, tenantId: string): Promise<Order | undefined>;
  saveIfVersion(order: Order, expectedVersion: number): Promise<boolean>;
}

export const getOrder = (repo: OrderRepository) => async (p: Principal, id: string): Promise<Order> => {
  const order = await repo.findVisible(id, p.tenantId);
  if (!order || (order.customerId !== p.subject && !p.roles.has("support"))) throw new NotFound();
  return order;
};
```
```ts
// orders/http.ts
import { Router, type ErrorRequestHandler } from "express";
import { z } from "zod";
import { getOrder, NotFound, InvalidState } from "./application";

const toResponse = (o: { id: string; status: string }) => ({ id: o.id, status: o.status }); // restrict response fields

export const ordersRouter = (deps: { getOrder: ReturnType<typeof getOrder> }) => {
  const r = Router();
  const Params = z.object({ id: z.string().max(64) });
  r.get("/v1/orders/:id", requireScope("orders.read"), async (req, res, next) => {
    try {
      const { id } = Params.parse(req.params);
      const order = await deps.getOrder(res.locals.principal, id);
      res.set("ETag", `"v${order.version}"`).json(toResponse(order));
    } catch (e) { next(e); }
  });
  return r;
};

// Centralized error mapping
export const problemHandler: ErrorRequestHandler = (err, req, res, _next) => {
  const send = (status: number, body: object) =>
    res.status(status).type("application/problem+json").json({ status, ...body });
  if (err instanceof z.ZodError)
    return send(400, { type: "https://api.example.com/problems/validation-error", title: "Request validation failed",
      errors: err.issues.map(i => ({ pointer: "/" + i.path.join("/"), detail: i.message })) });
  if (err instanceof NotFound) return send(404, { type: "about:blank", title: "Not Found" });
  if (err instanceof InvalidState) return send(409, { type: "https://api.example.com/problems/invalid-state", title: "Invalid state transition", detail: err.message });
  req.log?.error({ err }, "unhandled");          // log details server-side only
  return send(500, { type: "about:blank", title: "Internal Server Error" });
};
```
- Cap request body size with `express.json({ limit: "64kb" })` (returns `413` when exceeded).
- Use `z.object({...}).strict()` on create/update bodies to reject unknown fields.

## 6. Code Example: Go (`net/http`)

```go
// orders/app.go
var (
    ErrNotFound     = errors.New("not found")
    ErrInvalidState = errors.New("invalid state")
)

type Principal struct{ Subject, TenantID string; Roles map[string]bool }

type Repository interface {
    FindVisible(ctx context.Context, id, tenantID string) (*Order, error) // returns ErrNotFound if absent
}

type GetOrder struct{ Repo Repository }

func (u GetOrder) Do(ctx context.Context, p Principal, id string) (*Order, error) {
    o, err := u.Repo.FindVisible(ctx, id, p.TenantID)
    if err != nil {
        return nil, err
    }
    if o.CustomerID != p.Subject && !p.Roles["support"] {
        return nil, ErrNotFound // hide existence
    }
    return o, nil
}
```
```go
// orders/http.go
type orderResponse struct {
    ID     string `json:"id"`
    Status string `json:"status"`
}

func (h Handler) getOrder(w http.ResponseWriter, r *http.Request) {
    p := PrincipalFrom(r.Context())                           // set by auth middleware
    o, err := h.GetOrder.Do(r.Context(), p, r.PathValue("id")) // Go 1.22+ pattern
    if err != nil {
        writeProblem(w, r, err)
        return
    }
    w.Header().Set("ETag", fmt.Sprintf(`"v%d"`, o.Version))
    writeJSON(w, http.StatusOK, orderResponse{ID: o.ID, Status: string(o.Status)})
}

func writeProblem(w http.ResponseWriter, r *http.Request, err error) {
    status, typ, title := 500, "about:blank", "Internal Server Error"
    switch {
    case errors.Is(err, ErrNotFound):
        status, title = 404, "Not Found"
    case errors.Is(err, ErrInvalidState):
        status, typ, title = 409, "https://api.example.com/problems/invalid-state", "Invalid state transition"
    default:
        slog.ErrorContext(r.Context(), "unhandled", "err", err) // log details server-side only
    }
    w.Header().Set("Content-Type", "application/problem+json")
    w.WriteHeader(status)
    json.NewEncoder(w).Encode(map[string]any{"type": typ, "title": title, "status": status})
}

// Route registration: mux.Handle("GET /v1/orders/{id}", requireScope("orders.read", http.HandlerFunc(h.getOrder)))
// For handlers reading bodies: cap size with r.Body = http.MaxBytesReader(w, r.Body, 64<<10)
// and enforce an allowlist via json.Decoder.DisallowUnknownFields().
```

## 7. Omitting Layers in Small APIs

Even when choosing Level 0 from the `clean-architecture` skill (handlers calling the DB directly), never omit:

- Owner/tenant predicates in queries (API1)
- Typed allowlists for accepted input fields and returned output fields (API3)
- Count and payload size upper bounds (API4)
- Centralized error mapping that hides internal details

## References
- `clean-architecture` skill (Humble Object, Composition Root, Level 0): `.agents/skills/clean-architecture/references/code-examples.md`
- Authentication and Authorization in Clean Architecture (Milan Jovanović): https://milanjovanovic.tech/blog/authentication-authorization-clean-architecture
- OWASP Mass Assignment Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Mass_Assignment_Cheat_Sheet.html
- RFC 9110 §15.5.4 (404 in place of 403): https://www.rfc-editor.org/rfc/rfc9110.html
