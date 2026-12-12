# Chapter 3: Path Operations and Models (Items 9–18)

## Contents
1. Item 9: Declare parameters with `Annotated`
2. Item 10: Do not use `Ellipsis` (`...`)
3. Item 11: Declare responses via return type; use `response_model` only when the public schema differs
4. Item 12: Separate input, internal, and public models
5. Item 13: Delegate validation to Pydantic types and constraints
6. Item 14: Group related parameters into parameter models
7. Item 15: Do not use `RootModel`
8. Item 16: One HTTP operation per function
9. Item 17: Apply partial updates with `exclude_unset`
10. Item 18: Declare `status_code` and `responses` explicitly

---

## Item 9: Declare parameters with `Annotated`

```python
# Do
@app.get("/items/{item_id}")
async def read_item(
    item_id: Annotated[int, Path(ge=1)],
    q: Annotated[str | None, Query(max_length=50)] = None,
): ...

# Don't
async def read_item(item_id: int = Path(..., ge=1), q: str = Query(None)): ...
```
With `Annotated`, default values keep normal Python semantics, so calling the function directly in tests or other code works as typed. Apply the same rule to dependencies (Item 19). Checked by Ruff `FAST002` and `check_fastapi.py` `FA008`.

## Item 10: Do not use `Ellipsis` (`...`)

Omitting a default value already makes a field or parameter required. `name: str = ...`, `Field(..., gt=0)`, and `Query(...)` are unnecessary (`FA007`).

```python
class Item(BaseModel):
    name: str
    price: float = Field(gt=0)
```

## Item 11: Declare responses via return type; use `response_model` only when the public schema differs

When a return type is declared, FastAPI validates, filters, and documents the response using it, and from 0.130+ serializes directly to JSON bytes in Pydantic's Rust core (Item 30).

```python
@app.get("/items/me")
async def get_item() -> Item:
    return Item(name="Plumbus")
```
When the returned object differs from the public schema (e.g., returning an ORM table model or a `dict`), specify `response_model` and type the return annotation as `Any`. When both are present, `response_model` takes precedence.
```python
@router.get("/{item_id}", response_model=ItemPublic)
def read_item(item: ItemDep) -> Any:
    return item          # Table model; fields not in ItemPublic are filtered out
```
- Do not duplicate the same type in both the return annotation and `response_model` (Ruff `FAST001`).
- For unions Pydantic cannot validate (e.g., `Response | dict`), set `response_model=None`.
- Returning a `Response` (like `JSONResponse`) directly bypasses validation, filtering, and OpenAPI schema generation. To set headers or cookies while keeping model serialization, inject `response: Response` and return the model.
- Avoid `response_model_include` / `response_model_exclude`: they still emit all fields in OpenAPI. Define a dedicated public model instead (`FA021`).

Sources: https://fastapi.tiangolo.com/tutorial/response-model/, bundled official skill `responses.md`

## Item 12: Separate input, internal, and public models

Returning input or ORM models directly leaks password hashes and internal flags.

```python
class UserBase(SQLModel):
    email: EmailStr
    full_name: str | None = None

class User(UserBase, table=True):        # Internal (DB)
    id: int | None = Field(default=None, primary_key=True)
    hashed_password: str
    is_admin: bool = False

class UserCreate(UserBase):              # Input: does not accept id or is_admin (prevents mass assignment)
    model_config = ConfigDict(extra="forbid")  # Reject unknown fields with 422 instead of silently dropping them
    password: str = Field(min_length=12, max_length=128)

class UserPublic(UserBase):              # Public
    id: int

class UserUpdate(SQLModel):              # Partial update: all fields optional
    email: EmailStr | None = None
    full_name: str | None = None
```
- Always let the server or DB assign `id`; never accept it from clients.
- When models share inheritance (`UserIn(BaseUser)`), annotating `-> BaseUser` satisfies type checkers while filtering out subclass fields.
- During reviews, always check whether any model with sensitive fields is used as a return type or `response_model` (High/Critical).

Sources: https://fastapi.tiangolo.com/tutorial/sql-databases/, https://fastapi.tiangolo.com/tutorial/response-model/

## Item 13: Delegate validation to Pydantic types and constraints

