# Chapter 8: Performance (Items 56–61)

Based on Chapters 11–12 (Performance; Data Structures & Algorithms) of *Effective Python, 3rd Edition*, plus the official Python FAQ and What's New.

## Contents
- Item 56: Measure before optimizing
- Item 57: Fix algorithms and data structures first
- Item 58: Use `join` for strings, `bytearray` and `memoryview` for bytes
- Item 59: Save memory with generators and `__slots__`
- Item 60: Reduce startup time with lazy imports
- Item 61: Native extensions and JIT only after measurement
- Appendix: Optimization Report Template

## Item 56: Measure Before Optimizing (Book Items 92, 93)
Workflow:
1. **Establish a correctness oracle**: existing tests, or saved output from the baseline implementation for diffing.
2. **Measure the baseline** on representative inputs:
   ```bash
   python -m timeit -s "from mymod import f, DATA" "f(DATA)"     # Micro-benchmark
   /usr/bin/time -v python script.py input.csv                  # End-to-end wall time & peak RSS
   ```
   Use `pyperf` when noise makes single runs unreliable.
3. **Profile** to locate hotspots:

   | Context | Tool |
   |---|---|
   | Python 3.15+ | `python -m profiling.sampling run script.py` (sampling, `--flamegraph`, etc.); `profiling.tracing` for deterministic counts |
   | Python 3.14 and earlier | `python -m cProfile -s cumulative script.py`, or `-o out.prof` → `pstats` / `snakeviz` |
   | Live process (≤3.14) | `py-spy` (`py-spy top --pid N`) |
   | Line-level CPU & memory | `Scalene` |
   | Memory allocations | `tracemalloc` (stdlib), `memray` (Linux/macOS) |

4. Fix only the top 1–3 hotspots and re-measure under identical conditions. Revert changes that do not measurably improve performance.
- If the baseline is too slow to finish on full-size inputs, measure at 1/100 and 1/10 scale across several sizes to demonstrate scaling behavior (e.g., 2× input → 4× time = $O(n^2)$), and capture baseline output once for comparison.
- When exact output equivalence is required, preserve floating-point summation order (reordering changes low-order bits) and compare outputs byte-for-byte (`cmp` / `diff`), including `round` and `str` formatting.
- Beyond a single fixture, cross-check old vs. new implementations on small random inputs (including duplicates, ties, and empty cases)—or write a differential property test with Hypothesis.
- Keep temporary baseline copies and test fixtures outside the workspace (in a temp directory) and note any remaining artifacts in the report.
- Never optimize on intuition; the real hotspot is rarely where you guess.
- Sources: https://docs.python.org/3/faq/programming.html#performance, https://docs.python.org/3/whatsnew/3.15.html

## Item 57: Fix Algorithms and Data Structures First (Book Items 100–104)

| Symptom | Typical Cause | Fix |
|---|---|---|
| `x in some_list` inside a loop | $O(n)$ membership check → $O(n^2)$ overall | Convert to `set` or `dict` before the loop |
| Repeated `sorted()` / `max()` in a loop | Recomputing every iteration | Compute once outside the loop or maintain a `heapq` |
| `list.pop(0)` / `insert(0, x)` | $O(n)$ head operations | Use `collections.deque` |
| Linear search on sorted sequence | $O(n)$ scan | Use `bisect` |
| Top-$k$ items | Sorting the entire sequence | `heapq.nlargest(k, xs, key=...)` |
| Repeated pure function calls with same args | Redundant computation | `functools.cache` / `lru_cache(maxsize=...)` |
| Manual grouping/counting | Verbose slow loops | `defaultdict`, `Counter`, `itertools.groupby` (pre-sorted) |
| Per-item DB / API calls (N+1) | Network round-trips | Batch queries / bulk inserts |

- Sort using `key=` (or `functools.cmp_to_key` if a comparator is required). Remember `list.sort()` mutates in place while `sorted()` returns a new list (Book Item 101).
- Built-ins and stdlib helpers (`sum`, `max`, `str.join`, `collections`) run in C and usually beat equivalent Python loops.

## Item 58: Use `join` for Strings, `bytearray` and `memoryview` for Bytes (Book Item 99)
```python
# Don't: += in a loop can degrade to quadratic time
out = ""
for row in rows:
    out += format_row(row) + "\n"

# Do
out = "\n".join(format_row(row) for row in rows)
```
- For large outputs, stream directly to a file (`f.write` / `f.writelines`) to avoid buffering everything in memory.
- Assemble binary buffers with `bytearray` (`+=`), and slice without copying using `memoryview`.

## Item 59: Save Memory with Generators and `__slots__` (Book Items 43, 44)
- Stream records with generators instead of materializing full lists (Item 24); process CSV / JSON Lines line by line.
- For classes instantiated in large numbers, use `__slots__` (`@dataclass(slots=True)`) to eliminate per-instance `__dict__`. Caveats: no arbitrary dynamic attributes, weakrefs require `__weakref__`, and multiple inheritance has slot layout constraints.
- Use `array.array` or NumPy for large numeric arrays.
- Track memory leaks by comparing `tracemalloc` snapshots (Item 72).

## Item 60: Reduce Startup Time with Lazy Imports (Book Items 97, 98)
- Measure import costs with `python -X importtime -c "import mypkg" 2> import.log`.
- Python 3.15+: `lazy import heavy_module` / `lazy from pkg import thing` (module top-level only); loaded on first use.
- Python 3.14 and earlier: import heavy modules inside the functions or CLI subcommands that use them.
- Lazy imports defer import-time errors until execution—ensure tests exercise those code paths.
- In read-only containers where `__pycache__` cannot be written at runtime, pre-compile bytecode during the image build with `python -m compileall`.

## Item 61: Native Extensions and JIT Only After Measurement (Book Items 94–96)
Consider native code only after algorithmic fixes are exhausted and the hotspot is small and well-isolated:

| Option | Best Fit |
|---|---|
| NumPy / Polars vectorization | Element-wise array or tabular operations |
| `ctypes` / `cffi` | Calling an existing C shared library |
| Cython / `mypyc` | Incrementally compiling existing Python modules |
| Rust (`PyO3` + `maturin`) / C API | Greenfield native hotspots when you can maintain builds and wheel distribution |

- Python 3.14's experimental JIT (`PYTHON_JIT=1`) yields roughly −10% to +20% depending on workload, with improvements in 3.15 but still wide variance. Do not rewrite code for the JIT; always measure. (Note: JIT is unavailable on 3.14 free-threaded builds.)
- Parallelism (Items 54, 55) is also an optimization—optimize the single-threaded algorithm first.

## Appendix: Optimization Report Template
Include the Step 6 items from `SKILL.md` (assumptions, behavioral changes, needs decision, checks not run). For pure optimization requests, severity ratings are unnecessary; cite item numbers next to each change.

```markdown
## Assumptions
- Python 3.x / Input: <size, record count> / Measurement method: <timeit / time -v / profiler>

## Benchmark Results
| Version | Wall Time | Peak Memory |
|---|---|---|
| Before | 12.4 s | 1.9 GB |
| After | 0.8 s | 85 MB |

## Top Hotspots and Changes
1. `dedupe()` list membership check O(n^2) -> `set` (Item 57)

## Correctness Verification
- Byte-identical diff against baseline output / pytest: 12 passed

## Tried Without Gain / Not Run
- ...
```
