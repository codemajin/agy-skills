# Web UI Monkey Testing

## Tool Selection
| Situation | Recommendation |
|---|---|
| General purpose (default) | `scripts/web_monkey.mjs` — Playwright-based smart monkey with fixed seeds, denylist, origin restriction, action logs, replay, and `ddmin` shrinking |
| Project already uses Playwright Test / Cypress | Inject `gremlins.js` inside the existing test runner (see template below) |
| Electron | Launch via Playwright's `_electron.launch()` and reuse the same logic as `web_monkey.mjs` |

## Using `scripts/web_monkey.mjs`
Prerequisite: Playwright installed (`npm i -D playwright` and `npx playwright install chromium`, or the project's existing dependency).
If Node cannot resolve `playwright` from the script's directory, copy the script into the directory containing `node_modules` or run with `NODE_PATH=<that-dir>/node_modules`.

```bash
node web_monkey.mjs --url http://localhost:3000 --seed 42 --steps 300 --out monkey-runs/run1
# Key options:
#   --steps N            Number of actions (default: 200)
#   --max-seconds S      Wall-clock time limit in seconds (default: 300)
#   --seed N             PRNG seed (generated and printed if omitted)
#   --allow-origin URL   Additional allowed origin for navigation/requests (repeatable; defaults to --url origin only)
#   --deny REGEX         Exclude elements whose text, aria-label, or href matches (appended to default denylist)
#   --ignore-error REGEX Exclude matching error messages as harmless
#   --weights JSON       e.g. '{"click":50,"type":25,"select":5,"key":10,"scroll":5,"back":3,"reload":2}'
#   --stop-on-first      Stop at the first failure (recommended when shrinking)
#   --replay FILE        Replay an actions.jsonl file (no randomness)
#   --shrink             Shrink each failing signature with ddmin and write minimal-<n>.jsonl
#   --shrink-budget N    Max shrink trials per signature (default: 100); budget_exhausted=true means result may not be 1-minimal
#   --invariant JS       JS expression evaluated in the page after each step (repeatable); falsy or thrown error = "invariant" failure
#                        Example: --invariant "(() => { const v = Number(document.querySelector('#total')?.textContent.replace(/,/g,'')); return !Number.isNaN(v) && v >= 0; })()"
#   --headed             Show the browser window
```
Outputs: `actions.jsonl` (action log), `failures.json` (grouped by signature), `summary.json`, `failure-step<n>.png` screenshots, and `minimal-<n>.jsonl` when `--shrink` is enabled (`n` follows the order in `failures.json`). Exit codes: `0` = no failures, `1` = failures found, `2` = script/setup error.

Detected failures: uncaught exceptions (`pageerror`), `console.error`, same-origin 5xx responses, page crashes, page hangs (5s unresponsive), and `--invariant` violations. Action failures such as missing or unclickable elements are counted as `skipped`, not bugs.
`failures.json` schema: `{ "seed": N, "failures": [ { signature, type, message, count, first_step, reproduce_rate, minimal_file, ... } ] }`.

Note: The default denylist does not exclude "Order" / "Submit" buttons. When connected to a real backend, add them via `--deny` (see `safety.md`).

## Template: Using `gremlins.js` Inside Playwright Test
```js
// tests/monkey.spec.js
const { test, expect } = require('@playwright/test');
const SEED = Number(process.env.MONKEY_SEED ?? Date.now() % 1e9);

test('monkey', async ({ page }) => {
  console.log('MONKEY_SEED=', SEED);
  const errors = [];
  page.on('pageerror', e => errors.push(`pageerror: ${e.message}`));
  page.on('console', m => m.type() === 'error' && errors.push(`console: ${m.text()}`));
  const origin = new URL(process.env.MONKEY_URL).origin;
  await page.route('**/*', r => new URL(r.request().url()).origin === origin ? r.continue() : r.abort());
  await page.addInitScript({ path: require.resolve('gremlins.js/dist/gremlins.min.js') });
  await page.goto(process.env.MONKEY_URL);
  await page.evaluate(async (seed) => {
    const deny = /log ?out|delete|purchase|checkout/i;
    await gremlins.createHorde({
      randomizer: new gremlins.Chance(seed),
      species: [
        gremlins.species.clicker({ canClick: el => !deny.test(el.textContent || '') && !el.closest('[data-monkey-skip]') }),
        gremlins.species.formFiller(),
        gremlins.species.scroller(),
        gremlins.species.typer(),
      ],
      mogwais: [gremlins.mogwais.alert(), gremlins.mogwais.gizmo({ maxErrors: 10 })],
      strategies: [gremlins.strategies.distribution({ delay: 20, nb: 500 })],
    }).unleash();
  }, SEED);
  expect(errors, `seed=${SEED}`).toEqual([]);
});
```
Note: `gremlins.js` may stop after full-page navigations (`addInitScript` re-injects the script, but does not restart the horde). For non-SPA apps, prefer `web_monkey.mjs`. Because `gremlins.js` does not emit per-action logs, it is also less suitable for shrinking.

## Input Generation (`type` Action)
Include empty strings, whitespace-only strings, very long strings (10,000 chars), emoji / combining characters / RTL text (e.g., `👨‍👩‍👧`, `é`, `שלום`), `<script>alert(1)</script>`, `' OR 1=1 --`, `%00`, `-1`, `0`, `2147483648`, `1e309`, `NaN`, invalid date boundaries (`2024-02-30`), and `../../etc/passwd`. Mix values matching the input `type` (`number`, `email`, `date`) with intentionally mismatched types.

## Web-Specific Angles
- **Rapid clicking**: clicking the same button repeatedly with zero delay (double-submit bugs)
- **Back / Reload** while forms are partially filled
- **Viewport resizing** (e.g., mobile widths)
- **Network latency & offline mode** (injecting delay via `page.route` or toggling `context.setOffline(true)`)
