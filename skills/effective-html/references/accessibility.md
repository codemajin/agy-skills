# Accessibility (Default Target: WCAG 2.2 AA)

## Contents
1. The Four Rules of ARIA
2. Accessible Names
3. Image Alternative Text
4. Keyboard and Focus
5. New Criteria in WCAG 2.2 and HTML Implementation
6. Dynamic Updates
7. What Automated Checks Cannot Catch
8. Legal and Standards Landscape (as of 2026-11)

## 1. The Four Rules of ARIA (W3C Using ARIA)

1. If a native HTML element or attribute already has the required semantics and behavior, use it.
2. Do not change native semantics unless truly necessary (use `<div role="tab"><h2>` rather than `<h2 role="tab">`).
3. All interactive ARIA controls must be operable with the keyboard.
4. Never put `role="presentation"` or `aria-hidden="true"` on a focusable element.

Adding ARIA is a promise of semantics—you take on the responsibility of implementing all corresponding keyboard behavior and state updates yourself. If a native element suffices, do not add ARIA. When a custom widget is genuinely required, follow the WAI-ARIA Authoring Practices Guide (APG).

## 2. Accessible Names

| Element | How to Provide a Name (in priority order) |
|---|---|
| Form input | `<label for="id">` or wrapping `<label>` -> `aria-labelledby` -> `aria-label`. `placeholder` is not a label |
| Button / link | Text content. For icon-only controls, use `aria-label` or `<span class="visually-hidden">` |
| Icon `svg` / `img` | Decorative: `aria-hidden="true"` / `alt=""`. Meaningful: `alt` / `<title>` / `aria-label` |
| `iframe` | `title` (concise description of embedded content) |
| `dialog` | `aria-labelledby` pointing to its heading |
| Multiple `<nav>` | Distinguish with `aria-label` |
| Grouped controls (radios / checkboxes) | `<fieldset>` + `<legend>` |

- The accessible name must include the visible label text (WCAG 2.5.3, so voice-control users can say "click Submit").
- Avoid generic link text like "click here" or "more". Make the destination clear from the link text itself (2.4.4).

## 3. Image Alternative Text

| Role of Image | `alt` |
|---|---|
| Informative | The information it conveys (what is shown or communicated, not "photo of...") |
| Sole content of a link or button | The destination or action (e.g., for a logo link: "Site Name Home") |
| Decorative (or duplicated by adjacent text) | `alt=""` (never omit the `alt` attribute itself) |
| Charts / diagrams | Key takeaway in `alt`; full details in body text, `<figcaption>`, or a data table |
| Text inside an image | That exact text |

## 4. Keyboard and Focus

- Make every interaction keyboard-operable (2.1.1). Native `<button>`, `<a href>`, and form controls give you this automatically.
- Only use `tabindex="0"` (make a custom widget focusable) or `tabindex="-1"` (programmatic focus only). Positive `tabindex` breaks focus order.
- Never remove focus outlines. Style them cleanly with `:focus-visible` (2.4.7).
- Use `<dialog>` + `showModal()` (or `command="show-modal"`) for modals: background content becomes inert automatically and `Esc` closes it. If building a custom modal, apply the `inert` attribute to outside content.
- Keep visual order aligned with DOM order (do not heavily reorder via CSS `order` or grid placement; 1.3.2 / 2.4.3).

## 5. New Criteria in WCAG 2.2 and HTML Implementation

| Criterion | Level | HTML/CSS Implementation |
|---|---|---|
| 2.4.11 Focus Not Obscured (Minimum) | AA | Ensure sticky headers or cookie banners do not completely hide the focused element (e.g., `scroll-padding-top`) |
| 2.5.7 Dragging Movements | AA | Provide a single-pointer/button alternative to dragging or sliders (`<input type="range">` works via keyboard) |
| 2.5.8 Target Size (Minimum) | AA | Make clickable targets at least 24x24 CSS px (or provide equivalent spacing); inline text links are exempt |
| 3.2.6 Consistent Help | A | Place help/contact links in the same relative order across pages |
| 3.3.7 Redundant Entry | A | Avoid asking users to re-enter previously supplied data in the same process ("same as billing" checkbox, `autocomplete`) |
| 3.3.8 Accessible Authentication (Minimum) | AA | Do not block pasting passwords or password managers (use proper `autocomplete`, never block `paste`). Passkeys also satisfy this (`forms.md`) |

4.1.1 Parsing was removed in WCAG 2.2 (still fix duplicate `id`s because they break ARIA references).

## 6. Dynamic Updates

- Place `<div role="status">` (polite) or `role="alert"` (assertive) in the DOM ahead of time and inject text into it for submission results or errors. Inserting a brand-new element with `role` already set may not be announced reliably.
- Display form errors near their inputs, link them with `aria-describedby`, and set `aria-invalid="true"` (`forms.md`).
- On SPA route transitions, update `<title>` and move focus to the new heading.

## 7. What Automated Checks Cannot Catch

`axe-core` and `check_html.py` only catch a subset of issues. Manually verify:

- Whether `alt` text is meaningful and link text clearly describes the destination.
- Full keyboard operability with `Tab` alone, natural focus order, and focus never obscured (2.4.11).
- No broken layout or required horizontal scrolling at 200% zoom and 320 CSS px viewport width (1.4.4 / 1.4.10).
- Information not conveyed by color alone, and contrast ratios (4.5:1 for text, 3:1 for large text and UI components).
- Natural reading order and names in screen readers (VoiceOver / NVDA).
- `prefers-reduced-motion` support for animations and motion.

## 8. Legal and Standards Landscape (as of 2026-11; always verify latest for projects)

- **Default target**: WCAG 2.2 AA unless specified otherwise. Because it is a superset of 2.1 AA, it satisfies nearly all regulatory references.
- **Japan**: The revised Act for Eliminating Discrimination against Persons with Disabilities (enforced 2024-04-01) requires private businesses to provide reasonable accommodation. Web accessibility itself is categorized as environmental improvement (duty of effort) rather than a direct mandate. JIS X 8341-3 is currently the 2016 edition; alignment with WCAG 2.2 (ISO/IEC 40500:2025) is in progress but not yet officially published.
- **EU**: The European Accessibility Act has applied since 2025-06-28. Harmonized standard EN 301 549 v3.2.1 references WCAG 2.1 AA, with a revision to WCAG 2.2 planned.
- For requests requiring legal determination, do not make definitive legal claims—advise the user to verify with legal/compliance counsel.

Sources: https://w3c.github.io/using-aria/ , https://www.w3.org/WAI/standards-guidelines/wcag/new-in-22/ , https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/dialog , WAIC revision overview (2026-02) https://waic.jp/wp-content/uploads/2026/02/20260206-waic-a11y-seminar-2.pdf
