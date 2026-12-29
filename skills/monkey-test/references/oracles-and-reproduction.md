# Oracles, Reproduction, and Shrinking

## Oracles (Failure Criteria)
| Type | Crash | Hang | Error | Example Invariants |
|---|---|---|---|---|
| Web | `page.on('crash')`, `pageerror` (uncaught exception) | Action timeout | `console` type=error, HTTP status ≥ 500, `requestfailed` (same origin) | Required UI elements stay present, totals never go negative |
| Android | `// CRASH:`, `FATAL EXCEPTION`, tombstone | `// NOT RESPONDING`, `ANR in` | logcat `E` level, `OutOfMemoryError` | — |
| API | Connection drop | Timeout | 5xx, schema or status-code mismatch | Created resource can be fetched back |
| CLI | Signal termination (`returncode < 0` or `128+N`), `Segmentation fault`, `panic`, `Traceback`, `AddressSanitizer` | Timeout | Unexpected exit code | Valid output format (e.g., parseable JSON) |
| Function | Unexpected exception | Timeout | — | Round-trip (`decode(encode(x)) == x`), idempotence, sortedness, length preservation |
| Desktop | Process exit/disappearance | Unresponsive window, pinned CPU | Error dialog, stderr | — |

- Documented, expected errors (e.g., HTTP 400 on invalid input, printing `usage:` and exiting with code 2) are **not** failures. Define the boundary from the target's specification and record it in the plan.
- Known noise (third-party script errors, `favicon.ico` 404s, etc.) may be excluded with an allowlist — always document exclusions in the report.

## Deduplication by Signature
`exception type + normalized message (numbers, addresses, IDs replaced with <N>/<ADDR>) + top 3 stack frames`.
Group failures sharing a signature into a single entry, recording total occurrences and the step where it first appeared.

## Reproducibility
- **Seed**: Always generate if unspecified, and always print and record it.
- **Action log**: JSON Lines (`step`, `action`, `target`, `value`, `t`). Replaying an action log is more resilient to environment drift than re-running from a seed alone.
- **Reset initial state**: Clear app data (`adb shell pm clear`), reset DB, fix viewport/locale/timezone, and stub clock or network where needed.
- **Reproduction rate**: Re-run 3–5 times under identical conditions and record the rate (e.g., `3/3`). If it fails to reproduce reliably, note suspected timing or external-state sensitivity in the report.

## Shrinking (`ddmin`)
Minimize a failing action sequence `C` while preserving the failure (Zeller & Hildebrandt, 2002):

```text
ddmin(C, n=2):
  Partition C into n subsets Δ1..Δn
  If some Δi alone fails       -> ddmin(Δi, 2)
  If some complement C−Δi fails -> ddmin(C−Δi, max(n−1, 2))
  If n < |C|                   -> ddmin(C, min(2n, |C|))
  Otherwise                    -> return C (1-minimal)
```

- First truncate everything after the failing step (cheap and high-impact).
- Each replay requires resetting to the initial state. Cap the shrinking trial budget based on reset cost (worst-case O(n²)).
- After reducing the number of actions, simplify values (shorten long strings, shrink large numbers).
- Require that shrunk sequences reproduce **the same failure signature** (prevents drifting onto a different bug).
- Property-based testing libraries (Hypothesis, fast-check) and Schemathesis have built-in shrinking — rely on them.

## Turning Findings into Regression Tests
Translate the minimal reproduction steps into a deterministic test in the project's test framework.
For PBT counterexamples, preserve them with `@example(...)` (Hypothesis) or fixed-input unit tests.
