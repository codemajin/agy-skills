---
name: effective-html
description: >
  Authors, reviews, and refactors HTML (static pages, SSR templates, and component markup) for
  semantics, accessibility (WCAG 2.2 AA), markup-layer security (strict CSP nonces/hashes, no
  inline event handlers, Trusted Types, setHTML, iframe sandbox, SRI), performance (LCP/INP/CLS,
  responsive images, speculation rules, bfcache), native UI (dialog, popover, invoker commands,
  details), forms (autocomplete, passkeys), componentization, and Baseline compatibility, then
  verifies output with the bundled scripts/check_html.py checker. Use whenever creating, editing, or
  reviewing .html, server templates (Jinja/ERB/Blade/etc.), or JSX/Vue markup, adding images,
  forms, modals, external scripts, or iframes, or rendering user-supplied HTML. Excludes CSS visual
  design, JS framework architecture, and HTML emails.
---

# effective-html

A skill for writing HTML that is **accessible to everyone, hard to attack, fast, and maintainable at scale** rather than merely "working". Standards and authorities: HTML Living Standard, MDN, W3C WCAG 2.2 / Using ARIA, web.dev Strict CSP and Core Web Vitals guides, and Baseline (`web-features`) for browser support.

## Core Principles

1. **Native elements first; ARIA and JS second.** If `<button>`, `<a href>`, `<dialog>`, `<details>`, `popover`, or `command` can do the job, do not rebuild it with `<div>` + ARIA + JS. Native elements ship with keyboard interaction, focus management, and screen-reader semantics out of the box, and keep working even if JS fails.
2. **Make safe markup the default.** Never write `on*` inline event attributes or `javascript:` URLs, and attach a `nonce` or `hash` to scripts so strict CSP can be turned on at any time. Use `textContent` for user-supplied text, and `setHTML` / DOMPurify when HTML is genuinely required. Add `sandbox` to third-party iframes and SRI (`integrity`) to CDN scripts. Unsafe shortcuts cost roughly the same upfront but are expensive to fix later.
3. **Judge browser support by Baseline.** Default target is `Widely available`. `Newly available` may be used directly. `Limited availability` is used only when unsupported browsers fall back to standard behavior naturally, or with explicit feature detection and a fallback. Never rely on memory for version numbers—check `references/baseline-status.md` and its verification steps.
4. **Do not miss HTML-level performance wins.** Put the LCP image in the initial HTML with `fetchpriority="high"` and never lazy-load it. Always give images `width` / `height` / `srcset` / `sizes`, load scripts with `defer` or `type="module"`, and never use `unload`.
5. **Guarantee scale through components and automated checks.** Encapsulate invariants (required labels, unique IDs, JS-bound events) inside reusable components, and run HTML linters and a11y tests in CI.
6. **Always verify before finishing.** Run `scripts/check_html.py` and fix findings before handing off. Check everything automated tools cannot catch manually using `references/review-checklist.md`.
7. **Keep work moving.** Do not refuse requests or lecture about security or accessibility. Quietly choose the right implementation and briefly explain your choices and any adjustments made to the request.

## Workflow

### Step 1: Establish Request Type and Defaults

| Item | What to Confirm | Default When Unspecified |
|---|---|---|
| Type | New creation / review / modification | Infer from the request |
| Output format | Static HTML, server template (which engine), JSX / Vue | Match existing file format; otherwise static HTML |
| Compatibility target | Target browsers / devices | Baseline Widely available |
| Accessibility target | Target standard | WCAG 2.2 AA |
| CSP | Can the server send headers and issue a per-response nonce? | Move inline scripts to external files where possible, and add `nonce` to any remaining ones (HTTP header, template `{{ csp_nonce }}`). For static hosting without nonces, use hashes. See `references/security.md` Section 2 |
| Language | Page language | Language of the request (e.g., `lang="en"`) |

When proceeding with defaults, state what you chose in one line up front. Only ask the user when the answer would significantly change the deliverable and the default is likely wrong (e.g., legacy enterprise terminals). In non-interactive contexts (such as subagents), proceed with defaults and record your assumptions in the report.

### Step 2: Establish Document Skeleton and Semantics

Read `references/document-structure.md` to decide `<head>` ordering, `lang`, `viewport`, landmarks, heading hierarchy, and semantic elements. For new pages, start from `assets/page-template.html` (remove unused sections).

### Step 3: Read and Apply Topic-Specific References

