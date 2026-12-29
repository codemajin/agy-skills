# Chapter 1: Versions and Toolchain (Items 1–6)

## Contents
- Python Release Status (as of 2026-11-26)
- Item 1: Check the Python version and avoid EOL releases
- Item 2: Check behavioral changes first when upgrading
- Item 3: Manage environments and dependencies with `uv` (or match existing)
- Item 4: Unify linting and formatting with `ruff`
- Item 5: Run a type checker in CI
- Item 6: Keep syntax within `requires-python`
- Appendix: Feature Quick Reference by Version

## Python Release Status (as of 2026-11-26)

| Version | Status | Initial Release | End of Life |
|---|---|---|---|
| 3.16 | In development | 2027-10 (planned) | 2032-10 |
| 3.15 | Bugfix (latest 3.15.2) | 2026-10-09 | 2031-10 |
| 3.14 | Bugfix | 2025-10-07 | 2030-10 |
| 3.13 | Security fixes only | 2024-10-07 | 2029-10 |
| 3.12 | Security fixes only | 2023-10-02 | 2028-10 |
| 3.11 | Security fixes only | 2022-10-24 | 2027-10 |
| 3.10 and earlier | **End of Life** | — | 2026-10-01 |

Source: https://devguide.python.org/versions/ (planned dates are subject to change)

Tools: `uv` 0.13.10 (2026-11-24), `ruff` 0.17.6 (2026-11-19), `ty` 0.0.111 (0.0.x, no stability guarantee yet).

---

## Item 1: Check the Python Version and Avoid EOL Releases (Book Item 1)
- Determine the target version from `requires-python` (`pyproject.toml`), `.python-version`, lockfiles, CI matrices, and `Dockerfile` `FROM python:`. Do not assume local `python3` matches the target.
- Default for new projects: Python 3.14, `requires-python = ">=3.12"`. Before adopting 3.15, verify that dependencies (especially C extensions) publish wheels for it.
- Python 3.10 and earlier reached EOL on 2026-10-01. In reviews, flag EOL targets as **High** (no security patches) and recommend upgrading.
- Runtime inspection: `python -VV`, `sys.version_info >= (3, 12)`. Check free-threaded builds with `sysconfig.get_config_var("Py_GIL_DISABLED")`.

Rationale: Syntax and default behavior vary across versions; verifying against the wrong version leads to syntax errors or subtle behavior drift in production.

## Item 2: Check Behavioral Changes First When Upgrading
Before adopting new features during an upgrade, check where existing code silently changes behavior:

| Version | Behavioral Change | Mitigation |
|---|---|---|
| 3.12 | `datetime.utcnow()` / `utcfromtimestamp()` deprecated | Use `datetime.now(UTC)` |
| 3.12 | `distutils` removed | Migrate to `setuptools` or another build backend |
| 3.13 | `typing.AnyStr` deprecated (planned removal 3.18) | Use PEP 695 type parameter syntax |
| 3.14 | Default `multiprocessing` / `ProcessPoolExecutor` start method on Linux (non-macOS Unix) changed from **`fork` → `forkserver`** | Ensure arguments/callables are picklable and guarded by `if __name__ == "__main__":`; pass `mp_context=multiprocessing.get_context("fork")` if legacy behavior is required |
| 3.14 | Default `tarfile` extraction filter changed to **`data`** (previously fully trusted) | Pass `filter=` explicitly to declare intent (Item 66) |
| 3.14 | Deferred evaluation of annotations (PEP 649/749); affects code reading `__annotations__` directly | Use `annotationlib.get_annotations()`; `from __future__ import annotations` is planned for future removal |
| 3.14 | `asyncio` event loop policy APIs (`set_event_loop_policy`, etc.) deprecated (removal in 3.16); `asyncio.get_event_loop()` raises `RuntimeError` when no loop is running | Use `asyncio.run(main(), loop_factory=...)` or `asyncio.Runner` |
| 3.14 | `return` / `break` / `continue` inside `finally` emits `SyntaxWarning` | See Item 46 |
| 3.15 | **UTF-8 is the default encoding** (PEP 686) | No impact if `open()` already specifies `encoding=`; audit code relying on locale encoding (`PYTHONUTF8=0` reverts) |
| 3.15 | `profile` module deprecated (removal in 3.17) | Use `profiling.tracing` / `cProfile` |
| 3.15 | Removed keyword-arg `typing.NamedTuple("P", x=int)`, `sre_*`, `http.server` CGI, etc. | Review the "Removed" section of What's New |

Upgrade procedure:
1. Read "Removed", "Deprecated", and "Porting to" in What's New (https://docs.python.org/3/whatsnew/3.14.html, https://docs.python.org/3/whatsnew/3.15.html).
2. Run `python -W error::DeprecationWarning -m pytest` on the current version to surface deprecated usages.
3. Run tests on the new version, upgrade incompatible dependencies, and include both old and new versions in the CI matrix during transition.

