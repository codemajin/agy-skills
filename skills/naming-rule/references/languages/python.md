# Python Naming (PEP 8)

Sources: https://peps.python.org/pep-0008/#naming-conventions / ruff: https://docs.astral.sh/ruff/rules/#pep8-naming-n

## Casing
| Kind | Form | Examples |
|---|---|---|
| Package | Short lowercase; `_` discouraged | `mypkg` |
| Module | Short lowercase; `_` ok for readability | `order_service.py` |
| Class | CapWords | `OrderService` |
| Exception | CapWords + `Error` (if an error) | `PaymentError` |
| Function, method, variable, instance attr | snake_case | `send_invoice`, `retry_count` |
| Constant (module-level) | UPPER_CASE | `MAX_OVERFLOW` |
| Type variable | Short CapWords; variance `_co`/`_contra` | `T`, `AnyStr`, `T_co` |
| First method argument | `self` / `cls` | |
- General rule: Public API names should reflect usage rather than implementation.
- Use `mixedCase` only in contexts where that is already the prevailing style (e.g., backward
  compatibility with legacy libraries).

## Acronyms
- Capitalize all letters of an acronym in CapWords: `HTTPServerError` (better than
  `HttpServerError`). Lowercase in `snake_case`: `http_server_error`.

## Prefixes & Suffixes
- `_name`: Non-public (weak internal-use indicator). Default to non-public when unsure.
- `__name`: Use only to avoid name clashes with subclasses (name mangling).
- `name_`: Avoid clashes with keywords (`class_` is better than `clss`).
- `__name__`: Never invent your own dunder names.
- C extension implementation modules use a leading `_` (e.g., `_socket`).

## Python-Specific Idioms
- Prefer `@property` over getter/setter methods (`order.total`).
- Mutating / non-mutating: `list.sort()` vs. `sorted()`.
- Booleans: `is_valid`, `has_items`; predicate functions also start with `is_`.
- Prefix internal interfaces with `_` regardless of `__all__`.

## Avoid
- Single-letter `l`, `O`, `I` (easily confused with digits).
- Shadowing built-in names (`list`, `id`, `type`, `input`) with variable names (general best
  practice, not strictly PEP 8). Prefer a role name (`user_id`) or a trailing `_` as for keyword
  clashes (PEP 8 illustrates `class_`).

## Tooling
- ruff `N` (`pep8-naming`): N801 class name, N802 function name, N803 argument name, N804/N805
  `cls`/`self`, N806 local variable, N807 dunder function, N811–N817 import aliases, N815/N816
  mixedCase, N818 `Error` suffix on exceptions, N999 module name. Configure exceptions via
  `lint.pep8-naming.ignore-names`.
