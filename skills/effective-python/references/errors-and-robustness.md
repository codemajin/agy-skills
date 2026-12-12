# Chapter 6: Errors and Robustness (Items 41–48)

Based on Chapter 10 (Robustness) and parts of Chapter 12 (`datetime`, `decimal`) of *Effective Python, 3rd Edition*, plus the official Python logging HOWTO.

## Contents
- Item 41: Keep `try` blocks narrow and use `else`/`finally`
- Item 42: Avoid bare `except:` and silent swallowing
- Item 43: Chain exceptions with `from` and define a root exception
- Item 44: Manage cleanup with `with`
- Item 45: Reserve `assert` for internal invariants only
- Item 46: Never `return`/`break`/`continue` from `finally`
- Item 47: Use `getLogger(__name__)` and lazy formatting in `logging`
- Item 48: Use timezone-aware `datetime` for timestamps and `Decimal` for money

## Item 41: Keep `try` Blocks Narrow and Use `else`/`finally` (Book Items 80, 83)
```python
try:
    raw = path.read_text(encoding="utf-8")      # Only the single operation that may raise
except FileNotFoundError:
    return default
else:
    return parse(raw)                           # Exceptions from parse() are not conflated with FileNotFoundError
```
- Put only the statement expected to raise the caught exception inside `try`. Broad `try` blocks accidentally catch unrelated failures.
- Use `finally` for cleanup that must run regardless of success; prefer `with` for resource management (Item 44).

## Item 42: Avoid Bare `except:` and Silent Swallowing (Book Items 85, 86)

| Pattern | Problem | Alternative |
|---|---|---|
| `except:` / `except BaseException:` | Catches `KeyboardInterrupt`, `SystemExit`, and `asyncio.CancelledError` | Catch specific exception types; use `except Exception` at top-level logging boundaries |
| `except Exception: pass` | Silently hides failures and makes debugging impossible | Do not catch what you cannot handle; otherwise call `logger.exception(...)` and re-raise or take explicit fallback action |
| `except Exception as e: raise MyError(str(e))` | Loses the original traceback | `raise MyError(...) from e` |
| `except (A, B):` | Fine | On Python 3.14+, `except A, B:` is also valid (when `as` is omitted) |

- In `asyncio`, swallowing `CancelledError` breaks task cancellation; if caught for cleanup, always re-raise.
- Even for best-effort operations (e.g., sending non-critical notifications), log the failure and document in a comment why it is ignored.
- On Python 3.11+, handle `ExceptionGroup` (e.g., from `TaskGroup`) selectively with `except* ValueError:`.

## Item 43: Chain Exceptions with `from` and Define a Root Exception (Book Items 87, 88, 121)
```python
class PaymentError(Exception):
    """Base exception raised by this package."""

class CardDeclined(PaymentError): ...
class GatewayUnavailable(PaymentError): ...

try:
    resp = client.charge(...)
except httpx.TimeoutException as exc:
    raise GatewayUnavailable("payment gateway timed out") from exc
```
- Libraries should define a root exception so callers can catch `except PaymentError` for all package failures without coupling to underlying transport libraries.
- Use `from exc` to preserve the causal chain; use `from None` only when intentionally hiding internal causes.
- Attach extra context with `exc.add_note("while importing row 42")` (3.11+).
- Exception variables (`as exc`) are deleted upon exiting the `except` block (Book Item 84); assign to another variable if needed afterward.

## Item 44: Manage Cleanup with `with` (Book Items 82, 89)
```python
with open(path, encoding="utf-8") as f, lock:
    ...
with contextlib.suppress(FileNotFoundError):
    path.unlink()
with tempfile.TemporaryDirectory() as tmp: ...
```
- Always manage files, locks, sockets, database connections, and temporary files with `with`. Build custom resource managers with `@contextlib.contextmanager` or `__enter__`/`__exit__`; manage dynamic numbers of resources with `contextlib.ExitStack`.
- In async code, use `async with` and `contextlib.aclosing()` for async generators.

## Item 45: Reserve `assert` for Internal Invariants Only (Book Items 81, 90)
- `python -O` strips all `assert` statements. Never use `assert` for input validation, authorization, or required production checks (ruff `S101`).
- Use `assert` solely for internal invariants ("reaching this branch means a bug in my own code"). Raise `ValueError` / `TypeError` / `PermissionError` for bad inputs or unauthorized calls.
- Do not attempt to set `__debug__ = False`.

## Item 46: Never `return`/`break`/`continue` from `finally` (PEP 765)
```python
# Don't: silently swallows any active exception (SyntaxWarning in 3.14+)
def f():
    try:
        risky()
    finally:
        return "done"
```
- `return`, `break`, or `continue` inside `finally` discards any exception in flight. Put only cleanup in `finally` and return after the `try` block.

## Item 47: Use `getLogger(__name__)` and Lazy Formatting in `logging`
```python
logger = logging.getLogger(__name__)
logger.info("imported %d rows from %s", n, path)       # Lazy: skipped if INFO is disabled
if logger.isEnabledFor(logging.DEBUG):
    logger.debug("state=%s", expensive_dump())
try: ...
except ValueError:
    logger.exception("failed to parse %s", path)        # Includes traceback
```
- Libraries should never log to the root logger or attach handlers other than `NullHandler`. Configure logging (`basicConfig` / `dictConfig`) once at the application entry point.
- Note that `dictConfig` sets `disable_existing_loggers=True` by default; pass `False` when needed.
- Offload slow handlers (SMTP, network) to a background thread using `QueueHandler` + `QueueListener`—especially critical in `asyncio` so logging never blocks the event loop.
- Never log passwords, tokens, or PII (Item 68). Guard against log injection (newlines in untrusted strings) by formatting with `%r` or structured logging.
- Use `print()` for script output and `logging` for diagnostics.
- Sources: https://docs.python.org/3/howto/logging.html, https://docs.python.org/3/howto/logging-cookbook.html

## Item 48: Use Aware `datetime` for Time and `Decimal` for Money (Book Items 105, 106, 113)
```python
from datetime import UTC, datetime          # UTC is 3.11+; earlier use timezone.utc
from zoneinfo import ZoneInfo

now = datetime.now(UTC)                     # datetime.utcnow() is deprecated (3.12) and returns naive
local = now.astimezone(ZoneInfo("Asia/Tokyo"))
elapsed = time.perf_counter() - start       # Use perf_counter / monotonic for durations (wall clock can jump)
price = Decimal("19.99") * 3                # Never construct from float: Decimal(19.99) embeds binary error
math.isclose(a, b, rel_tol=1e-9)            # Float comparison
```
- Replacing `utcnow()` with `now(UTC)` adds `+00:00` to `isoformat()` output. If persisted data or API contracts require preserving the naive format, use `now(UTC).replace(tzinfo=None).isoformat()` and flag any format change under "Needs Decision."
- Store, compare, and compute timestamps in UTC-aware `datetime`; convert to local time zones only for display. Mixing naive and aware datetimes causes `TypeError` or silent offsets (ruff `DTZ`).
- For money and exact decimal quantities, construct `Decimal` from strings or integers, and specify rounding explicitly via `quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`. Integer minor units (e.g., cents) are also effective.
- Sources: https://docs.python.org/3/library/datetime.html, https://docs.python.org/3/library/decimal.html
