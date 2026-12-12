# Review Checklist

## Contents
- Severity Criteria
- 1. Baseline / 2. Security / 3. Correctness / 4. Concurrency / 5. Performance / 6. Design & Typing / 7. Project
- Backward-Compatible Refactoring Playbook for Public APIs
- Report Template

Work through this checklist from top to bottom, tagging every finding with `Item N` and a severity level. Corresponding `check_py.py` IDs (`PY0xx`) are noted inline.

## Severity Criteria

| Severity | Criteria |
|---|---|
| Critical | Arbitrary code execution, injection, data corruption—exploitable or guaranteed runtime failure |
| High | Failure, data leak, or indefinite hang under specific conditions; EOL Python version |
| Medium | Latent bugs, major maintainability impact, or clear performance issues |
| Low | Style, modernizing syntax, or minor ergonomic improvements |

Adjust severity based on whether untrusted external input reaches the sink (e.g., `shell=True` with a hardcoded string is Low, but with external input is Critical). If reachability is unknown, state conditionally ("Critical if external input reaches it").

## 1. Baseline
- [ ] Verified target Python version and `requires-python`; Python ≤3.10 is High (Item 1)
- [ ] All syntax and APIs work on the minimum supported version (Item 6)

## 2. Security (Chapter 9)
- [ ] Untrusted data is never loaded with `pickle` / `shelve` / `yaml.load` (Item 62, PY020, PY021)
- [ ] No external input reaches `eval` / `exec` (Item 63, PY022)
- [ ] `subprocess` uses argument lists; no external input enters `shell=True` or `os.system` (Item 64, PY023, PY024)
- [ ] Every HTTP call specifies a timeout; no `verify=False` (Item 65, PY025, PY026)
- [ ] File paths and archive extraction stay within a base directory; `tarfile` specifies `filter=` (Item 66, PY027)
- [ ] Tokens use `secrets`, passwords use a KDF, non-security `md5`/`sha1` sets `usedforsecurity=False` (Item 67, PY028, PY029)
- [ ] No `tempfile.mktemp` (PY030)
- [ ] SQL uses placeholders; no secrets appear in logs, exceptions, or `repr` (Item 68, PY031)
- [ ] `assert` is not used for authorization or input validation (Item 45)

## 3. Correctness
- [ ] No mutable or definition-time-evaluated default arguments (Item 17, PY001)
- [ ] No bare `except:`, `except BaseException`, or `except ...: pass`; re-raised exceptions use `from` (Items 42, 43, PY002, PY003, PY004, PY009)
- [ ] No `return` / `break` / `continue` inside `finally` (Item 46, PY005)
- [ ] No `== None` / `!= None` (Item 7, PY006)
- [ ] No mutating containers while iterating; iterators are not consumed twice (Item 14)
- [ ] Caller arguments are not mutated unexpectedly (Item 25)
- [ ] `datetime` objects are timezone-aware; no `utcnow()` / `utcfromtimestamp()` (Item 48, PY007)
- [ ] Money is not represented as `float` (Item 48)
- [ ] `open()` specifies `encoding=` when targeting Python ≤3.14 (Item 11, PY008)
- [ ] Failures do not return `None` in ways callers can confuse with falsy values (Item 19)

## 4. Concurrency (Chapter 7)
- [ ] No `time.sleep`, `requests`, or sync blocking I/O inside `async def` (Item 52, PY040, PY041)
- [ ] `create_task` return values are retained or managed by `TaskGroup` (Item 53, PY042)
- [ ] Concurrency is bounded (`Semaphore`, pool size) (Item 53)
- [ ] `CancelledError` is not swallowed (Item 42)
- [ ] Shared state is protected by `Lock` or `Queue` (Items 50, 55)
- [ ] `ProcessPoolExecutor` tasks are picklable, guarded by `if __name__ == "__main__":`, and compatible with 3.14's `forkserver` default (Item 54)

## 5. Performance (Chapter 8; mandatory for optimization tasks)
- [ ] No `x in list` inside loops, no `str +=` inside loops, no `list.pop(0)` / `insert(0, ...)` (Items 57, 58, PY050, PY051)
- [ ] Large datasets are streamed rather than loaded entirely into memory (Items 24, 59)
- [ ] Improvements are backed by before/after measurements (Item 56)

## 6. Design and Typing
- [ ] Public functions have type annotations; `Any` is minimized (Items 34, 36)
- [ ] External inputs are validated at boundaries (not merely annotated or `cast`) (Item 40)
- [ ] Legacy typing (`List`, `Optional`, `typing.Callable`) modernized where supported by `requires-python` (Item 37, PY060, Low)
- [ ] `# type: ignore` includes an error code and rationale (Item 39)
- [ ] Deeply nested containers and 4+-element tuple returns replaced with classes (Items 16, 20)
- [ ] Libraries define a root exception (Item 43)
- [ ] Logging uses `getLogger(__name__)` and lazy `%s` formatting; libraries do not attach handlers (Item 47, PY061)

## 7. Project
- [ ] `pyproject.toml` defines `[build-system]`, `requires-python`, and SPDX `license` (Item 73, PY070–PY074)
- [ ] Dev dependencies are separated into `[dependency-groups]` (Item 74)
- [ ] Lockfile exists and CI runs `--locked` (Item 75)
- [ ] Newly added dependencies were verified for spelling, maintenance, and audits (Item 76)
- [ ] GitHub Actions pinned by SHA; PyPI publishing uses Trusted Publishing (Item 77)
- [ ] Tests exist and do not contact live external services (Items 69, 70)

## Backward-Compatible Refactoring Playbook for Public APIs

| Desired Change | Backward-Compatible Approach |
|---|---|
| Fix mutable default argument | Default to `None` and initialize inside the function (call sites unchanged) |
| Replace `None` failure return with exception | Add a new function and deprecate the old one with a warning, or subclass `ValueError` for gradual migration |
| Add parameter | Make it keyword-only with a default value |
| Rename parameter | Accept the old name too and emit `DeprecationWarning` |
| Make sync function async | Add a separate async variant; keep the sync version intact |
| Replace tuple return with dataclass | Use `NamedTuple` so tuple unpacking continues to work |
| Change raised exception type | Subclass the new exception from the old one |
| Remove unexpected argument mutation | Mutation may be relied upon—document current behavior, add a non-mutating replacement, and flag migration under "Needs Decision" |
| Change timestamp/number output format | Preserve formatting via conversion; flag format changes under "Needs Decision" |

## Report Template
When a modification task has a 1:1 mapping between findings and edits, you may omit "Changes" and record actions in the "Action" column of the findings table.

```markdown
**Assumptions**: Python 3.x (basis: requires-python / local version), package manager, project kind (app / library / script)

### Findings
| # | Location | Severity | Item | Summary | Action (Fixed / Needs Decision / Report Only) |
|---|---|---|---|---|---|

### Changes
- File-by-file summary of what changed and why

### Behavioral Changes
- Impact on callers, outputs, exceptions, or performance

### Needs Decision
1. Decision required, options, and recommendation

### Checks Run and Results
| Check | Result |
|---|---|
| check_py.py | Before: N findings -> After: M findings (reason for any remaining) |
| ruff / type checker / pytest | |

### Not Run
- What was skipped and why
```
