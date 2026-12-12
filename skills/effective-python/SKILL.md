---
name: effective-python
description: >
  Applies 80 modern Python best-practice items (modeled on Effective Python 3rd Edition, updated for Python 3.14/3.15)
  to write, review, refactor, optimize, and migrate Python code and pyproject.toml files. Covers Python versions and EOL,
  uv/ruff/type checkers, Pythonic idioms, functions and generators, dataclasses and Protocols, type hints, exceptions and logging,
  asyncio/threads/processes/free-threading, measurement-driven performance tuning, secure defaults (pickle, subprocess, tarfile, SQL, secrets),
  pytest, lockfiles, supply-chain hygiene, and automated checks via scripts/check_py.py. Use whenever creating, editing, reviewing,
  speeding up, or upgrading .py, pyproject.toml, or requirements*.txt files, or adding Python dependencies.
---

# effective-python

This skill guides creating, modifying, reviewing, optimizing, and upgrading Python code in a structured order: **version check → toolchain → idioms → functions → classes → typing → errors → concurrency → performance → security → testing → packaging**.

Knowledge is organized into 80 numbered items (`Item N`) so every review finding cites a specific item. Each item cross-references its counterpart in Brett Slatkin's *Effective Python, 3rd Edition* (Addison-Wesley 2024, 14 chapters / 125 items). Primary references are the official Python documentation (What's New, Library Reference, HOWTOs, devguide), typing.python.org, PyPA, pytest, PyPI, and Astral (`uv` / `ruff`). Baseline as of 2026-11-26: latest Python 3.15.2 (3.15.0 released 2026-10-09), Python 3.10 EOL on 2026-10-01, `uv` 0.13.10, `ruff` 0.17.6.

## Core Principles

1. **Check the Python version first.** Default behaviors changed in 3.14 and 3.15 (Linux `multiprocessing` defaults to `forkserver`, `tarfile` defaults to the `data` filter, UTF-8 is the default encoding in 3.15). Determine the target version from `requires-python`, `.python-version`, or lockfiles, and use only syntax and APIs supported by that version. Recommend upgrading EOL versions (3.10 and earlier) (Items 1, 2, 6).
2. **Readability first; speed only after measurement.** Follow PEP 8 and `ruff format`, choosing clear, straightforward code. Rewrite for performance only after profiling identifies the hotspot and before/after benchmarks confirm the win (Items 7, 56).
3. **Validate at boundaries; express intent with types.** Type hints are not checked at runtime. Validate external inputs (JSON, CLI arguments, environment variables, files, network payloads) once at the boundary, then pass structured types (such as dataclasses) internally. Annotate public functions and keep `Any` narrowly scoped (Items 34, 40).
4. **Choose secure defaults.** Never use `pickle`, `yaml.load`, or `eval` on untrusted data; pass argument lists to `subprocess`; set timeouts on network calls; confine archive extraction to a base directory; use `secrets` for tokens. Whenever an unsafe pattern looks necessary, look for a safe alternative first (Items 62–68).
5. **Respect existing conventions and scope.** Match the project's existing formatter, linter, type checker, and package manager (`pip` / `poetry` / `uv`). Report out-of-scope issues instead of silently rewriting them. For public APIs with external callers (imported functions/classes, arguments, return types, exceptions, sync/async contracts, persisted formats; for scripts: CLI flags, exit codes, output file names and formats), prefer backward-compatible fixes and flag breaking changes under "Needs Decision" with an impact list—unless a breaking fix is required for a runtime bug or Critical/High security issue (still list its impact).
6. **Back claims with automated checks.** Run `scripts/check_py.py`, `ruff check`, `ruff format --check`, the type checker, and `pytest` before finishing. Never claim an unexecuted check as verified.
7. **Load knowledge from `references/`.** This `SKILL.md` contains workflow and decision rules; read the relevant chapter file via `read_file` when needed.

## Safety Gate

