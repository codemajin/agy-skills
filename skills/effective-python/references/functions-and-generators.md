# Chapter 3: Functions and Generators (Items 17–25)

Based on Chapters 5–6 of *Effective Python, 3rd Edition* (Functions; Comprehensions and Generators).

## Contents
- Item 17: Never use mutable default arguments
- Item 18: Use keyword-only and positional-only parameters
- Item 19: Raise exceptions instead of returning `None`
- Item 20: Return result objects instead of multi-value tuples
- Item 21: Preserve metadata with `functools.wraps`
- Item 22: Understand closures and `functools.partial`
- Item 23: Prefer comprehensions over `map`/`filter`, max 2 control clauses
- Item 24: Stream large data with generators
- Item 25: Do not mutate caller arguments unexpectedly

## Item 17: Never Use Mutable Default Arguments (Book Item 36)
Default parameter values are evaluated once at function definition time. Using `[]`, `{}`, or `datetime.now()` shares or freezes that object across all calls.
```python
# Don't
def add(item, bucket=[]):
    bucket.append(item)
    return bucket

def log(msg, when=datetime.now()): ...

# Do
def add(item: str, bucket: list[str] | None = None) -> list[str]:
    """Create a new list when bucket is omitted."""
    if bucket is None:
        bucket = []
    bucket.append(item)
    return bucket
```
- For dataclass fields, use `field(default_factory=list)`.
- Document dynamic defaults in the docstring. Caught by ruff `B006` / `B008`.
- Module-level constants used as defaults (`def f(limit=MAX_SIZE)`) are also bound at definition time—reassignment or `monkeypatch` in tests will not affect them. If runtime lookup is needed, default to `None` and read the constant inside the function.

## Item 18: Use Keyword-Only and Positional-Only Parameters (Book Items 35, 37)
```python
def fetch(url: str, /, *, timeout: float = 10.0, retries: int = 3) -> bytes: ...
fetch("https://example.com", timeout=5)     # timeout must be passed by name
```
- Make boolean and numeric options keyword-only (after `*`) so call sites remain self-documenting.
- Make parameters positional-only (before `/`) when you do not want their names frozen into the public API.
- Reserve `*args` for homogeneous variadic inputs. Remember that unpacking a generator with `*` materializes the entire sequence into a tuple, so never pass huge iterators via `*` (Book Item 34).

## Item 19: Raise Exceptions Instead of Returning `None` (Book Item 32)
```python
# Don't: 0 and None are both falsy, inviting `if not result:` bugs
def safe_div(a, b):
    try:
        return a / b
    except ZeroDivisionError:
        return None

# Do
def div(a: float, b: float) -> float:
    """Raise ValueError if b is zero."""
    try:
        return a / b
    except ZeroDivisionError as exc:
        raise ValueError("divisor must not be zero") from exc
```
- Returning `T | None` is fine when "not found" is a normal outcome (such as a lookup) and type annotations force callers to handle `None`. Use exceptions for failures (invalid input, external errors).

## Item 20: Return Result Objects Instead of Multi-Value Tuples (Book Item 31)
Returning 4 or more values in a tuple makes unpacking order fragile and unreadable.
```python
@dataclass(frozen=True, slots=True)
class Stats:
    count: int
    mean: float
    median: float
    stdev: float

def summarize(xs: Sequence[float]) -> Stats: ...
```

## Item 21: Preserve Metadata with `functools.wraps` (Book Item 38)
```python
def retry[**P, R](times: int) -> Callable[[Callable[P, R]], Callable[P, R]]:   # Python 3.12+ syntax
    def deco(fn: Callable[P, R]) -> Callable[P, R]:
        @functools.wraps(fn)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            for attempt in range(times):
                try:
                    return fn(*args, **kwargs)
                except TransientError:
                    if attempt == times - 1:
                        raise
            raise AssertionError("unreachable")
        return wrapper
    return deco
```
- Without `@functools.wraps`, `__name__`, `__doc__`, and `inspect.signature` are lost, breaking debugging, help output, and doc generation.
- On Python 3.11 and earlier, declare `P = ParamSpec("P")` and `R = TypeVar("R")` at module scope.

## Item 22: Understand Closures and `functools.partial` (Book Items 33, 39)
- Rebinding an outer variable inside a closure requires `nonlocal`. Once state grows beyond trivial counters, switch to a class.
- Lambdas defined inside loops late-bind the loop variable (all capture the final value). Use `functools.partial` to bind arguments eagerly:
```python
handlers = [functools.partial(handle, kind) for kind in kinds]   # lambda: handle(kind) captures the last kind
```

## Item 23: Prefer Comprehensions Over `map`/`filter`, Max 2 Clauses (Book Items 40–42)
```python
squares = [x * x for x in xs if x > 0]                 # Clearer than map + filter + lambda
index = {u.id: u for u in users}
```
- If a comprehension needs 3 or more `for`/`if` clauses, write a regular loop or helper function instead.
- Use a walrus expression to avoid computing the same value twice (`[y for x in xs if (y := f(x)) is not None]`).
- On Python 3.15+, `[*xs for xs in groups]` flattens directly; on earlier versions use `list(itertools.chain.from_iterable(groups))`.
- Never use a comprehension purely for side effects (`[print(x) for x in xs]`).

## Item 24: Stream Large Data with Generators (Book Items 43–47)
```python
def read_records(path: Path) -> Iterator[Record]:
    with path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            yield Record.from_row(row)

total = sum(r.amount for r in read_records(path))      # Does not load all records into memory
```
- When callers do not need the entire result materialized at once, yield items instead of accumulating a list. Use generator expressions `(...)`.
- Compose generators with `yield from`. Avoid `send()` and `throw()`; use a class when stateful bidirectional control is needed (Book Items 46, 47).
- If a generator opens a file itself and the caller stops iterating early, closing is left to garbage collection. Prefer opening resources in the caller with `with` and passing them in (Book Item 89).

## Item 25: Do Not Mutate Caller Arguments Unexpectedly (Book Item 30)
- Mutating a received `list` or `dict` alters the caller's state. Unless in-place mutation is the function's explicit purpose, copy or return a new object.
- Functions whose purpose *is* in-place mutation should state so in their name and docstring and return `None` (matching `list.sort()`).
- Annotate read-only inputs with `Sequence` / `Mapping` to signal non-mutation.

Sources: Book TOC, https://docs.python.org/3/reference/compound_stmts.html#function-definitions, https://docs.python.org/3/library/functools.html
