# Chapter 7: Concurrency (Items 49–55)

Based on Chapter 9 (Concurrency and Parallelism) of *Effective Python, 3rd Edition*, plus official Python documentation for `asyncio`, `concurrent.futures`, and free-threading.

## Contents
- Item 49: Classify I/O-bound vs. CPU-bound first
- Item 50: Use thread pools and protect shared state with `Lock` or `Queue`
- Item 51: Use `asyncio.TaskGroup` and `asyncio.timeout`
- Item 52: Never block the event loop
- Item 53: Keep task references and bound concurrency
- Item 54: Use processes or sub-interpreters for CPU parallelism
- Item 55: On free-threaded Python, verify dependencies and use locks

## Item 49: Classify I/O-Bound vs. CPU-Bound First (Book Items 68, 71, 79)

| Workload | First Choice | Notes |
|---|---|---|
| Sequential is already fast enough | Stay sequential | Concurrency adds complexity and bugs; parallelize only when measurements justify it |
| I/O-bound, existing synchronous codebase | `ThreadPoolExecutor` | Works directly with sync libraries (`requests`, etc.) |
| I/O-bound, high concurrency, greenfield | `asyncio` (+ `httpx` / `aiohttp` / `asyncpg`) | Requires async-native libraries |
| CPU-bound, pure Python | `ProcessPoolExecutor`, `InterpreterPoolExecutor` (3.14+), or free-threaded Python | See Items 54, 55 |
| CPU-bound, numerical | NumPy vectorization or native extensions | Most release the GIL |

- On standard (GIL-enabled) CPython, threads do not execute Python bytecode in parallel across CPU cores.
- For launching external programs, use `subprocess.run` (Item 64).

## Item 50: Use Thread Pools and Protect Shared State with `Lock` or `Queue` (Book Items 69, 70, 72–74)
```python
with ThreadPoolExecutor(max_workers=8) as pool:
    futures = {pool.submit(fetch, url): url for url in urls}
    for fut in as_completed(futures):
        url = futures[fut]
        try:
            results[url] = fut.result()
        except httpx.HTTPError as exc:
            logger.warning("fetch failed: %s: %s", url, exc)
```
- Do not spawn an unbounded `Thread` per request; cap concurrency with a pool. Default `max_workers` is `min(32, (os.process_cpu_count() or 1) + 4)` (3.13+).
- Guard state mutated by multiple threads with `threading.Lock`, or pass messages via `queue.Queue`. Even with the GIL, `counter += 1` is not atomic.
- Waiting on a future submitted to the same pool from inside a worker can deadlock. Long-lived background tasks do not belong in a thread pool.
- Source: https://docs.python.org/3/library/concurrent.futures.html

## Item 51: Use `asyncio.TaskGroup` and `asyncio.timeout` (Book Items 75–77, 3.11+)
```python
async def fetch_all(urls: Sequence[str]) -> dict[str, bytes]:
    results: dict[str, bytes] = {}
    sem = asyncio.Semaphore(10)
    async with httpx.AsyncClient(timeout=10.0) as client:

        async def one(url: str) -> None:
            async with sem:
                async with asyncio.timeout(30):
                    resp = await client.get(url)
                    resp.raise_for_status()
                    results[url] = resp.content

        async with asyncio.TaskGroup() as tg:
            for url in urls:
                tg.create_task(one(url))
    return results


asyncio.run(main())
```
- `TaskGroup` waits for all tasks and, if one fails, cancels the remaining tasks and raises an `ExceptionGroup`. To tolerate per-task failures, catch and record exceptions inside each task, or use `asyncio.gather(..., return_exceptions=True)`.
- Catch `TimeoutError` from `asyncio.timeout()` *outside* the `async with` block. Also configure timeouts on the HTTP client itself (Item 65).
- Enter async code via `asyncio.run()`. Do not use `get_event_loop()` or event-loop policy APIs (deprecated in 3.14).
- Debug with `PYTHONASYNCIODEBUG=1` or `-X dev` (flags callbacks >100 ms and unawaited coroutines). On 3.14+, inspect live task trees with `python -m asyncio pstree PID`.
- Sources: https://docs.python.org/3/library/asyncio-task.html, https://docs.python.org/3/library/asyncio-dev.html