## Item 3: Manage Environments and Dependencies with `uv` (Match Existing) (Book Item 117)
- If the project already uses `pip` + `requirements*.txt`, `poetry`, or `pdm`, stay with it—never migrate to `uv` unprompted (propose it if helpful).
- Use `uv` for new projects:

```bash
uv init --package myapp          # src-layout app/library (--lib for a library)
uv python pin 3.14               # writes .python-version
uv add httpx                     # runtime dependency (project.dependencies)
uv add --dev pytest ruff mypy    # dev tools ([dependency-groups] dev)
uv sync --locked                 # reproduce exact environment from lockfile (CI)
uv run pytest
```
- Never run `pip install` into the system Python; always use a virtual environment or `uv`.

## Item 4: Unify Linting and Formatting with `ruff` (Book Item 2)
- If the project already configures `black` / `isort` / `flake8`, follow it; for new projects, use `ruff` for both linting and formatting.
- Explicitly list `select` rules so upgrades to `ruff` do not silently change rule sets:

```toml
[tool.ruff]
line-length = 100
target-version = "py312"        # Inferred from requires-python, or set explicitly

[tool.ruff.lint]
select = ["E4", "E7", "E9", "F", "B", "UP", "SIM", "I", "S", "PERF", "ASYNC", "DTZ", "PTH", "RUF", "PT", "LOG", "G"]
# ignore = ["RUF001", "RUF002", "RUF003"]   # Optional: avoid ambiguous-character warnings in CJK comments/strings

[tool.ruff.lint.per-file-ignores]
"tests/**" = ["S101"]           # Allow assert in tests
```
- For unconfigured projects via CLI: `ruff check --line-length 100 --select E4,E7,E9,F,B,UP,SIM,I,S,PERF,ASYNC,DTZ,PTH,RUF .`.
- When using `ruff format`, omit `E501` (line length) from lint `select` (the template selects `E4`, `E7`, `E9`) and match existing `line-length`.
- Key rule prefixes: `B` (bugbear: mutable defaults, etc.), `UP` (pyupgrade), `S` (bandit security), `ASYNC`, `PERF`, `DTZ` (naive datetimes), `PTH` (`pathlib`).
- Source: https://docs.astral.sh/ruff/rules/

## Item 5: Run a Type Checker in CI (Book Item 124)

| Situation | Choice |
|---|---|
| Project already configures `mypy`, `pyright`, or `ty` | Use the existing tool |
| New project, standard choice | `mypy` (reference implementation) or `pyright` (fast, strong editor integration) |
| Maximum speed and willing to accept `0.0.x` churn | `ty` (Astral; no stable release declared as of 2026-11) |

```toml
[tool.mypy]
strict = true
python_version = "3.12"
```
- When adopting `strict` on a legacy codebase, roll it out incrementally per module using `[[tool.mypy.overrides]]`.

## Item 6: Keep Syntax Within `requires-python`
Before using any syntax or stdlib API, verify it works on the minimum version in `requires-python` (see table below). Libraries should test against their minimum supported Python version in CI.

---

## Appendix: Feature Quick Reference by Version

| Version | Notable Additions |
|---|---|
| 3.9 | Built-in generics (`list[int]`), `str.removeprefix`, `zoneinfo` |
| 3.10 | `X \| Y` union syntax, `match` statement, `zip(strict=True)`, `itertools.pairwise`, dataclass `slots=`/`kw_only=` |
| 3.11 | `ExceptionGroup`/`except*`, `add_note`, `asyncio.TaskGroup`, `asyncio.timeout`, `tomllib`, `typing.Self`/`Never`/`assert_never`, `datetime.UTC` |
| 3.12 | `type` statement & `def f[T]()` (PEP 695), `@typing.override`, relaxed f-strings (PEP 701), `itertools.batched`, eager task factory |
| 3.13 | `TypeIs`, `ReadOnly`, `TypeVar` defaults, new REPL, experimental free-threaded build, `copy.replace` |
| 3.14 | Deferred annotation evaluation, t-strings (`string.templatelib`), official free-threaded support, `concurrent.interpreters` / `InterpreterPoolExecutor`, `except A, B:`, `compression.zstd`, `uuid7()`, `Path.copy`/`move`, `python -m asyncio ps`/`pstree`, `pdb -p PID` |
| 3.15 | `lazy import` (PEP 810), `frozendict` (PEP 814), `sentinel` (PEP 661), UTF-8 default, `profiling.sampling`, unpacking in comprehensions `[*x for x in xs]`, `TypedDict` `closed`/`extra_items`, `TypeForm`, `asyncio.TaskGroup.cancel()`, `re.prefixmatch()` |

Sources: https://docs.python.org/3/whatsnew/3.14.html, https://docs.python.org/3/whatsnew/3.15.html, https://docs.python.org/3/library/typing.html
