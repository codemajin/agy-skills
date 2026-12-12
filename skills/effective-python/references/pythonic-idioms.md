# Chapter 2: Pythonic Idioms (Items 7–16)

Based on Chapters 1–4 of *Effective Python, 3rd Edition* (Pythonic Thinking, Strings and Slicing, Loops and Iterators, Dictionaries), updated for current Python releases.

## Contents
- Item 7: Follow PEP 8 and extract helper functions for complex expressions
- Item 8: Prefer unpacking over indexing
- Item 9: Use assignment expressions (walrus) only to reduce duplication
- Item 10: Use `match` for structural destructuring
- Item 11: Convert `bytes` and `str` at boundaries and specify `encoding`
- Item 12: Format with f-strings; use t-strings for safe structured assembly
- Item 13: Use `enumerate`, `zip(strict=True)`, and `itertools`
- Item 14: Never mutate containers while iterating; iterators are one-shot
- Item 15: Handle missing keys with `get`, `defaultdict`, and `Counter`
- Item 16: Prefer classes over deeply nested containers

## Item 7: Follow PEP 8 and Extract Helper Functions (Book Items 2, 4)
- Leave formatting to a formatter (`ruff format` / `black`) and do not debate style.
- Naming: `snake_case` for functions/variables, `CapWords` for classes, `UPPER_CASE` for constants, leading `_` for internal names.
- Check emptiness with `if not seq:` and `None` with `is None` / `is not None` (`== None` can be overridden by `__eq__`).
- When a single line packed with `or`, conditional expressions, or nested comprehensions becomes hard to read, extract a named helper function.

```python
# Don't
port = int(cfg.get("port") or os.environ.get("PORT") or 0) or 8080

# Do
def resolve_port(cfg: Mapping[str, str]) -> int:
    raw = cfg.get("port") or os.environ.get("PORT")
    return int(raw) if raw else 8080
```

## Item 8: Prefer Unpacking Over Indexing (Book Items 5, 6, 16)
```python
# Don't
name, rest = item[0], item[1:]

# Do
name, *rest = item
for key, value in mapping.items(): ...
first, second = pair            # Raises ValueError immediately on wrong length
```
- Write single-element tuples with parentheses `(x,)` (a bare trailing comma is easy to miss).
- Avoid combining start/end and stride in one slice (`[::2]`); split into two steps (Book Item 15).

## Item 9: Use Assignment Expressions Only to Reduce Duplication (Book Items 8, 42)
```python
if (m := PATTERN.search(line)) is not None:
    handle(m.group(1))

while chunk := f.read(8192):
    process(chunk)
```
- Use `:=` to avoid repeating a computation or to combine fetch-and-test cleanly. Avoid embedding multiple assignments inside a single expression.

## Item 10: Use `match` for Structural Destructuring (Book Item 9, 3.10+)
```python
match event:
    case {"type": "click", "pos": (x, y)}:
        click(x, y)
    case {"type": "key", "key": str(k)}:
        press(k)
    case _:
        raise ValueError(f"unknown event: {event!r}")
```
- Great for JSON-like nested dicts, ASTs, and commands. For simple value comparisons (`case 1:`, `case 2:`), `if`/`elif` or a `dict` lookup table is clearer.
- `case name:` binds (captures) a variable. To compare against a constant, use a dotted name like `case Color.RED:`.

## Item 11: Convert `bytes` and `str` at Boundaries and Specify `encoding` (Book Item 10)
- Exchange `bytes` with external systems (files, sockets, subprocesses), keep `str` internally, and `decode`/`encode` once at the boundary.
- Always pass `encoding="utf-8"` to `open()`. Python 3.15 makes UTF-8 the default, but 3.14 and earlier depend on the OS locale (e.g., `cp1252` or `cp932` on Windows; ruff `PLW1514`).
- For subprocess text output: `subprocess.run(..., capture_output=True, text=True, encoding="utf-8")`.

## Item 12: Format with f-Strings; Use t-Strings for Safe Assembly (Book Items 11, 12, 13)
- Use f-strings for display formatting—clearer than `%` or `str.format`. Use `f"{value=}"` for debugging and `!r` for `repr`.
- In `logging`, pass arguments lazily (`logger.info("user=%s", user)`) rather than f-strings (Item 47).
- Never build SQL, shell commands, or HTML with f-strings (Items 64, 68). Python 3.14's t-strings (`t"..."`) return a `Template` separating static text from interpolations so supporting libraries can escape safely; use t-strings when calling an API that accepts them.
- Avoid implicit string literal concatenation inside collections (`["a" "b", "c"]`), which looks like a missing-comma bug (Book Item 13, ruff `ISC`).

## Item 13: Use `enumerate`, `zip(strict=True)`, and `itertools` (Book Items 17, 18, 23, 24)
```python
for i, row in enumerate(rows, start=1): ...
for name, score in zip(names, scores, strict=True): ...   # Raises ValueError on length mismatch (3.10+)
any(is_bad(x) for x in xs)                                # Short-circuits without allocating a list
for batch in itertools.batched(items, 100): ...           # 3.12+; use islice on earlier versions
for a, b in itertools.pairwise(points): ...               # 3.10+
```
- Do not write `for i in range(len(xs))` unless you specifically need the index.
- Avoid `for`/`while` `else` clauses—they are frequently misread (Book Item 19). Do not reference loop variables after the loop ends (Book Item 20; undefined if the loop executes zero times).

## Item 14: Never Mutate Containers While Iterating; Iterators Are One-Shot (Book Items 21, 22)
```python
# Don't: mutating during iteration skips items or raises RuntimeError
for k in d:
    if d[k] is None:
        del d[k]

# Do
d = {k: v for k, v in d.items() if v is not None}
```
- Iterators (including generators) passed as arguments can only be consumed once. If a function iterates twice, require `Sequence` or materialize with `list()` up front. Distinguish `Iterable` vs. `Sequence` in type annotations to communicate intent.

## Item 15: Handle Missing Keys with `get`, `defaultdict`, and `Counter` (Book Items 25–28)
```python
count = counts.get(word, 0) + 1                 # Single lookup
groups: defaultdict[str, list[Item]] = defaultdict(list)
groups[item.kind].append(item)
top = Counter(words).most_common(10)
```
- Avoid double lookups (`if key in d: ... d[key]`) and noisy `try: d[key] except KeyError`.
- Use `defaultdict` for internal aggregation, `get` when you do not want to mutate a caller-supplied dict, and `__missing__` when defaults depend on the key.
- `dict` insertion order is guaranteed, but if an API relies on ordering semantics, state so explicitly in its docstring and types (Book Item 25).

## Item 16: Prefer Classes Over Deeply Nested Containers (Book Item 29)
When types turn into `dict[str, dict[str, list[tuple[int, float]]]]`, refactor into dataclasses (Item 26). Field names make intent readable and let type checkers verify access.

Sources: Book TOC https://www.informit.com/store/effective-python-125-specific-ways-to-write-better-9780138172183, https://docs.python.org/3/library/itertools.html, https://docs.python.org/3/whatsnew/3.14.html (t-strings)