| Action | Policy |
|---|---|
| Reading/writing files, `check_py.py`, `ruff`, type checkers, `pytest`, local-only benchmarks | Run autonomously. |
| Ephemeral check tools (`uvx ruff`, `uv run --with pytest`, `uvx pip-audit`) that do not modify project dependency declarations or lockfiles | Run autonomously (try `--offline` if there is no network; otherwise report as not run). |
| Adding/updating project dependencies (`uv add`, updating lockfiles, changing the environment via `pip install`), changing Python version | Allowed within the user's request when interactive. Verify package name spelling and existence before adding, and report results. |
| Running code that accesses external networks (scraping, live API calls, webhooks) | Mock or use a local server for verification; only hit live services when explicitly requested. |
| `uv publish` / `twine upload`, modifying CI or production configs, registering secrets | Only when explicitly instructed by the user. By default, present the steps and commands only. |

- When offline or when lockfiles must not be modified, present the required commands without executing them. If the user forbids external network access, restrict package resolution to `--offline` (cache only).
- In non-interactive contexts (such as subagents), do not execute rows 3–5 (dependency mutations, live external requests, publishing); report the commands to run and decision points instead. Autonomous checks and ephemeral inspection tools remain allowed. When new dependencies cannot be added, use the standard library or existing dependencies.

## Workflow

### Step 1: Assess Context
| Item | How to Check | Default When Unknown |
|---|---|---|
| Request type | New / Review / Refactor / Optimize / Upgrade | Infer from the user prompt |
| Python version | `requires-python`, `.python-version`, lockfile, CI config, `Dockerfile`, `python -VV` | New projects: 3.14 (floor `>=3.12`). Existing projects with no clues: treat local `python3` version as floor and pass it to `check_py.py --target-version` |
| Package manager | `uv.lock` / `poetry.lock` / `requirements*.txt` / `pylock.toml` | New projects: `uv` |
| Project kind | Application / Library (PyPI) / Standalone script | Infer from dependencies and layout |
| Conventions | `ruff`, `black`, `flake8`, `mypy`, `pyright`, test style | Match existing; for new projects use templates in `assets/pyproject/` |

Proceed with defaults for unknown items and state them under **Assumptions** at the top of the report.

### Step 2: Align Version and Toolchain
Read [references/versions-and-toolchain.md](references/versions-and-toolchain.md).
- Use only syntax and APIs valid for the target version (e.g., `type` statement is 3.12+, `except A, B:` is 3.14+, `lazy import` and `frozendict` are 3.15+). Confirm `requires-python` allows any newer syntax before using it.
- For version upgrades: check behavioral changes → surface deprecations with `-W error::DeprecationWarning` → run tests.
- For new projects, start from [assets/pyproject/app.toml](assets/pyproject/app.toml) (applications) or [assets/pyproject/library.toml](assets/pyproject/library.toml) (libraries).

Exit criterion: Target Python version, package manager, and lint/type-check/test commands are established.

### Step 3: Write, Fix, or Review
Use the **Routing Table** below to read the relevant `references/` files and apply or review against the items. For reviews, work through [references/review-checklist.md](references/review-checklist.md) from top to bottom, tagging each finding with `Item N` and severity (`Critical` / `High` / `Medium` / `Low`).
- When writing code, follow each item's `Do` pattern. When unsure, check the item's rationale and pick what fits the context.
- When fixing code, list every behavioral change (return values, raised exceptions, side effects, performance characteristics).
- Formatting modified files with the project's existing formatter config is fine. If unrelated formatting diffs would be large, keep formatting separate and report it.
- Any code handling external inputs, files, subprocesses, networking, or serialization must be checked against [references/security.md](references/security.md) even if the request is not a review.

### Step 4: Performance Optimization (Measure → Improve → Re-measure)
Read [references/performance.md](references/performance.md).
1. Prepare representative inputs and a correctness check (existing tests or output equivalence against the baseline).
2. Measure the baseline and profile to locate hotspots (`profiling.sampling` on 3.15+, `cProfile` on earlier versions).
3. Fix algorithms and data structures on the top hotspots first. Only apply micro-optimizations, parallelism, or native extensions when measurements prove they are needed.
4. Re-measure under identical conditions and report before/after numbers plus confirmed output equivalence. If measurement was not possible, state that explicitly.

