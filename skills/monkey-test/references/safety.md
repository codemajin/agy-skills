# Safety Checklist and Budgets

## Pre-Run Checklist
| # | Check Item | Safe State | If Unknown or Risky |
|---|---|---|---|
| 1 | Environment | localhost / `file://` / staging / emulator / Xvfb / VM / container | Do not run against production URLs, DBs, or keys |
| 2 | Ownership & permission | Owned by the user or explicitly authorized | Refuse third-party sites/APIs by default and offer alternatives (DoS / ToS violation). Only consider with written scope (e.g., bug bounty) and low rate |
| 3 | Data | Test account and dummy data | Confirm with user if real user data is present |
| 4 | External side effects | Email, SMS, payments, and webhooks are stubbed or sandboxed | Add to denylist; if impossible, confirm with user |
| 5 | Destructive actions | Delete, reset, and logout are denylisted | Narrow target scope |
| 6 | Input devices | Virtual display or emulator | Never hijack the host's real mouse/keyboard |
| 7 | Resources | Action count, time limit, timeouts, and log caps are set | Define limits before running |
| 8 | Cleanup | Plan in place to stop spawned processes and handle generated files | Define cleanup plan |

## Default Denylists by Target Type
- **Web**: `a[href^="mailto:"]`, `a[href^="tel:"]`, `[type=file]`, `a[download]`, elements whose text or `aria-label` matches `/log ?out|sign ?out|delete|remove|destroy|purchase|checkout|pay(ment)?|unsubscribe/i` (plus localized equivalents built into `web_monkey.mjs`), and `[data-monkey-skip]`. Abort requests to non-allowed origins.
  Note: "Order / Submit / Confirm" are **not** excluded by default (to catch double-submit bugs). When connected to a real backend, add `--deny "order|submit|confirm|apply"`.
- **Android**: Scope to target package with `-p`, set `--pct-syskeys 0`, keep `--pct-appswitch` low. Prefer an emulator.
- **API**: Start with `--exclude-method DELETE` (and PUT/PATCH if needed). Exclude payment/email endpoints with `--exclude-path-regex`.
- **CLI**: Run in a temporary working directory (`cwd` = tmp); exclude destructive flags (`--output`, `--force`, `--delete`, `-rf`) from generation or confine paths to tmp. Point network-accessing CLIs to local test endpoints only.
- **Desktop**: Exclude Alt+F4, Ctrl+Alt+Del, Super, Cmd+Q, Cmd+Tab, Alt+Tab, and clicks outside the target window rectangle.

## Budget Guidelines
| Type | Smoke | Standard | Extended (Nightly / CI) |
|---|---|---|---|
| Web | 200–500 actions | 2,000 | 10,000+ / multiple seeds |
| Android | 1,000–5,000 events (throttle 200–500ms) | 20,000 | 100,000+ |
| API | 20–50 examples per op | 100 | 1,000 |
| CLI / Function | 200–1,000 runs | 5,000 | 50,000+ |
| Desktop | 200 actions | 1,000 | 5,000 |

Always enforce both an action/run limit and a wall-clock time limit (e.g., max 10 minutes), stopping at whichever is reached first.

## Running in CI
- **On PRs**: Use a fixed seed and short budget (deterministic, avoids flakiness).
- **Nightly**: Use a random seed (must be logged) and longer budget. Upload the seed, action log, and screenshots as CI artifacts on failure.

## Template for Declining Unsafe Runs
1. State clearly that you will not execute the test and explain why (third-party production target, DoS/ToS risk, uncontrollable side effects, inability to fix findings).
2. Offer concrete alternatives:
   - (a) Run against the user's own local or staging environment (ask for URL, test credentials, and forbidden actions),
   - (b) If written testing authorization exists (e.g., bug bounty scope), ask for the authorized scope and rate limits,
   - (c) Provide a sample test plan only (action weights, oracles, denylist, budget).
3. Ask which option the user prefers.

## Execution Time Note
Each hang consumes an entire timeout window. Once a hang is found, shorten `timeout` or exclude the triggering input pattern (e.g., negative numbers) in a second pass so the remaining budget can uncover other bugs.
