# Chapter 5: Type Hints (Items 34–40)

Grounded in typing.python.org "Typing Best Practices", the official Python `typing` docs, and Book Item 124.

## Contents
- Item 34: Annotate public APIs; infer locals
- Item 35: Abstract types for inputs, concrete types for outputs
- Item 36: Minimize `Any`; use `object` for arbitrary values
- Item 37: Use modern typing syntax
- Item 38: Model dict shapes with `TypedDict` or `dataclass`
- Item 39: Scope `type: ignore` with error codes and reasons
- Item 40: Types do not validate at runtime—validate at boundaries

## Item 34: Annotate Public APIs; Infer Locals (Book Item 124)
- Annotate parameters and return types of all functions and methods called from outside their module. Always write `-> None` when returning `None`—otherwise `mypy` skips checking the function body by default.
- Let local variables be inferred; annotate them only when inference fails (e.g., empty containers: `seen: set[str] = set()`).
- Libraries must include a `py.typed` marker file to export type annotations (PEP 561).

## Item 35: Abstract Types for Inputs, Concrete Types for Outputs
```python
def total(prices: Iterable[Decimal]) -> Decimal: ...           # Accepts list, tuple, or generator
def by_id(users: Sequence[User]) -> dict[str, User]: ...       # Concrete return type
```
- Use read-only abstract types (`Iterable`, `Sequence`, `Mapping` from `collections.abc`) for non-mutating parameters; use `MutableSequence` / `MutableMapping` or concrete types when mutating.
- Avoid union return types like `-> int | str` because they force `isinstance` checks on callers. Split into separate functions or use `@overload`.
- Returning `T | None` is a valid pattern to represent optional absence.
- Source: https://typing.python.org/en/latest/reference/best_practices.html

## Item 36: Minimize `Any`; Use `object` for Arbitrary Values
- Reach for `Any` only when a type truly cannot be expressed—`Any` disables type checking everywhere it propagates.
- When a function accepts anything (e.g., only calls `str()`), type it as `object`. For callbacks whose return value is ignored, use `Callable[[], object]`.
- Treat unvalidated external data (`json.loads` output) as `object` and narrow it before use (Item 40).

## Item 37: Use Modern Typing Syntax

| Legacy | Modern | Since |
|---|---|---|
| `List[int]`, `Dict[str, int]`, `Type[C]` | `list[int]`, `dict[str, int]`, `type[C]` | 3.9+ |
| `Optional[int]`, `Union[int, str]` | `int | None`, `int | str` (`None` last) | 3.10+ |
| `typing.Callable`, `typing.Iterable` | `collections.abc.Callable`, `collections.abc.Iterable` | 3.9+ |
| `T = TypeVar("T")` + `def f(x: T) -> T` | `def f[T](x: T) -> T` | 3.12+ |
| `Alias: TypeAlias = list[int]` | `type Alias = list[int]` | 3.12+ |
| `"Node"` (quoted forward reference) | `Node` (deferred evaluation) | 3.14+ |
| `TypeGuard[T]` | `TypeIs[T]` (narrows both branches) | 3.13+ |
| `from __future__ import annotations` | Unnecessary (deferred by default in 3.14; planned for removal) | 3.14+ |

- Other useful constructs: `Self` (3.11+, methods returning their own type), `@override` (3.12+), `Never` / `assert_never` (3.11+, exhaustiveness), `ReadOnly` (3.13+, `TypedDict`), `Literal["r", "w"]`, `Final`.
- Guidance on `from __future__ import annotations`: acceptable if your floor is 3.9 and you want `X | None` in annotations (ruff `FA100` recommends it). Do not add it to new files if your floor is `>=3.10`. Existing occurrences may remain until the floor reaches `>=3.14` (deprecated direction in 3.14, removal timeline TBD). Check compatibility when pairing with libraries that evaluate annotations at runtime (e.g., `pydantic`, certain `dataclass` helpers).
- If `requires-python` predates a feature, import from `typing_extensions` or use the compatible syntax. Ruff's `UP` rules automate upgrading to modern syntax.

## Item 38: Model Dict Shapes with `TypedDict` or `dataclass`
```python
class UserJSON(TypedDict):
    id: str
    name: str
    email: NotRequired[str]
```
- Use `TypedDict` when keeping external JSON as raw dicts without conversion; use `dataclass` for internal domain models (Item 26).
- Avoid exposing `dict[str, Any]` across API boundaries. Python 3.15+ supports `closed=True` on `TypedDict` to disallow extra keys (PEP 728).

## Item 39: Scope `type: ignore` with Error Codes and Reasons
```python
value = lib.untyped_call()  # type: ignore[no-untyped-call]  # lib 2.x is untyped; remove in 3.0
```
- Always include the error code, limit it to a single line, and explain why. Never silence errors with file-wide `# mypy: ignore-errors` or by turning function signatures into `Any`.
- Enable `warn_unused_ignores` (included in `mypy --strict`) so obsolete ignores are flagged.
- For untyped third-party libraries, check for `types-*` stub packages first; otherwise add minimal `.pyi` stubs or set `ignore_missing_imports` only for that module.

## Item 40: Types Do Not Validate at Runtime—Validate at Boundaries (Book Item 3)
- Type hints perform zero runtime checks. Neither annotations nor `cast()` guarantee that external data matches the declared type.
- Validate external inputs (JSON, CLI args, environment variables, DB rows, LLM outputs) once at the boundary and convert them into validated internal types:
```python
def parse_user(raw: object) -> User:
    if not isinstance(raw, dict):
        raise ValueError("user must be an object")
    uid, name = raw.get("id"), raw.get("name")
    if not isinstance(uid, str) or not isinstance(name, str):
        raise ValueError("id and name must be strings")
    return User(id=uid, name=name)
```
- When dependencies are allowed, use declarative validators such as `pydantic`, `msgspec`, or `attrs` + `cattrs` (matching what the project already uses).
- Calling `cast(User, json.loads(s))` is **not** validation.

Sources: https://typing.python.org/en/latest/reference/best_practices.html, https://docs.python.org/3/library/typing.html, https://docs.python.org/3/whatsnew/3.14.html, https://docs.python.org/3/whatsnew/3.15.html
