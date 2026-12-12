# API, CLI, and Function Monkey Testing

## Web API: Schemathesis (When OpenAPI / GraphQL Schema Exists)
```bash
pip install schemathesis   # or uvx schemathesis / docker run schemathesis/schemathesis
st run ./openapi.yaml --url http://127.0.0.1:8080 \
  --seed 42 --max-examples 50 \
  --checks not_a_server_error,status_code_conformance,response_schema_conformance \
  --exclude-method DELETE \
  --report junit --report-dir monkey-runs/api-seed42
# Auth:   -H "Authorization: Bearer $TOKEN"  /  --auth user:pass
# Scope:  --include-path-regex "/api/v1/.*"  --include-tag users
# Phases: --phases examples,coverage,fuzzing,stateful
```
- On failure, Schemathesis prints a `curl` command under "Reproduce with:". Saved failures can be replayed with `st replay`.
- Default checks and CLI flag names vary across versions — check `st run --help` first.
- If no schema exists, list the endpoints and write a short Python script using `requests` or `httpx` following the same strategy as `scripts/cli_monkey.py` (random JSON bodies, boundary values, mismatched types). Oracles: 5xx responses, timeouts, and malformed JSON responses.

## CLI: `scripts/cli_monkey.py`
Repeatedly executes a CLI command with random arguments and stdin to detect crashes, hangs, and unexpected exit codes. Supports fixed seeds, execution in a temporary directory, signature-based deduplication, and `ddmin` shrinking.

```bash
python3 cli_monkey.py --config monkey.json --seed 42 --runs 500 --out monkey-runs/cli-seed42
python3 cli_monkey.py --config monkey.json --replay monkey-runs/cli-seed42/failures.json   # re-verify
```

Configuration (`monkey.json`):
```json
{
  "command": ["python3", "/abs/path/to/tool.py"],
  "flags": {
    "--count": "int",
    "--name": "str",
    "--mode": ["fast", "slow", "auto"],
    "--verbose": "bool",
    "--ratio": "float"
  },
  "positional": ["str", "path?"],
  "stdin": "text",
  "ok_exit_codes": [0, 1, 2],
  "error_patterns": ["Traceback", "panic:", "Segmentation fault", "AddressSanitizer"],
  "ignore_patterns": [],
  "timeout": 5,
  "env": {}
}
```
- Types: `int` / `float` / `str` / `bool` (valueless flag) / `path` (generated file inside the temp workdir) / list of values (enum). A trailing `?` marks an optional positional argument. Generators mix boundary values, invalid values, and mismatched types.
- `stdin`: `none` / `text` (random string) / `bytes` (random bytes) / `json` (random JSON, occasionally corrupted) / `lines`. Passing a list (e.g., `["lines", "bytes"]`) picks one mode per run.
- `env`: additional environment variables. **Fixing locale/encoding can hide or introduce decoding bugs** (e.g., Python with `LANG=C.UTF-8` enables UTF-8 mode and silently passes invalid bytes via `surrogateescape`). Run with the user's default environment first, then run a second pass with a different locale if relevant.
- `ok_exit_codes`: exit codes considered non-failures. Include `1` or `2` if invalid input is expected to exit with those codes.
- Signature format: `kind | exception_type | top_user_frame (filename:function)`. Differences in error message details (e.g., byte values) do not split buckets; details are stored in `message` and `stderr_tail`.
- `failures.json` schema: `{ "seed": N, "failures": [ { signature, kind, message, count, first_run, original, minimal, reproduce_rate, ... } ] }`.
- Failure detection: signal termination, timeout, exit code outside `ok_exit_codes`, or any `error_patterns` match in stdout/stderr.
- Shrinking: minimizes argument groups via `ddmin`, then shrinks stdin by lines and bytes while preserving the exact same failure signature.
- Outputs: `runs.jsonl`, `failures.json` (per-signature with minimal repro command and reproduction rate), `summary.json`, and `work/` (generated input files for `path` args — keep this directory so repro commands remain valid). Exit codes: `0` = no failures, `1` = failures found, `2` = config error. With `--replay`: `1` = at least one failure still reproduces, `0` = none reproduce (useful to verify fixes).
- NUL bytes are stripped from argv values (OS limitation), though stdin can still contain them.
- Omit destructive flags (`--output`, `--force`, etc.) from the config, or map them to `path` so they stay inside the temporary workdir.

For binary formats or larger sample files, mutate samples with `radamsa`:
```bash
radamsa -s 42 -n 200 -o "$OUT/case-%n.bin" samples/*
for f in "$OUT"/case-*.bin; do timeout 5 ./tool "$f" >/dev/null 2>"$f.err"; rc=$?; [ $rc -ge 124 ] && echo "$rc $f"; done
```
When coverage-guided fuzzing is needed, recommend AFL++, libFuzzer, `cargo-fuzz`, `go test -fuzz`, or Atheris (full setup is outside the scope of this skill).

## Functions: Property-Based Testing (PBT)
When domain-specific properties are not obvious, start with universal properties:
1. Never raises exceptions outside the documented contract
2. Never times out
3. Output conforms to the expected type/schema
4. Round-trip identity (`decode(encode(x)) == x`, `parse(format(x)) == x`)
5. Idempotence (`f(f(x)) == f(x)`), invariants (preserved length, sum, or element set), or agreement with a reference implementation (oracle)

### Python: Hypothesis
```python
# test_monkey_<target>.py
from hypothesis import given, settings, strategies as st, HealthCheck
from mymodule import parse

@settings(max_examples=500, deadline=1000, suppress_health_check=[HealthCheck.too_slow])
@given(st.text())
def test_parse_never_crashes(s):
    try:
        parse(s)
    except ValueError:      # allow documented validation exceptions
        pass
```
- Run: `pytest test_monkey_x.py --hypothesis-seed=42 -q` (in CI, use `@settings(derandomize=True)`).
- Failures are automatically shrunk and printed as `Falsifying example:`. Use `--hypothesis-show-statistics` to inspect input distribution.
- For stateful targets, use `hypothesis.stateful.RuleBasedStateMachine` to generate random action sequences.

### JS / TS: fast-check
```ts
import fc from 'fast-check';
test('parse never throws unexpected errors', () => {
  fc.assert(fc.property(fc.string(), (s) => {
    try { parse(s); } catch (e) { if (!(e instanceof SyntaxError)) throw e; }
  }), { seed: 42, numRuns: 500 });
});
```
- Failures print `{ seed, path, endOnFailure: true }` and the counterexample; pass that options object as the second argument to `fc.assert` to reproduce.
- For stateful targets, use `fc.commands` and `fc.modelRun`.

### Other Languages
Use `jqwik` (Java), `proptest` (Rust), `testing/quick` / `rapid` / `go test -fuzz` (Go), `FsCheck` (.NET), `QuickCheck` (Haskell), or `rantly` / `prop_check` (Ruby). Prefer what the project already uses; ask the user before introducing a new dependency.
