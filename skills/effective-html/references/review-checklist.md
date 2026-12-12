# Review and Final Verification Checklist

## Contents
1. Severity Criteria
2. `check_html.py` Rules and Severities
3. Manual Checks
4. External Tools
5. Review Output Format

## 1. Severity Criteria

| Severity | Criteria | Examples |
|---|---|---|
| **High** | Directly enables an attack, or blocks some users from using a feature | `javascript:` URL, user input into `innerHTML`, `'unsafe-inline'` / `'unsafe-eval'`, unlabeled form input, `<div>` button, informative `<img>` missing `alt`, `aria-hidden` on focusable element, `loading="lazy"` on LCP image |
| **Medium** | Missing defense-in-depth, unusable under specific conditions, or major UX degradation | Inline event handlers (break strict CSP), missing SRI, unsandboxed third-party `<iframe>`, `frame-ancestors` in `<meta>` CSP, zoom-disabling viewport, positive `tabindex`, missing `lang`, synchronous `<script>` in `<head>`, `unload` |
| **Low** | Quality, maintainability, or minor UX issues | Skipped heading levels, deprecated elements, missing `width`/`height`, `<button>` without `type`, missing `autocomplete` |

The severity emitted by `check_html.py` is a starting point. **The criteria in this table take precedence**, and you may raise or lower severity based on context (explain why when you do). In particular, escalate `SEC011` (`innerHTML` sinks) to **High** if the value comes from user input, an external API, or a URL, and omit it if it is a static constant (likewise, CLS on an internal admin tool may be Low, while LCP on an e-commerce homepage is High).

## 2. `check_html.py` Rules and Severities

Run `python3 scripts/check_html.py --list-rules` for the full list.

| Category | Rules | Severity | Reference |
|---|---|---|---|
| Document | `DOC001` missing `lang` / `DOC004` zoom disabled / `DOC008` duplicate `id` | medium | `document-structure.md` |
| Document | `DOC002` `charset` / `DOC003` `viewport` / `DOC005` multiple `<main>` / `DOC006` skipped heading / `DOC007` obsolete element / `DOC009` `<title>` | low | `document-structure.md` |
| a11y | `A11Y001` missing `alt` / `A11Y002` `div` click handler / `A11Y005` unlabeled input / `A11Y007` `aria-hidden` on focusable | high | `accessibility.md` |
| a11y | `A11Y003` positive `tabindex` / `A11Y006` `iframe` `title` / `A11Y008` `<a>` without `href` / `A11Y009` unnamed button/link | medium | `accessibility.md` |
| a11y | `A11Y004` `tabindex` on `<dialog>` | low | `native-ui.md` |
| Security | `SEC002` `javascript:` URL / `SEC009` `unsafe-inline` or `unsafe-eval` | high | `security.md` |
| Security | `SEC001` inline event handler / `SEC003` inline `<script>` without nonce/hash / `SEC004` missing SRI / `SEC005` missing `crossorigin` / `SEC006` missing `sandbox` / `SEC007` `allow-scripts` + `allow-same-origin` / `SEC008` ineffective `<meta>` CSP directive / `SEC010` `http://` / `SEC011` `innerHTML` sink | medium | `security.md` |
| Performance | `PERF001` `loading="lazy"` on LCP candidate | high | `performance.md` |
| Performance | `PERF004` synchronous `<script>` in `<head>` / `PERF005` `unload` | medium | `performance.md` |
| Performance | `PERF002` 3+ `fetchpriority="high"` / `PERF003` missing `width`/`height` / `PERF006` `w`-descriptor `srcset` without `sizes` | low | `performance.md` |
| Forms | `FORM001` password missing `autocomplete` / `FORM002` `<button>` in `<form>` missing `type` / `FORM003` `autocomplete="off"` on password | low | `forms.md` |

**Script Limitations and Known False Positives**

