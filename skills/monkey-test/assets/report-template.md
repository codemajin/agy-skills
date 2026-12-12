# Monkey Test Report

- Date: YYYY-MM-DD HH:MM
- Target: <app name / URL / command / package name> (Type: Web UI / Android / iOS / API / CLI / Function / Desktop)
- Environment: <localhost / staging / emulator name / Xvfb / OS & version>
- Tool: <web_monkey.mjs / adb shell monkey / Schemathesis / cli_monkey.py / Hypothesis ...>
- Seed(s): <seed> (list all if multiple seeds were run)
- Budget vs Actual: <planned N actions / M min> -> <executed N actions / M min>
- Evidence: `monkey-runs/<session>/`

## Summary
<1–3 lines. Example: "Found 2 distinct issues (1 crash, 1 HTTP 5xx). Minimal reproduction steps confirmed for both."
If 0 issues were found, write: "No failures detected within the tested scope (action types, count, and seed). This is not a guarantee of defect-free quality.">

## Configuration
| Item | Value |
|---|---|
| Action types & weights | click 45% / type 22% / ... |
| Oracles | uncaught exceptions, console.error, 5xx, crash, hang (5s) ... |
| Excluded as harmless | <patterns and rationale; "None" if none> |
| Excluded actions (denylist) | logout, delete, external domains ... |

## Issues Found (Ordered by Severity)

### 1. <Short title: e.g., "Uncaught TypeError when submitting a negative quantity">
- Severity: High / Medium / Low (rationale: e.g., crash / data corruption / unrecoverable -> High; error message only -> Low)
- Type / Signature: `pageerror|TypeError: ...`
- Occurrences: N times (first seen at step S)
- Reproduction rate: 3/3 (same seed and initial state)
- Minimal reproduction steps (shrunk: 120 actions -> 3 actions):
  1. Open `<URL>`
  2. Enter `-1` in "Quantity"
  3. Click "Submit"
- Repro command: `node web_monkey.mjs --url ... --replay monkey-runs/<session>/seed<seed>/minimal-1.jsonl`
- Evidence: `failure-step57.png`, `failures.json`
- Suspected root cause: <file:line and explanation; "Unknown" if source is unavailable>
- Proposed regression test: <brief description of a deterministic test>

## Coverage Notes
<Number of screens/URLs/Activities/endpoints reached; unreachable areas (e.g., behind login) and why>

## Next Actions
- [ ] Convert Issue 1 into a deterministic regression test
- [ ] Re-run with additional seeds / longer budget (e.g., 10,000 actions)
- [ ] <Address unreachable areas (e.g., start from an authenticated session)>