### Step 5: Verify
Run checks with `run_command`:
```bash
python3 .agents/skills/effective-python/scripts/check_py.py <dir-or-file>   # supports --format json, --min-severity medium, --target-version 3.12
ruff check . && ruff format --check .     # or uvx ruff ...; use existing linter if configured, else select from assets/pyproject/app.toml
mypy . # or pyright (whichever the project uses)
pytest # or uv run pytest
```
- `check_py.py` is a stdlib `ast`-based heuristic (no data-flow analysis). Treat findings as candidates and evaluate in context; if a pattern is intentional, note why.
- Running `uv run` in a project without a lockfile will create `uv.lock`. To test without modifying the project, run in an ephemeral environment: `PYTHONPATH=src uv run --no-project --with pytest --with <dep> python -m pytest`.
- Verify syntax under the target Python (`python -m compileall -q <dir>`). If the target version is not installed locally, try `uv run --python 3.14 ...`; if unavailable, report as not run.
- Report any skipped checks (missing tool, offline) as **Not Run** with the reason.

### Step 6: Report
Include: assumptions (version, package manager, project kind), changes or findings (item number + severity), behavioral changes, items needing decision, executed checks and results (with before/after metrics for optimizations), and any checks not run. Follow the report template at the end of [references/review-checklist.md](references/review-checklist.md) (or [references/performance.md](references/performance.md) for optimization tasks).

## Routing Table

| Signals | Reference to Read | Key Items |
|---|---|---|
| Versions, EOL, 3.14/3.15 features, upgrades, choosing uv/ruff/type checker | [references/versions-and-toolchain.md](references/versions-and-toolchain.md) | 1–6 |
| Style, unpacking, walrus, `match`, strings, loops, dicts | [references/pythonic-idioms.md](references/pythonic-idioms.md) | 7–16 |
| Function signatures, default args, return values, decorators, comprehensions, generators | [references/functions-and-generators.md](references/functions-and-generators.md) | 17–25 |
| Class design, `dataclass`, `Protocol`, `property`, inheritance, metaclasses | [references/classes-and-data.md](references/classes-and-data.md) | 26–33 |
| Type hints, `Any`, generics, `TypedDict`, `type: ignore`, boundary validation | [references/typing.md](references/typing.md) | 34–40 |
| `try`/`except`, exception design, `with`, `assert`, `logging`, `datetime`, money | [references/errors-and-robustness.md](references/errors-and-robustness.md) | 41–48 |
| Threads, `asyncio`, processes, GIL, free-threading, concurrency limits | [references/concurrency.md](references/concurrency.md) | 49–55 |
| Slow code, high memory, slow startup, profiling, C extensions | [references/performance.md](references/performance.md) | 56–61 |
| `pickle`, `eval`, `subprocess`, HTTP, file paths, archives, RNG, passwords, SQL | [references/security.md](references/security.md) | 62–68 |
| `pytest`, mocking, HTTP stubs, test layout, debugging, memory leaks | [references/testing-and-debugging.md](references/testing-and-debugging.md) | 69–72 |
| `pyproject.toml`, adding deps, lockfiles, PEP 723 scripts, PyPI publishing, CI, docstrings, circular imports | [references/packaging-and-supply-chain.md](references/packaging-and-supply-chain.md) | 73–80 |
| General code review | [references/review-checklist.md](references/review-checklist.md) | All items |

## Item Index