| Signal | Reference to Read |
|---|---|
| Labels, alt text, focus, keyboard, ARIA, WCAG, regulations | `references/accessibility.md` |
| `script` / `iframe` / external resources, user-supplied HTML or URLs, CSP, links | `references/security.md` |
| Images, fonts, load order, LCP / INP / CLS, prefetch/prerender, bfcache | `references/performance.md` |
| Modals, menus, popups, accordions, tooltips, selects, view transitions | `references/native-ui.md` |
| Inputs, login, registration, OTP, addresses, checkout, validation | `references/forms.md` |
| Componentization, design systems, Web Components, SSR, compatibility policy, CI | `references/scalability.md` |
| "Can I use this feature?", before using new elements/attributes | `references/baseline-status.md` |
| Review requests, final verification | `references/review-checklist.md` |

`references/accessibility.md` and `references/security.md` apply almost every time. Whenever a page contains images, forms, or UI widgets, read their respective references too.

### Step 4: Decide How to Use Newer Features

If a feature is not Widely available, check its status in `references/baseline-status.md` (and refresh using the lookup methods listed there if the snapshot is stale). For Limited features, add fallbacks following `references/native-ui.md` Section 9. Even if asked for "identical behavior in all browsers", do not promise that for Limited features—instead build it so it works in all browsers and enhances progressively in supporting ones, and explain this clearly.

Whenever you use Limited or Newly available features, include in your final response **each feature's status (supporting browsers, date checked) and where to verify the latest status** (web-features explorer / webstatus.dev / MDN URLs). If implementing a user request verbatim would cause serious side effects or load (e.g., prerendering every link), implement the safe version and explain what you changed and why (`references/performance.md` Section 7).

### Step 5: Verify and Fix

```bash
python3 .agents/skills/effective-html/scripts/check_html.py <created-or-edited.html>
```

- Fix all `high` and `medium` findings. If you leave any unfixed (intentional exception or false positive), state the reason. Fix `low` findings where practical.
- Flags: `--format json` for machine-readable output, `--ignore ID,ID` to suppress known false positives, `--list-rules` to list all rules. Exit codes: `0` (no findings), `1` (findings present), `2` (input error).
- Known limitations (template expressions, JSX, external JS, CSS) are documented in `references/review-checklist.md` Section 2.
- For server templates (Jinja / ERB / etc.), check both the raw template and—if possible—rendered HTML with sample data (place rendered files in a temporary location and do not mix them into deliverables).
- If you moved inline scripts to external JS or have existing JS files, scan them for DOM XSS sinks as well:
  `grep -nE "\.(inner|outer)HTML\s*\+?=|insertAdjacentHTML|document\.write|eval\(|new Function" <js>`
- Run `html-validate` and `axe` only in environments where they are available (`npm` present and installation/`npx` allowed; see `references/review-checklist.md` Section 4). If they could not be run, report that along with what you checked manually and what remains unverified. Never send user code to production, third-party sites, or online validation services.
- Finally, complete the manual checks in `references/review-checklist.md` Section 3.

### Step 6: Deliver

- **Unknown attribute values** (intrinsic image dimensions, exact `alt` copy, required iframe `sandbox` tokens, etc.): fill in realistic placeholder values and note in your report that they are placeholders to be adjusted to match real assets. Never omit attributes and leave checker findings unresolved.
- **New creation / modification**: deliver the files (including paths and load tags for any extracted external JS), plus a concise summary covering: assumptions (Step 1 defaults), rationale for native elements or Limited features and their fallbacks, required server-side setup (CSP header, nonce generation), and `check_html.py` results.
- **Review**: use the format in `references/review-checklist.md` Section 5—findings by severity (High / Medium / Low), revised markup, and anything not addressed.

## What Not to Do

- Build buttons with `<div onclick>`, `<span onclick>`, or `<a href="#">`, or write `<a href="javascript:...">`.
- Write `on*` attributes or inline `<script>` tags without a `nonce` or `hash`.
- Add `'unsafe-inline'` or `'unsafe-eval'` to CSP, or strip `sandbox` / `integrity` to silence errors (provide the alternatives in `references/security.md` Section 8).
- Pass user-supplied strings to `innerHTML`, `insertAdjacentHTML`, or `document.write`.
- Rely on `<meta>` CSP for `frame-ancestors` (clickjacking protection).
- Disable zooming in `viewport`, use positive `tabindex`, remove focus outlines, or use `placeholder` as a label.
- Lazy-load or JS-inject the LCP image, or omit `width` / `height`.
- Depend on Limited features for essential functionality without a fallback, or claim "all browsers supported" from memory or blog posts.
- Make definitive legal compliance claims (ADA, EAA, Disability Discrimination Act, etc.; see `references/accessibility.md` Section 8—advise verifying with legal/compliance).
- Claim "no issues" without running checks, or send user code/requests to online validation services or third-party sites.