- `SEC011` only inspects inline `<script>` blocks. Search external JS files with `grep -rnE "\.(inner|outer)HTML\s*\+?=|insertAdjacentHTML|document\.write" src/`. Static constants are not an issue.
- `PERF001`'s "first content image in body" heuristic is a guess; ignore it if the image is actually below the fold.
- Attributes containing template expressions (`{{ }}`, `<%= %>`) are skipped; validate rendered HTML whenever possible.
- `SEC003` is suppressed if a matching hash appears in `<meta>` CSP. If CSP is delivered via HTTP header with hashes—or if the project does not use strict CSP (e.g., `script-src 'self'` with no inline scripts)—you may pass `--ignore SEC003` (still fix `SEC001` and `SEC002`).
- JSX and Vue SFCs are outside scope (use `html-eslint`, `eslint-plugin-jsx-a11y`, `eslint-plugin-vuejs-accessibility`).
- Does not inspect CSS or rendered output (color contrast, target size, focus visibility).

## 3. Manual Checks

**Semantics**
- [ ] Actions use `<button>`, navigations use `<a href>`
- [ ] Landmarks (`header` / `nav` / `main` / `footer`) and heading hierarchy convey clear page structure

**Accessibility**
- [ ] `alt` text is accurate (decorative images use `alt=""`); link text clearly describes destinations
- [ ] Everything is operable via `Tab` alone, focus is always visible, and sticky headers do not obscure focus (2.4.7 / 2.4.11)
- [ ] Click targets are at least 24x24 CSS px (2.5.8)
- [ ] Modals open with `showModal`, close on `Esc`, and return focus on close
- [ ] Usable at 200% zoom and 320 CSS px width

**Security**
- [ ] Every user-supplied value (text, attribute, URL, HTML) uses the right defense (auto-escaping, URL scheme allowlist, `setHTML` / DOMPurify)
- [ ] Every third-party script and `iframe` is necessary, with minimal permissions (`sandbox`, `allow`)
- [ ] CSP is intended to be sent as an HTTP header (server-side changes handled separately)
- [ ] CSP directives do not conflict with what the page actually loads (iframes, APIs, images, fonts, form targets; `security.md` Section 2)
- [ ] No unused third-party scripts remain; if unreferenced in page code (verified with `grep`), propose removing them; if used, add SRI or self-host; if uncertain, keep and flag as "needs confirmation"

**Performance**
- [ ] LCP element is identified, present in initial HTML, and not lazy-loaded
- [ ] If using speculation rules, side-effect URLs are excluded

**Compatibility**
- [ ] Newly / Limited features have appropriate fallbacks (`baseline-status.md`)

## 4. External Tools

Run after `check_html.py` when the environment supports them:

| Situation | Action |
|---|---|
| Already installed in the project | Run directly |
| Not installed, but `npm` is available and `npx` / installs are allowed | Run temporarily via `npx --yes`; confirm with the user before adding dependencies to `package.json` |
| No `npm`, or installs / `npx` / network are disallowed | Do not run; report "Not run" and compensate with Section 3 manual checks |

```bash
npx --yes html-validate "dist/**/*.html"          # Syntax and nesting (offline)
npx --yes @axe-core/cli http://localhost:3000/     # Rendered a11y (local server only)
npx --yes lighthouse http://localhost:3000/ --only-categories=performance,accessibility,best-practices --output=json --output-path=./lh.json
```

- Never run against production or third-party sites—only localhost or a user-specified staging environment.
- Never send user code to online validation services (such as `validator.w3.org`).

## 5. Review Output Format

```markdown
## Review: <filename>

Checks run: check_html.py (N findings: high a / medium b / low c), manual checklist

### High
1. **<Issue>** (<file>:<line>, <rule ID or WCAG criterion>)
   - Impact: <who is blocked or what attack is possible>
   - Fix: <code snippet>

### Medium
...

### Low
... (summarize in a table if numerous)

### Revised Markup
<fixed HTML or diff>

### Not Addressed / Needs Verification
- <e.g., CSP must be sent as an HTTP header on the server>
```
