---
name: monkey-test
description: >
  End-to-end monkey testing (flooding a target with random or semi-random actions and inputs to uncover
  crashes, hangs, unhandled exceptions, HTTP 5xx errors, and invariant violations), from planning and script
  generation through execution, reproduction/shrinking, and bug reporting. Covers Web UI (Playwright /
  gremlins.js), Android & iOS (adb shell monkey / XCUITest), Web APIs (Schemathesis), CLIs & functions
  (random args/stdin, Hypothesis / fast-check, radamsa), and desktop GUIs (Xvfb + xdotool / pyautogui /
  pywinauto). Use when asked for monkey testing, random testing, fuzzing, stress/stability testing, gremlins,
  adb monkey, or property-based tests, or proactively for pre-release durability checks. Enforces seeded
  reproducibility and safety checks against production and physical devices. Chaos engineering and
  coverage-guided native fuzzers (AFL++/libFuzzer) are out of scope.
---

# monkey-test

A skill for **uncovering failure modes by feeding a large volume of random actions and inputs** to a target. Instead of writing expected outputs for each individual input, it uses general-purpose failure criteria (**oracles**): no crashes, no hangs, no unhandled exceptions or 5xx responses, and no invariant violations.

## Core Principles

1. **Verify safety first.** The value of a monkey test lies in unpredictability, so constrain the scope and environment beforehand. **Refuse by default to run against third-party websites or APIs** (major e-commerce sites, social networks, third-party SaaS), explain why (effectively DoS and a Terms-of-Service violation), and offer alternatives (run against the user's own local/staging environment, provide written testing authorization with scope/rate limits such as a bug bounty policy, or provide a test plan only). Even for the user's own environment, confirm before running if there is any chance it points to production, a physical device, or real user data.
2. **Unreproducible failures have low value.** Fix and record the random seed for every run, and save the action log. Never use unseeded `Math.random()` or unseeded `random`.
3. **Define oracles up front.** State clearly in the plan what counts as a failure. If known harmless errors are excluded, document what was excluded in the report.
4. **Default to a smart monkey.** Enumerating interactive elements and choosing among them with weighted randomness reaches deeper screens and makes it easier to exclude dangerous actions than purely random screen coordinates (dumb monkey). Use dumb mode only as a supplement.
5. **Prefer existing tools.** If the project already uses gremlins.js, Hypothesis, fast-check, or Schemathesis, use them. Otherwise use the bundled scripts or the templates in `references/`.
6. **Shrink failures and turn them into regression tests.** Long action sequences obscure root causes. Minimize to the smallest reproducing sequence and propose saving it as a deterministic regression test.

## Workflow

### Step 1: Identify the Target and Type

| Target Clues | Type | Reference to Read | First-Choice Tool |
|---|---|---|---|
| URL, HTML/JS frontend, Electron | Web UI | [references/web-ui.md](references/web-ui.md) | [scripts/web_monkey.mjs](scripts/web_monkey.mjs) (Playwright), gremlins.js |
| APK, `AndroidManifest.xml`, package name, Xcode project | Mobile | [references/android-mobile.md](references/android-mobile.md) | `adb shell monkey` + [scripts/parse_android_monkey.py](scripts/parse_android_monkey.py) |
| OpenAPI/GraphQL schema, HTTP server | Web API | [references/api-cli-function.md](references/api-cli-function.md) | Schemathesis |
| Command-line tool, program reading stdin | CLI | [references/api-cli-function.md](references/api-cli-function.md) | [scripts/cli_monkey.py](scripts/cli_monkey.py), radamsa |
| Function, class, parser | Function | [references/api-cli-function.md](references/api-cli-function.md) | Hypothesis (Python), fast-check (JS/TS), etc. |
| Native desktop application | Desktop | [references/desktop-gui.md](references/desktop-gui.md) | Xvfb + xdotool, pyautogui, pywinauto |

If multiple types apply (e.g., a Web UI and its backing API), start with the one closest to the user's interest and propose the other under "Next Actions" in the report.

Check whether the required tools are installed (`which adb node python3 Xvfb xdotool`, `package.json`, `requirements.txt`, `npx playwright --version`, etc.). If anything is missing, show the install command and ask the user before installing. Avoid polluting global environments — use a temporary directory, venv, or project `devDependencies`.

### Step 2: Safety Check

Apply the checklist in [references/safety.md](references/safety.md). At minimum, confirm:

- **Target environment**: localhost / staging / emulator / virtual display — not production.
- **Ownership and permission**: owned by the user or explicitly authorized for testing.
- **Forbidden actions**: deletion, purchases/payments, sending email/SMS, logout, navigating to external domains, system keys. Also decide whether **irreversible submit actions** ("Place Order", "Submit", "Confirm", "Apply") may be clicked: if connected to a real backend, add them to the denylist by default (`web_monkey.mjs --deny "order|submit|confirm|apply"`); if there is no backend or only test data, allow them (rapid-click and double-submit bugs are frequently caught here).
- **Resource limits**: action/run budget, wall-clock timeout, per-action timeout.
- **Cleanup**: generated data and spawned processes (servers, Xvfb, emulators).

For obviously safe local targets (`localhost`, `file://`, emulators), you may proceed without extra confirmation.

### Step 3: Present the Test Plan

Before running, present a concise table or bullet list (no long prose):

- Target and environment
- Action types and weights (e.g., click 50% / input 25% / key 10% / scroll 10% / back 5%)
- Seed (generate and display one if the user did not specify)
- Budget: start with smoke scale (see guidelines in [references/safety.md](references/safety.md))
- Oracles: what counts as a failure and what is excluded as harmless. Beyond crashes/exceptions, include **invariants** readable from the UI or output (e.g., totals are finite numbers ≥ 0, counts never go negative) via `web_monkey.mjs --invariant`
- Exclusions (denylist)
- Evidence directory: use `monkey-runs/<YYYYmmdd-HHMMSS>-<target-name>/` as the session root, with per-seed subdirectories `seed<seed>/` and shrinking/replay subdirectories like `seed<seed>-shrink/`. Place a single `report.md` at the session root.

If there are safety uncertainties or the run is long/high-load, ask the user for confirmation here. Otherwise present the plan and proceed directly to execution. In non-interactive contexts (subagents or batch runs), record the plan in the "Configuration" section of `report.md` and proceed.

### Step 4: Prepare the Script

- **Web**: Use [scripts/web_monkey.mjs](scripts/web_monkey.mjs) directly (configured via flags) or adapt the template in [references/web-ui.md](references/web-ui.md) for the project's test runner.
- **CLI**: Use [scripts/cli_monkey.py](scripts/cli_monkey.py). Derive the argument schema (known flags and value generators) from `--help` or source code and write it to a JSON config file.
- **Android**: Assemble the command from [references/android-mobile.md](references/android-mobile.md).
- **API / Function / Desktop**: Build from the templates in the corresponding reference file.

Place any generated script in the evidence directory or the project's test directory and tell the user where it was saved. Do not modify the user's application source code (if test hooks would help, only suggest them).

### Step 5: Execute

- Run a smoke-budget pass first to verify the script itself works properly (if oracles never fire or every single step fails, suspect a script/configuration issue).
- Once verified, execute the planned budget. Running multiple seeds improves bug detection.
- For long-running executions, run the command asynchronously via `run_command` (with a short `WaitMsBeforeAsync` and an appropriate `NotificationTimeoutSeconds`) and wait for completion.

### Step 6: Reproduce and Shrink

When failures are found, follow [references/oracles-and-reproduction.md](references/oracles-and-reproduction.md):

1. Deduplicate failures by **signature** (exception type + normalized message + top stack frames).
2. Re-run with the same seed and record the reproduction rate (e.g., `3/3`, `1/5`). If it does not reproduce consistently, note suspected timing or external-state sensitivity in the report.
3. Shrink the action sequence: drop everything after the failure point and apply `ddmin` (built into `cli_monkey.py` and `web_monkey.mjs`).
4. Translate the minimal reproducing sequence into human-readable manual steps.

### Step 7: Report

Generate `monkey-runs/<session>/report.md` following [assets/report-template.md](assets/report-template.md), and share a concise summary in chat covering:

- Run configuration (target, seed(s), budget, duration)
- Number of distinct bugs found, ordered by severity
- Minimal reproduction steps and evidence file paths for each bug
- Suspected root cause (`file:line` if source code is available)
- Next actions (regression tests, additional seeds or longer runs, testing another layer)

Even when 0 failures are found, report what was tested and for how long, and explicitly state that 0 failures does not prove correctness — only that no bugs were triggered within the tested scope.

## What Never to Do

- Hit production environments, third-party services, or a user's physical device/real account without explicit authorization
- Run without recording the seed, or report "it crashed" without reproduction steps
- Hijack the host OS's real mouse/keyboard for desktop monkey testing (use Xvfb or a VM)
- Disable `pyautogui.FAILSAFE`
- Loosen oracles to hide failures (any exclusion must be documented with its rationale in the report)
- Run unbounded infinite loops without step and time budgets