Express constraints in types instead of writing manual `if len(name) > 100: raise HTTPException(...)` checks.
```python
from enum import StrEnum
from pydantic import AnyUrl, BaseModel, EmailStr, Field

class Band(StrEnum):
    QUEEN = "QUEEN"
    ACDC = "AC/DC"

class UserIn(BaseModel):
    username: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    email: EmailStr                     # Requires email-validator (included in fastapi[standard])
    age: int = Field(ge=18)
    band: Band | None = None
    website: AnyUrl | None = None
```
- A `ValueError` raised inside `@field_validator` is returned to clients in the 422 response detail—never include internal values or SQL in the message.
- Place validations that require DB lookups (uniqueness, existence) in dependencies (Item 20).
- You can attach custom validation to individual parameters with `Annotated[str, AfterValidator(fn)]` (0.115.11+).
- Since 0.151, explicit `null` is distinguished from omission; use `X | None` if `null` should be accepted.

Sources: https://github.com/zhanymkanov/fastapi-best-practices#excessively-use-pydantic, release notes

## Item 14: Group related parameters into parameter models

```python
class Pagination(BaseModel):
    model_config = ConfigDict(extra="forbid")   # Unknown query params return 422 (same syntax for SQLModel)
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0)

class DateRange(BaseModel):
    start: date
    end: date

@app.get("/items/")
def read_items(
    page: Annotated[Pagination, Query()],
    period: Annotated[DateRange | None, Query()] = None,   # 0.159+: whole group optional
    search: str | None = None,
): ...
```
- Works the same for `Header`, `Cookie`, and `Form` (`Form` requires `python-multipart`).
- Since 0.160, a parameter model's `extra` setting applies to **sibling parameters in the same location**. Combining an `extra="forbid"` model with a standalone `Query` parameter (like `search` above) causes `search` to be rejected as unknown. When using `extra="forbid"`, put all parameters for that location in a single model.
- For form booleans, provide a default such as `agree: bool = False` (0.162).
- Do not create dependency functions solely to group parameters.

Sources: bundled official skill `parameter-models.md`, https://fastapi.tiangolo.com/tutorial/query-param-models/

## Item 15: Do not use `RootModel`

```python
# Do
@app.post("/items/")
async def create_items(items: Annotated[list[int], Field(min_length=1), Body()]): ...

# Don't
class ItemList(RootModel[Annotated[list[int], Field(min_length=1)]]): ...
```
FastAPI builds a `TypeAdapter` directly from type annotations, so wrapper `RootModel` classes are unnecessary (`FA009`).

## Item 16: One HTTP operation per function

Do not branch on `request.method` inside `@app.api_route("/items", methods=["GET", "POST"])` (`FA016`). Separate functions per HTTP method keep OpenAPI schemas, dependencies, and response models accurate.

## Item 17: Apply partial updates with `exclude_unset`

```python
@router.patch("/{item_id}", response_model=ItemPublic)
def update_item(item: ItemDep, data: ItemUpdate, session: SessionDep) -> Any:
    item.sqlmodel_update(data.model_dump(exclude_unset=True))   # For SQLAlchemy, loop with setattr
    session.add(item); session.commit(); session.refresh(item)
    return item
```
Without `exclude_unset=True`, omitted fields overwrite existing values with `None`.
- Since 0.151, `{"name": null}` is treated as an explicit `null`, not an omission. If the update field is typed `str | None`, `null` passes validation and triggers a 500 DB constraint error on `NOT NULL` columns. Reject explicit `null` with a validator to return 422 (validators do not run for omitted defaults):
```python
class ItemUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=1)
    description: str | None = None          # Nullable; clearing with null is allowed

    @field_validator("name", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("null is not allowed for this field")
        return value
```
(See `assets/app-skeleton/app/items/schemas.py` and `test_null_for_required_field_is_rejected`.)

## Item 18: Declare `status_code` and `responses` explicitly

```python
@router.post(
    "/",
    response_model=ItemPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Create an item",
    responses={409: {"model": ErrorOut, "description": "Duplicate"}},
)
```
Use `201` for creation and `204` for empty responses (return type `None`, 0.117+). Consult the `web-api-design` skill for status-code design. If clients use generated SDKs, regenerate them from OpenAPI rather than hand-editing generated files (bundled official skill).

Source: https://github.com/zhanymkanov/fastapi-best-practices#docs
