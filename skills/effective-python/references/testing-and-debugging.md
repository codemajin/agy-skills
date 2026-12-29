# Chapter 10: Testing and Debugging (Items 69–72)

Based on Chapter 13 (Testing and Debugging) of *Effective Python, 3rd Edition* and pytest's official "Good Integration Practices".

## Item 69: Use `pytest` and `src/` Layout (Book Items 108, 110)
```text
pyproject.toml
src/mypkg/__init__.py
src/mypkg/core.py
tests/test_core.py
tests/conftest.py
```
```toml
[dependency-groups]
dev = ["pytest>=9", "pytest-cov"]

[tool.pytest.ini_options]
addopts = ["--import-mode=importlib", "-ra", "--strict-markers"]
testpaths = ["tests"]
filterwarnings = ["error"]          # Treat warnings as errors (Item 71); ignore specific exceptions as needed
```
- The `src/` layout ensures tests import the installed package rather than accidentally importing unbuilt files from the repository root. `--import-mode=importlib` is recommended for new projects.
- Existing `unittest.TestCase` suites run directly under `pytest`; do not rewrite them unless asked.
- Share setup/teardown via fixtures (`yield` fixtures) and built-ins (`tmp_path`, `monkeypatch`, `caplog`, `capsys`). Keep tests isolated with no shared mutable state (Book Item 110).
- Use `@pytest.mark.parametrize` for input matrices and `with pytest.raises(ValueError, match="..."):` for expected errors.
- Run via `uv run pytest` or `python -m pytest`.
- Source: https://docs.pytest.org/en/stable/explanation/goodpractices.html

## Item 70: Favor Integration Tests; Mock Only at Boundaries (Book Items 109, 111, 112)
- Mocking every internal helper makes tests brittle against refactoring while letting real integration bugs slip through. Prefer real collaborators where cheap (temp directories, in-memory SQLite, local test servers).
- Mock only slow, flaky, costly, or side-effecting boundaries (external APIs, email, clocks, randomness).
- Inject boundaries via parameters or `Protocol`s so tests can pass simple fakes without heavy mocking frameworks (Item 27):
```python
def test_expired() -> None:
    clock = FixedClock(datetime(2026, 1, 1, tzinfo=UTC))
    assert is_expired(token, clock)
```
- When using `unittest.mock.patch`, patch where the name is *looked up* (`patch("mypkg.service.httpx.get")`) and pass `autospec=True` so typos in mocked attributes fail immediately.
- Intercept HTTP calls with `respx` (`httpx`), `responses` (`requests`), or a local test server—never send traffic to live external services in tests.
- Use Hypothesis property-based testing to verify invariants across generated inputs.

## Item 71: Use `pytest.approx` for Floats; Treat Warnings as Errors (Book Items 113, 123)
- Compare floats with `assert result == pytest.approx(0.3)` or `math.isclose`.
- Turn `DeprecationWarning` into test failures (`filterwarnings = ["error"]` or `-W error::DeprecationWarning`) to catch deprecated APIs before upgrading Python or dependencies (Items 2, 80).

## Item 72: Debug with `breakpoint()` and `tracemalloc` (Book Items 114, 115)
- Drop into `pdb` with `breakpoint()` (disable with `PYTHONBREAKPOINT=0`). Run `python -m pdb -c continue script.py` to break on unhandled exceptions. On Python 3.14+, attach to a running process with `python -m pdb -p PID`.
- On Python 3.14+, inspect running async tasks with `python -m asyncio pstree PID`.
- Investigate memory growth with `tracemalloc`:
```python
tracemalloc.start()
before = tracemalloc.take_snapshot()
run_workload()
after = tracemalloc.take_snapshot()
for stat in after.compare_to(before, "lineno")[:10]:
    print(stat)
```
- Run with `-X dev` (development mode) to enable extra warnings, `asyncio` debug checks, and memory-misuse detection.
- Sources: https://docs.python.org/3/library/pdb.html, https://docs.python.org/3/library/tracemalloc.html, https://docs.python.org/3/whatsnew/3.14.html
