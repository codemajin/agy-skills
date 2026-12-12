# Chapter 4: Classes and Data (Items 26–33)

Based on Chapters 7–8 of *Effective Python, 3rd Edition* (Classes and Interfaces; Metaclasses and Attributes).

## Contents
- Item 26: Use `dataclass` for data containers
- Item 27: Functions for simple hooks, `Protocol` for structural interfaces
- Item 28: Prefer polymorphism or `singledispatch` over `isinstance` chains
- Item 29: Plain attributes and `@property` over getters/setters
- Item 30: Prefer public (`_internal`) over name-mangled `__private`
- Item 31: Keep inheritance shallow; prefer composition
- Item 32: Prefer `__init_subclass__` and class decorators over metaclasses
- Item 33: Subclass `collections.abc` for custom containers

## Item 26: Use `dataclass` for Data Containers (Book Items 51, 56)
```python
@dataclass(frozen=True, slots=True, kw_only=True)     # slots / kw_only are 3.10+
class Order:
    id: str
    amount: Decimal
    tags: tuple[str, ...] = ()
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
```

| Use Case | Choice |
|---|---|
| Value objects, config, results | `@dataclass(frozen=True)`; copy-update with `dataclasses.replace()` (3.13+: `copy.replace()`) |
| Mutable internal state | `@dataclass` |
| Lightweight tuple-compatible record | `typing.NamedTuple` |
| Typed JSON dict without conversion | `TypedDict` (Item 38) |
| External input validation & coercion | `pydantic` / `msgspec` (if deps allowed), or `dataclass` + validation function |

- `frozen=True` prevents field rebinding, not mutation of a `list` field; use `tuple`, `frozenset` (or `frozendict` in 3.15+) for true immutability.
- `slots=True` cuts per-instance memory and turns attribute typos into `AttributeError` (Item 59).
- Any class defining custom `__eq__` should also consider `__hash__` (`dataclass(eq=True, frozen=True)` handles this automatically).

## Item 27: Functions for Simple Hooks, `Protocol` for Structural Interfaces (Book Item 48)
- When an extension point needs only a single callback, accept a function (like `key=` or `default_factory`) rather than a single-method class.
- When an interface needs multiple methods, define a `typing.Protocol` (structural subtyping). Callers do not need to inherit from it, making existing classes and test fakes effortless to pass.
```python
class Clock(Protocol):
    def now(self) -> datetime: ...

def is_expired(token: Token, clock: Clock) -> bool:
    return clock.now() >= token.expires_at
```
- Use `abc.ABC` and `@abstractmethod` when you want shared base behavior or explicit registration.

## Item 28: Prefer Polymorphism or `singledispatch` Over `isinstance` Chains (Book Items 49, 50)
- If `if isinstance(x, A): ... elif isinstance(x, B): ...` repeats across multiple places, push behavior into methods on the types.
- When you cannot modify the types (built-ins or third-party classes), use `functools.singledispatch`.
- For closed sets of variants (states, events), combine union types + `match` (Item 10) + `assert_never` so the type checker verifies exhaustiveness:
```python
def area(s: Circle | Square) -> float:
    match s:
        case Circle(r=r):
            return math.pi * r * r
        case Square(side=a):
            return a * a
        case _:
            assert_never(s)
```

## Item 29: Plain Attributes and `@property` Over Getters/Setters (Book Items 58, 59, 60)
- Do not write `get_x()` / `set_x()`. Start with plain attributes and convert to `@property` later if validation or computed values become necessary—call sites remain unchanged.
- Keep properties fast and side-effect-free. If an operation performs I/O or heavy computation, make it a method whose name signals the cost.
- When the same validation logic applies to many attributes, use a descriptor (receiving the attribute name via `__set_name__`).

## Item 30: Prefer Public Over Name-Mangled `__private` (Book Item 55)
- Double-underscore `__x` (name mangling) exists specifically to avoid name clashes in subclasses, not for access control. Mark internal attributes with a single leading underscore `_x`.
- Communicate the public API contract via `__all__` and docstrings (Item 78).

## Item 31: Keep Inheritance Shallow; Prefer Composition (Book Items 53, 54)
- Initialize base classes via `super().__init__()`. Multiple inheritance follows the MRO, so never invoke parent classes by name directly.
- Prefer composition (holding collaborators as attributes) over inheritance. Use stateless mix-ins (no `__init__`, no instance attributes) only for small reusable behaviors.
- On Python 3.12+, annotate overridden methods with `@typing.override` so type checkers catch renamed or mistyped base methods.

## Item 32: Prefer `__init_subclass__` and Class Decorators Over Metaclasses (Book Items 61–66)
```python
class Plugin:
    registry: ClassVar[dict[str, type["Plugin"]]] = {}

    def __init_subclass__(cls, /, name: str, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        Plugin.registry[name] = cls

class CsvExporter(Plugin, name="csv"): ...
```
- Use `__init_subclass__` for subclass validation/registration and class decorators for transforming classes (just like `@dataclass`). Metaclasses compose poorly—inheriting from two bases with different metaclasses causes conflicts.
- Lazy dynamic attributes via `__getattr__` / `__getattribute__` are powerful but break type checkers and IDE completion; restrict them to proxies or compatibility layers.

## Item 33: Subclass `collections.abc` for Custom Containers (Book Item 57)
- For custom sequences or mappings, inherit from `collections.abc.Sequence`, `Mapping`, or `MutableMapping` and implement only the abstract methods—you get consistent `__contains__`, `__iter__`, `get`, etc. for free.
- Subclassing built-in `dict` or `list` directly can bypass your overridden `__setitem__` in C methods like `update()`. Use `collections.UserDict` or `collections.abc` instead.

Sources: Book TOC, https://docs.python.org/3/library/dataclasses.html, https://typing.python.org/en/latest/reference/protocols.html, https://docs.python.org/3/library/collections.abc.html