- **Ch. 1 Versions & Toolchain**: 1 Check version & avoid EOL / 2 Verify behavioral changes first on upgrade / 3 Use `uv` (or match existing) / 4 Unify lint & format with `ruff` / 5 Run a type checker in CI / 6 Keep syntax within `requires-python`
- **Ch. 2 Idioms**: 7 Follow PEP 8 & extract helper functions / 8 Prefer unpacking over indexing / 9 Use walrus only to avoid duplication / 10 Use `match` for structural destructuring / 11 Convert `bytes`/`str` at boundaries & specify `encoding` / 12 Use f-strings for formatting, t-strings for safe assembly / 13 Use `enumerate`, `zip(strict=True)`, `itertools` / 14 Do not mutate while iterating; iterators are one-shot / 15 Handle missing keys with `get`, `defaultdict`, `Counter` / 16 Prefer classes over deeply nested containers
- **Ch. 3 Functions & Generators**: 17 Never use mutable default arguments / 18 Use keyword-only and positional-only parameters / 19 Raise exceptions instead of returning `None` / 20 Return result objects instead of 4+ tuple values / 21 Preserve metadata with `functools.wraps` / 22 Understand closures and `functools.partial` / 23 Prefer comprehensions over `map`/`filter`, max 2 clauses / 24 Stream large data with generators / 25 Do not mutate caller arguments unexpectedly
- **Ch. 4 Classes & Data**: 26 Use `dataclass` for data containers / 27 Functions for single hooks, `Protocol` for structural interfaces / 28 Prefer polymorphism or `singledispatch` over `isinstance` chains / 29 Plain attributes and `@property` over getters/setters / 30 Prefer public (`_internal`) over name-mangled `__private` / 31 Keep inheritance shallow; prefer composition / 32 Prefer `__init_subclass__` and class decorators over metaclasses / 33 Subclass `collections.abc` for custom containers
- **Ch. 5 Type Hints**: 34 Annotate public APIs; infer locals / 35 Abstract types for inputs, concrete types for outputs / 36 Minimize `Any`; use `object` for arbitrary values / 37 Use modern typing syntax / 38 Model dict shapes with `TypedDict` or `dataclass` / 39 Scope `type: ignore` with error codes and reasons / 40 Types do not validate at runtime—validate at boundaries
- **Ch. 6 Errors & Robustness**: 41 Keep `try` blocks narrow; use `else`/`finally` / 42 Avoid bare `except:` and silent swallowing / 43 Chain exceptions with `from` and define a root error / 44 Manage cleanup with `with` / 45 Reserve `assert` for internal invariants / 46 Never `return`/`break`/`continue` from `finally` / 47 Use `getLogger(__name__)` and lazy formatting / 48 Aware `datetime` for time, `Decimal` for money
- **Ch. 7 Concurrency**: 49 Classify I/O-bound vs. CPU-bound first / 50 Use thread pools and `Lock`/`Queue` for shared state / 51 Use `asyncio.TaskGroup` and `asyncio.timeout` / 52 Never block the event loop / 53 Keep task references and bound concurrency / 54 Use processes or sub-interpreters for CPU parallelism / 55 On free-threaded Python, verify dependencies and use locks
- **Ch. 8 Performance**: 56 Measure before optimizing / 57 Fix algorithms and data structures first / 58 Use `join` for strings, `bytearray`/`memoryview` for bytes / 59 Save memory with generators and `__slots__` / 60 Reduce startup time with lazy imports / 61 Native extensions and JIT only after measurement
- **Ch. 9 Security**: 62 Never `pickle` or `yaml.load` untrusted data / 63 Never use `eval`/`exec` / 64 Pass argument lists to `subprocess` / 65 Set timeouts and verify TLS certificates / 66 Confine paths and archive extraction to a base dir / 67 Use `secrets` and KDFs for tokens and passwords / 68 Parameterize SQL and keep secrets out of logs
- **Ch. 10 Testing**: 69 Use `pytest` and `src/` layout / 70 Favor integration tests; mock only at boundaries / 71 Use `pytest.approx` for floats; treat warnings as errors / 72 Debug with `breakpoint()` and `tracemalloc`
- **Ch. 11 Packaging & Collaboration**: 73 Define `build-system`, `requires-python`, and SPDX `license` in `pyproject.toml` / 74 Use `dependency-groups` for dev deps and PEP 723 for standalone scripts / 75 Use hashed lockfiles and cooldowns / 76 Verify package existence, maintenance, and audits before adding / 77 Publish via Trusted Publishing; pin Actions by SHA / 78 Define stable APIs with docstrings and `__all__` / 79 Eliminate circular imports / 80 Deprecate gradually with `warnings`

## What Not to Do

- Do not use newer syntax (`type` statement, `except A, B:`, `lazy import`) or removed APIs without verifying `requires-python`.
- Do not claim code is "faster" without measuring, or introduce unreadable micro-optimizations or parallelism without benchmark evidence.
- Do not use mutable default arguments, bare `except:`, or `except Exception: pass` to swallow errors.
- Do not pass untrusted input to `pickle`, `yaml.load`, `eval`/`exec`, or `shell=True`; do not omit timeouts on HTTP calls; do not silence TLS errors with `verify=False`.
- Do not silence type errors with blanket `Any` or bare `# type: ignore` (when unavoidable, scope narrowly with error code and reason).
- Do not add dependencies without verifying their exact names, or install bypassing lockfiles.
- Do not perform out-of-scope refactoring or public API changes without reporting them.
- Do not report `ruff`, type-check, or `pytest` checks as passed if they were not actually run.
- Do not publish to PyPI, alter CI/production configs, or send requests to live external services without explicit user instruction.