## Item 52: Never Block the Event Loop (Book Item 78)

| Blocking Call | Non-Blocking Replacement |
|---|---|
| `time.sleep(n)` | `await asyncio.sleep(n)` |
| `requests.get(...)` | `httpx.AsyncClient` / `aiohttp`, or `await asyncio.to_thread(requests.get, url, timeout=10)` |
| Sync DB drivers, heavy file I/O | Async drivers or `asyncio.to_thread` |
| Heavy CPU work | `loop.run_in_executor(process_pool, fn, ...)` |
| `subprocess.run` | `asyncio.create_subprocess_exec` |

- Choosing between an async client and `to_thread`: if you can add a dependency or handle high throughput / long-running traffic, use an async client (`httpx.AsyncClient` with built-in connection pooling and timeouts); if you must stay with existing sync code or cannot add dependencies, wrap with `asyncio.to_thread`.
- `asyncio.to_thread` uses the default thread pool (`min(32, cpu_count + 4)`), so raising a `Semaphore` above that limit does not increase parallelism unless you configure `loop.set_default_executor(ThreadPoolExecutor(max_workers=N))`.
- Canceling an `asyncio.timeout()` around `to_thread` does **not** interrupt the underlying OS thread—always set a timeout on the sync library too (`requests` `timeout=`). Because `requests`'s read timeout is per-chunk rather than total elapsed time, enforce an overall deadline separately (Item 65). Perform retry backoffs with `await asyncio.sleep()` on the async side rather than sleeping inside a worker thread.
- Almost all `asyncio` objects are **not** thread-safe; interact from other threads only via `loop.call_soon_threadsafe` or `asyncio.run_coroutine_threadsafe`.
- Ruff's `ASYNC` rules detect blocking calls inside `async def`.

## Item 53: Keep Task References and Bound Concurrency
- The event loop holds only weak references to tasks. Discarding the return value of `asyncio.create_task(x())` allows the task to be garbage-collected mid-execution. Prefer `TaskGroup`, or keep strong references in a set:
```python
background: set[asyncio.Task[None]] = set()
task = asyncio.create_task(send_metrics())
background.add(task)
task.add_done_callback(background.discard)
```
- Spawning thousands of tasks simultaneously explodes socket counts, memory, and upstream load—bound concurrency with `asyncio.Semaphore` or a fixed-worker `asyncio.Queue`.
- Forgetting `await` on a coroutine emits a `RuntimeWarning` ("coroutine ... was never awaited") and executes nothing.

## Item 54: Use Processes or Sub-Interpreters for CPU Parallelism (Book Item 79)
- `ProcessPoolExecutor`: functions, arguments, and return values must be picklable (no lambdas or local functions), and startup must live under `if __name__ == "__main__":`. Starting in 3.14, Linux defaults to `forkserver`, so parent globals are not inherited by workers.
- Passing large objects on every call makes pickling overhead dominate; batch work with `map(..., chunksize=...)` or share data via files / `multiprocessing.shared_memory`.
- `InterpreterPoolExecutor` (3.14+): each worker runs an isolated sub-interpreter with its own GIL—lighter than processes. Mutable objects are not shared and arguments are still pickled; watch for startup cost, memory, and extension-module compatibility.
- Sources: https://docs.python.org/3/library/concurrent.futures.html, https://docs.python.org/3/whatsnew/3.14.html

## Item 55: On Free-Threaded Python, Verify Dependencies and Use Locks
- Officially supported in Python 3.14, though still a separate build (e.g., `python3.14t`). Detect with `sysconfig.get_config_var("Py_GIL_DISABLED")` and check runtime GIL status with `sys._is_gil_enabled()`.
- Importing a C extension that has not opted into free-threading re-enables the GIL at runtime (with a warning)—verify all dependencies first.
- Although `dict`, `list`, and `set` have internal locks, do not rely on them for application invariants—protect shared state with `threading.Lock`, and never share a single iterator across threads.
- Single-threaded performance drops slightly (~1–8% depending on workload) and memory usage tends to rise; benchmark parallel gains before adopting.
- Source: https://docs.python.org/3/howto/free-threading-python.html
